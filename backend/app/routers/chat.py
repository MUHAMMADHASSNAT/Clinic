"""Multi-agent conversation endpoints (only when MULTI_AGENT_ENABLED=true).

Flow for the patient app:
  base questions (existing) -> POST triage-message (2-4 Codi questions) -> handoff
  -> POST specialist-message (4-6 specialist questions) -> stage "ready" -> POST submit (existing)
Emergency red flags at any point -> stage "emergency" and the session is submitted immediately.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, BackgroundTasks, HTTPException

from ..config import get_settings
from ..db import get_db
from ..models.agents import ChatMessageIn
from ..security import DoctorUser, PatientUser
from ..services import multi_agent, pipeline, specialist, triage
from ..services.clinical import extract_profile
from ..services.safety import EMERGENCY_ADVICE, answers_only, detect_red_flags
from ..services.specialties import get_specialty, specialty_names
from ..utils import now, oid, serialize
from .patient import _owned_session

router = APIRouter(tags=["multi-agent"])


def require_multi_agent() -> None:
    if not get_settings().multi_agent_enabled:
        raise HTTPException(404, "Multi-agent mode is not enabled")


@router.get("/features")
async def features():
    """Public feature flags for the frontend."""
    return {"multi_agent_enabled": get_settings().multi_agent_enabled}


async def _store_answer(s: dict, pending: dict, answer: str) -> None:
    stage, n = pending["stage"], pending["n"]
    specialty = pending.get("specialty")
    await get_db().answers.update_one(
        {"session_id": s["_id"], "question_id": f"{stage}-{specialty or 'codi'}-{n}"},
        {"$set": {"question_text": pending["text"], "answer_text": answer, "order": (1000 if stage == "triage" else 2000) + n,
                  "stage": stage, "specialty": specialty, "answered_at": now()}},
        upsert=True,
    )


def _public_routing(routing: dict, names: dict[str, str]) -> dict:
    return {
        "primary_specialty": routing["primary_specialty"],
        "primary_name": names.get(routing["primary_specialty"], routing["primary_specialty"]),
        "secondary_specialties": routing.get("secondary_specialties", []),
        "urgency": routing["urgency"],
    }


async def _emergency(s: dict, qa: list[dict], flags: list[str], background: BackgroundTasks, routing: dict | None = None) -> dict:
    """Emergency is never delayed: tell the patient now and submit the session for the doctor."""
    db = get_db()
    if routing is None:
        routing, mode = await triage.route(qa)
        routing["mode"] = mode
    routing["urgency"] = "emergency"
    names = await specialty_names()
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {
        "multi_agent": True, "conversation_stage": "emergency", "pending_question": None, "routing": routing,
        "primary_specialty": routing["primary_specialty"], "secondary_specialties": routing.get("secondary_specialties", []),
        "urgency": "emergency", "status": "processing", "updated_at": now()}, "$unset": {"error": ""}})
    await multi_agent.agent_log(s["_id"], "Master Triage Agent (Codi)", "emergency", {"red_flags": flags}, routing.get("mode", ""))
    background.add_task(pipeline.run_initial, s["_id"])
    return {"stage": "emergency", "message": EMERGENCY_ADVICE, "red_flags": flags, "routing": _public_routing(routing, names)}


async def _session_for_chat(session_id: str, patient: dict) -> dict:
    require_multi_agent()
    s = await _owned_session(session_id, patient)
    if s.get("conversation_stage") == "emergency":
        return s
    if s["status"] != "in_progress":
        raise HTTPException(409, "This session has already been submitted")
    base = await get_db().answers.count_documents({"session_id": s["_id"], "stage": {"$exists": False}})
    if base == 0:
        raise HTTPException(400, "Please answer the clinic's questions first")
    return s


@router.post("/sessions/{session_id}/triage-message")
async def triage_message(session_id: str, body: ChatMessageIn, patient: PatientUser, background: BackgroundTasks):
    db = get_db()
    s = await _session_for_chat(session_id, patient)
    stage = s.get("conversation_stage") or "triage"
    names = await specialty_names()
    if stage == "emergency":
        return {"stage": "emergency", "message": EMERGENCY_ADVICE, "routing": _public_routing(s["routing"], names)}
    if stage in ("specialist", "ready"):
        p = s.get("pending_question")
        return {"stage": stage, "question": p["text"] if p else None, "number": p["n"] if p else None,
                "max": specialist.MAX_Q, "routing": _public_routing(s["routing"], names)}

    pending = s.get("pending_question")
    asked = s.get("triage_asked", [])
    if pending and pending["stage"] == "triage":
        if not body.message:  # client re-fetching the current question
            return {"stage": "triage", "question": pending["text"], "number": pending["n"], "max": triage.MAX_Q}
        await _store_answer(s, pending, body.message)

    qa = await multi_agent.load_qa(s["_id"])
    flags = detect_red_flags(answers_only(qa))
    if flags:
        return await _emergency(s, qa, flags, background)

    q = await triage.next_question(qa, len(asked))
    if q:
        n = len(asked) + 1
        await db.sessions.update_one({"_id": s["_id"]}, {
            "$set": {"multi_agent": True, "conversation_stage": "triage", "updated_at": now(),
                     "pending_question": {"text": q, "stage": "triage", "specialty": None, "n": n}},
            "$push": {"triage_asked": q}})
        return {"stage": "triage", "question": q, "number": n, "max": triage.MAX_Q}

    t0 = time.perf_counter()
    routing, mode = await triage.route(qa)
    routing["mode"] = mode
    await multi_agent.agent_log(s["_id"], "Master Triage Agent (Codi)", "routing", {
        "primary": routing["primary_specialty"], "secondary": routing["secondary_specialties"],
        "urgency": routing["urgency"], "confidence": routing["confidence"]}, mode, t0)
    if routing["urgency"] == "emergency":
        return await _emergency(s, qa, flags, background, routing)

    spec = await get_specialty(routing["primary_specialty"])
    first = await specialist.next_question(spec, qa, extract_profile(qa), [])
    update = {"multi_agent": True, "routing": routing, "primary_specialty": spec["key"],
              "secondary_specialties": routing["secondary_specialties"], "urgency": routing["urgency"], "updated_at": now()}
    if first:
        update |= {"conversation_stage": "specialist", "specialist_asked": [first],
                   "pending_question": {"text": first, "stage": "specialist", "specialty": spec["key"], "n": 1}}
    else:
        update |= {"conversation_stage": "ready", "pending_question": None}
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": update})
    return {"stage": "handoff" if first else "ready", "routing": _public_routing(routing, names),
            "specialty": {"key": spec["key"], "name": spec["name"]}, "question": first, "number": 1 if first else None,
            "max": specialist.MAX_Q}


@router.post("/sessions/{session_id}/specialist-message")
async def specialist_message(session_id: str, body: ChatMessageIn, patient: PatientUser, background: BackgroundTasks):
    db = get_db()
    s = await _session_for_chat(session_id, patient)
    stage = s.get("conversation_stage")
    names = await specialty_names()
    if stage == "emergency":
        return {"stage": "emergency", "message": EMERGENCY_ADVICE, "routing": _public_routing(s["routing"], names)}
    if stage == "ready":
        return {"stage": "ready"}
    if stage != "specialist":
        raise HTTPException(409, "Please finish talking to Codi first")

    spec = await get_specialty(s.get("primary_specialty"))
    pending = s.get("pending_question")
    asked = s.get("specialist_asked", [])
    if pending and pending["stage"] == "specialist":
        if not body.message:
            return {"stage": "specialist", "question": pending["text"], "number": pending["n"], "max": specialist.MAX_Q,
                    "specialty": {"key": spec["key"], "name": spec["name"]}}
        await _store_answer(s, pending, body.message)

    qa = await multi_agent.load_qa(s["_id"])
    flags = detect_red_flags(answers_only(qa))
    if flags:
        return await _emergency(s, qa, flags, background, s.get("routing"))

    q = await specialist.next_question(spec, qa, extract_profile(qa), asked)
    if q:
        n = len(asked) + 1
        await db.sessions.update_one({"_id": s["_id"]}, {
            "$set": {"pending_question": {"text": q, "stage": "specialist", "specialty": spec["key"], "n": n}, "updated_at": now()},
            "$push": {"specialist_asked": q}})
        return {"stage": "specialist", "question": q, "number": n, "max": specialist.MAX_Q,
                "specialty": {"key": spec["key"], "name": spec["name"]}}
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"conversation_stage": "ready", "pending_question": None, "updated_at": now()}})
    await multi_agent.agent_log(s["_id"], f"{spec['name']} Assistant", "follow-up complete", {"questions": len(asked)}, "")
    return {"stage": "ready"}


@router.get("/sessions/{session_id}/agent-trace")
async def agent_trace(session_id: str, _: DoctorUser):
    require_multi_agent()
    sid = oid(session_id, "session")
    docs = await get_db().agent_logs.find({"session_id": sid}).sort("at", 1).to_list(500)
    return serialize(docs)
