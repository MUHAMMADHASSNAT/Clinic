"""Multi-agent orchestration (MULTI_AGENT_ENABLED=true).

submit -> [triage routing if missing] -> specialist(s) with RAG -> Safety Reviewer
       -> (one revision if issues) -> deterministic enforcement -> Coordinator merge -> report

agent_logs never contain patient identifiers or free text: only ids, agent names, counts and modes.
"""
from __future__ import annotations

import logging
import time

from bson import ObjectId

from ..db import get_db
from ..models.agents import SPECIALIST_DISCLAIMER
from ..models.schemas import DISCLAIMER
from ..utils import now
from . import reviewer, specialist, triage
from .clinical import extract_profile
from .safety import EMERGENCY_ADVICE, answers_only, detect_red_flags
from .specialties import FALLBACK, get_specialty, specialty_names

log = logging.getLogger("hst.multi_agent")
URGENCY_RANK = {"low": 0, "medium": 1, "high": 2, "emergency": 3}


async def agent_log(session_id: ObjectId, agent: str, action: str, detail: dict | None = None,
                    mode: str = "", started: float | None = None) -> None:
    """Trace entry for the doctor's agent timeline. `detail` must not contain patient data."""
    try:
        await get_db().agent_logs.insert_one({
            "session_id": session_id, "agent": agent, "action": action, "detail": detail or {}, "mode": mode,
            "duration_ms": int((time.perf_counter() - started) * 1000) if started else None, "at": now(),
        })
    except Exception as e:  # tracing must never break the pipeline
        log.warning("agent_log failed: %s", type(e).__name__)


async def load_qa(session_id: ObjectId) -> list[dict]:
    docs = await get_db().answers.find({"session_id": session_id}).sort("order", 1).to_list(500)
    return [{"question_text": a["question_text"], "answer_text": a["answer_text"],
             "stage": a.get("stage", "base"), "specialty": a.get("specialty"),
             "bank_id": a.get("bank_id"), "confirms": a.get("confirms"), "unclear": a.get("unclear", False)} for a in docs]


def transcript(qa: list[dict]) -> str:
    return "\n".join(f"Q: {x['question_text']}\nA: {x['answer_text']}" for x in qa)


async def run_one(spec: dict, qa: list[dict], profile: dict, routing: dict, session_id: ObjectId,
                  lab_text: str | None = None) -> dict:
    """Specialist -> reviewer -> (revise once) -> enforce. Returns the specialist section."""
    text = transcript(qa)
    said = answers_only(qa)
    t0 = time.perf_counter()
    out, mode, hits = await specialist.run_specialist(spec, qa, profile, routing, lab_text)
    failed = mode == "mock-fallback"
    await agent_log(session_id, f"{spec['name']} Assistant", "assessment", {
        "specialty": spec["key"], "conditions": len(out["possible_conditions"]), "medicines": len(out["suggested_medicines"]),
        "rag_hits": len(hits), "rag_method": hits[0]["method"] if hits else "none", "with_lab": bool(lab_text)}, mode, t0)

    t1 = time.perf_counter()
    first = await reviewer.review(out, profile, text, said)
    await agent_log(session_id, "Safety Reviewer", "review", {
        "specialty": spec["key"], "approved": first["approved_for_doctor"], "issues": len(first["issues"])}, mode, t1)

    revised = False
    if first["issues"]:
        t2 = time.perf_counter()
        if mode not in ("mock", "mock-fallback"):
            out2, mode2, _ = await specialist.run_specialist(spec, qa, profile, routing, lab_text,
                                                             revise_issues=first["issues"], previous=out)
            if mode2 != "mock-fallback":
                out = out2
        revised = True
        out, applied = reviewer.enforce(out, profile, said)
        final = await reviewer.review(out, profile, text, said)
        await agent_log(session_id, f"{spec['name']} Assistant", "revision", {
            "specialty": spec["key"], "corrections_applied": len(applied), "remaining_issues": len(final["issues"])}, mode, t2)
    else:
        applied, final = [], first

    out["reviewer_notes"] = {"first_pass": first, "revised": revised, "corrections_applied": applied, "final": final}
    out["mode"] = mode
    out["needs_manual_review"] = failed
    return out


def _merge(sections: list[dict], names: dict[str, str]) -> dict:
    """Coordinator: one combined report with a section per specialty."""
    conditions, meds, advice, tests, flags, sources = [], [], [], [], [], []
    seen_meds: set[str] = set()
    for s in sections:
        label = names.get(s["specialty"], s["specialty"])
        for c in s["possible_conditions"]:
            conditions.append({**c, "specialty": s["specialty"], "specialty_name": label})
        for m in s["suggested_medicines"]:
            k = m["generic_name"].lower()
            if k in seen_meds:
                continue
            seen_meds.add(k)
            meds.append({**m, "specialty": s["specialty"], "status": "pending", "doctor_note": ""})
        advice += [a for a in s["non_drug_advice"] if a not in advice]
        tests += [t for t in s["tests_recommended"] if t not in tests]
        flags += [f for f in s["red_flags_found"] if f not in flags]
        sources += [x for x in s["sources_used"] if x not in sources]
    conditions.sort(key=lambda c: c["likelihood"], reverse=True)
    primary = sections[0]
    return {
        "possible_conditions": conditions[:8], "suggested_medicines": meds, "non_drug_advice": advice,
        "tests_recommended": tests, "red_flags_found": flags, "sources_used": sources,
        "confidence": primary["confidence"], "follow_up_timeline": primary["follow_up_timeline"],
        "test_required": any(s["test_required"] for s in sections),
        "conflicts": list(dict.fromkeys(c for s in sections for c in s.get("conflicts", []))),
    }


async def assess(session_id: ObjectId, routing: dict | None = None, lab_text: str | None = None) -> dict:
    """Full multi-agent assessment for a session. Returns report fields (not yet saved)."""
    db = get_db()
    qa = await load_qa(session_id)
    profile = extract_profile(qa)
    names = await specialty_names()

    if routing is None:
        session = await db.sessions.find_one({"_id": session_id}, {"routing": 1})
        routing = (session or {}).get("routing")
    if not routing:
        t0 = time.perf_counter()
        routing, mode = await triage.route([x for x in qa])
        routing["mode"] = mode
        await agent_log(session_id, "Master Triage Agent (Codi)", "routing", {
            "primary": routing["primary_specialty"], "secondary": routing["secondary_specialties"],
            "urgency": routing["urgency"], "confidence": routing["confidence"]}, mode, t0)

    flags = detect_red_flags(answers_only(qa))
    urgency = "emergency" if flags else routing.get("urgency", "low")
    routing = {**routing, "urgency": urgency}

    keys = [routing["primary_specialty"], *routing.get("secondary_specialties", [])]
    sections = []
    for key in dict.fromkeys(keys):
        spec = await get_specialty(key)
        if any(s["specialty"] == spec["key"] for s in sections):
            continue
        sections.append(await run_one(spec, qa, profile, routing, session_id, lab_text))

    needs_manual = any(s["needs_manual_review"] for s in sections)
    if needs_manual and sections[0]["specialty"] != FALLBACK:
        # specialist JSON failed twice -> General Physician (mock) leads, flagged for manual review
        gp = await run_one(await get_specialty(FALLBACK), qa, profile, routing, session_id, lab_text)
        sections.insert(0, gp)
    merged = _merge(sections, names)
    if merged["red_flags_found"]:
        urgency = "emergency"

    t0 = time.perf_counter()
    await agent_log(session_id, "Coordinator", "merge", {
        "sections": [s["specialty"] for s in sections], "conditions": len(merged["possible_conditions"]),
        "medicines": len(merged["suggested_medicines"]), "manual_review": needs_manual}, "deterministic", t0)

    primary_key = sections[0]["specialty"]
    primary_name = names.get(primary_key, primary_key)
    top = [f"{c['name']} ({round(c['likelihood'] * 100)}%)" for c in merged["possible_conditions"][:3]]
    emergency = urgency == "emergency"
    test_required = merged["test_required"] and not emergency and not lab_text
    if emergency:
        action = f"{EMERGENCY_ADVICE} Specialist: {primary_name}."
        friendly = "Your answers include warning signs. Please go to the nearest Emergency Room or call your emergency number now."
    else:
        bits = [f"Reviewed by the {primary_name} Assistant."]
        if merged["non_drug_advice"]:
            bits.append(" ".join(merged["non_drug_advice"][:2]))
        if merged["tests_recommended"]:
            bits.append(f"Suggested tests: {', '.join(merged['tests_recommended'][:3])}.")
        bits.append(f"Follow-up: {merged['follow_up_timeline']}.")
        action = " ".join(bits)
        friendly = (f"Codi's {primary_name} Assistant has prepared a preliminary report. "
                    "Your doctor is reviewing it and will confirm your treatment plan.")

    return {
        "multi_agent": True,
        "specialty": primary_key,
        "specialty_name": primary_name,
        "secondary_specialties": [s["specialty"] for s in sections[1:]],
        "routing": routing,
        "symptoms_summary": sections[0]["symptoms_summary"],
        "chief_complaint": triage.complaint_text(qa),
        "possible_conditions": merged["possible_conditions"],
        "suggested_medicines": merged["suggested_medicines"],
        "non_drug_advice": merged["non_drug_advice"],
        "tests_recommended": merged["tests_recommended"],
        "red_flags_found": merged["red_flags_found"],
        "red_flags": merged["red_flags_found"],
        "conflicts": merged["conflicts"],
        "reviewer_notes": [{"specialty": s["specialty"], **s["reviewer_notes"]} for s in sections],
        "sources_used": merged["sources_used"],
        "specialist_reports": [{k: v for k, v in s.items() if k not in ("reviewer_notes",)} for s in sections],
        "follow_up_timeline": merged["follow_up_timeline"],
        "confidence": merged["confidence"],
        "needs_manual_review": needs_manual,
        "diagnosis": f"Preliminary ({primary_name}): possible " + ("; ".join(top) if top else "condition unclear") + ". Not a final diagnosis.",
        "recommended_action": action,
        "patient_friendly_summary": friendly,
        "test_required": test_required,
        "test_name": ", ".join(merged["tests_recommended"][:2]) if test_required else None,
        "test_reason": f"Recommended by the {primary_name} Assistant to confirm the assessment." if test_required else None,
        "urgency": urgency,
        "visible_to_patient": False,
        "specialist_disclaimer": SPECIALIST_DISCLAIMER,
        "ai_mode": sections[0]["mode"],
    }


async def run_initial(session_id: ObjectId) -> None:
    """Multi-agent replacement for pipeline.run_initial (only called when the flag is on)."""
    db = get_db()
    session = await db.sessions.find_one({"_id": session_id})
    if not session:
        return
    try:
        fields = await assess(session_id)
        ts = now()
        patient = await db.users.find_one({"_id": session["patient_id"]}, {"name": 1})
        snapshot = {"version": 1, "kind": "ai_initial", "by": "AI", "at": ts, "diagnosis": fields["diagnosis"],
                    "recommended_action": fields["recommended_action"], "urgency": fields["urgency"],
                    "note": f"Multi-agent report ({fields['specialty_name']}, {fields['ai_mode']})"}
        report = {
            **fields, "session_id": session_id, "patient_id": session["patient_id"],
            "patient_name": patient["name"] if patient else "Unknown", "status": "pending", "doctor_notes": "",
            "lab_analysis": None, "version": 1, "history": [snapshot], "disclaimer": DISCLAIMER,
            "created_at": ts, "updated_at": ts,
        }
        await db.reports.update_one({"session_id": session_id}, {"$set": report}, upsert=True)
        new_status = "awaiting_test" if fields["test_required"] else "completed"
        await db.sessions.update_one({"_id": session_id}, {"$set": {
            "status": new_status, "updated_at": ts, "primary_specialty": fields["specialty"],
            "secondary_specialties": fields["secondary_specialties"], "urgency": fields["urgency"],
            "routing": fields["routing"], "conversation_stage": "submitted"}})
        log.info("Session %s multi-agent processed -> %s", session_id, new_status)
    except Exception as e:
        log.exception("Multi-agent pipeline failed for session %s: %s", session_id, type(e).__name__)
        await db.sessions.update_one({"_id": session_id}, {"$set": {"status": "in_progress", "error": "Processing failed, please submit again."}})


async def lab_update(report: dict, lab_text: str) -> dict:
    """Re-run the SAME specialist(s) with the lab results. Returns fields to $set on the report."""
    routing = report.get("routing") or {}
    routing = {**routing, "primary_specialty": report.get("specialty") or routing.get("primary_specialty", FALLBACK),
               "secondary_specialties": report.get("secondary_specialties", [])}
    fields = await assess(report["session_id"], routing=routing, lab_text=lab_text or "(no text could be read)")
    keep = ("specialty", "specialty_name", "secondary_specialties", "possible_conditions", "suggested_medicines",
            "non_drug_advice", "tests_recommended", "red_flags_found", "conflicts", "reviewer_notes", "sources_used",
            "specialist_reports", "follow_up_timeline", "confidence", "needs_manual_review", "visible_to_patient")
    return {k: fields[k] for k in keep}


async def reroute(report: dict, new_specialty: str, doctor: dict, reason: str | None) -> None:
    """Doctor re-routes a report to another specialist -> new version."""
    db = get_db()
    session_id = report["session_id"]
    try:
        old = report.get("routing") or {}
        secondary = [s for s in [report.get("specialty"), *report.get("secondary_specialties", [])] if s and s != new_specialty][:2]
        routing = {**old, "primary_specialty": new_specialty, "secondary_specialties": secondary,
                   "routing_reason": f"Re-routed by {doctor['name']}" + (f": {reason}" if reason else "."),
                   "confidence": 1.0, "mode": "doctor"}
        await agent_log(session_id, "Doctor", "reroute", {"to": new_specialty}, "manual")
        upload = await db.test_uploads.find_one({"session_id": session_id}, sort=[("uploaded_at", -1)])
        fields = await assess(session_id, routing=routing, lab_text=(upload or {}).get("extracted_text") if upload else None)
        ts = now()
        version = int(report.get("version", 1)) + 1
        await db.reports.update_one({"_id": report["_id"]}, {
            "$set": {**fields, "status": "pending", "version": version, "updated_at": ts},
            "$push": {"history": {"version": version, "kind": "rerouted", "by": doctor["name"], "at": ts,
                                  "diagnosis": fields["diagnosis"], "recommended_action": fields["recommended_action"],
                                  "urgency": fields["urgency"], "note": f"Re-routed to {fields['specialty_name']}"}},
        })
        await db.sessions.update_one({"_id": session_id}, {"$set": {
            "status": report.get("_session_status_before", "completed"), "updated_at": ts, "routing": fields["routing"],
            "primary_specialty": fields["specialty"], "secondary_specialties": fields["secondary_specialties"]}})
    except Exception as e:
        log.exception("Re-route failed for session %s: %s", session_id, type(e).__name__)
        await db.sessions.update_one({"_id": session_id}, {"$set": {"status": report.get("_session_status_before", "completed")}})
