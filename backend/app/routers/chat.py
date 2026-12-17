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
from ..models.agents import AnswerCheckIn, ChatMessageIn
from ..security import DoctorUser, PatientUser
from ..services import multi_agent, pipeline, specialist, triage
from ..services.answer_check import MAX_REASK, check_answer, reask_text
from ..services.clinical import extract_profile
from ..services.language import DEFAULT_QUESTIONS_UR, pick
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


def _lang(s: dict, body: ChatMessageIn | None = None) -> str:
    if body is not None and body.language:
        return body.language
    return s.get("language") or "en"


def _asked(items: list) -> list[dict]:
    """triage_asked / specialist_asked hold {id, en}; sessions from before this change hold plain strings."""
    return [a if isinstance(a, dict) else {"id": None, "en": a} for a in (items or [])]


def _pending(item: dict, stage: str, specialty: str | None, n: int) -> dict:
    return {"text": item["en"], "ur": item.get("ur"), "id": item.get("id"), "stage": stage, "specialty": specialty,
            "n": n, "reask": 0, "yes_flag": item.get("yes_flag")}


def _shown(p: dict, lang: str) -> str:
    return pick(lang, p["text"], p.get("ur"))


async def _store_answer(s: dict, pending: dict, answer: str, unclear: bool = False) -> None:
    stage, n = pending["stage"], pending["n"]
    specialty = pending.get("specialty")
    confirms = None
    if pending.get("yes_flag") and specialist.confirms_yes(answer):
        confirms = specialist.CONFIRM_TEXT.get(pending["yes_flag"], pending["yes_flag"])
    await get_db().answers.update_one(
        {"session_id": s["_id"], "question_id": f"{stage}-{specialty or 'codi'}-{n}"},
        {"$set": {"question_text": pending["text"], "answer_text": answer, "order": (1000 if stage == "triage" else 2000) + n,
                  "stage": stage, "specialty": specialty, "bank_id": pending.get("id"), "unclear": unclear,
                  "question_shown": pending.get("ur") if s.get("language") == "ur" else None,
                  "confirms": confirms, "answered_at": now()}},
        upsert=True,
    )


async def _take_answer(s: dict, pending: dict, message: str, lang: str) -> dict | None:
    """Check the answer. Unclear or wrong-kind answers get ONE rephrased re-ask; a second unclear
    answer is stored as it is (marked unclear) so the patient is never stuck on a question."""
    ok, hint = check_answer(pending["text"], message)
    if not ok and pending.get("reask", 0) < MAX_REASK:
        await get_db().sessions.update_one({"_id": s["_id"]}, {"$set": {
            "pending_question.reask": pending.get("reask", 0) + 1, "updated_at": now()}})
        return {"reask": True, "question": reask_text(_shown(pending, lang), hint, lang)}
    await _store_answer(s, pending, message, unclear=not ok)
    return None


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


def _turn(stage: str, p: dict, lang: str, maximum: int, **extra) -> dict:
    return {"stage": stage, "question": _shown(p, lang), "question_en": p["text"], "number": p["n"], "max": maximum,
            "language": lang, "reask": False, **extra}


@router.post("/sessions/{session_id}/triage-message")
async def triage_message(session_id: str, body: ChatMessageIn, patient: PatientUser, background: BackgroundTasks):
    db = get_db()
    s = await _session_for_chat(session_id, patient)
    lang = _lang(s, body)
    if s.get("language") != lang:
        await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"language": lang}})
        s["language"] = lang
    stage = s.get("conversation_stage") or "triage"
    names = await specialty_names()
    if stage == "emergency":
        return {"stage": "emergency", "message": EMERGENCY_ADVICE, "routing": _public_routing(s["routing"], names)}
    if stage in ("specialist", "ready"):
        p = s.get("pending_question")
        return {"stage": stage, "question": _shown(p, lang) if p else None, "number": p["n"] if p else None,
                "max": specialist.MAX_Q, "language": lang, "routing": _public_routing(s["routing"], names)}

    pending = s.get("pending_question")
    asked = _asked(s.get("triage_asked", []))
    if pending and pending["stage"] == "triage":
        if not body.message:  # client re-fetching the current question
            return _turn("triage", pending, lang, triage.MAX_Q)
        retry = await _take_answer(s, pending, body.message, lang)
        if retry:
            return {**_turn("triage", pending, lang, triage.MAX_Q), **retry}

    qa = await multi_agent.load_qa(s["_id"])
    flags = detect_red_flags(answers_only(qa))
    if flags:
        return await _emergency(s, qa, flags, background)

    item = await triage.next_question_item(qa, asked, lang)
    if item:
        n = len(asked) + 1
        p = _pending(item, "triage", None, n)
        await db.sessions.update_one({"_id": s["_id"]}, {
            "$set": {"multi_agent": True, "conversation_stage": "triage", "updated_at": now(), "pending_question": p},
            "$push": {"triage_asked": {"id": item.get("id"), "en": item["en"]}}})
        return _turn("triage", p, lang, triage.MAX_Q)

    t0 = time.perf_counter()
    routing, mode = await triage.route(qa)
    routing["mode"] = mode
    await multi_agent.agent_log(s["_id"], "Master Triage Agent (Codi)", "routing", {
        "primary": routing["primary_specialty"], "secondary": routing["secondary_specialties"],
        "urgency": routing["urgency"], "confidence": routing["confidence"]}, mode, t0)
    if routing["urgency"] == "emergency":
        return await _emergency(s, qa, flags, background, routing)

    spec = await get_specialty(routing["primary_specialty"])
    first, reason = await specialist.next_question_item(spec, qa, extract_profile(qa), [], lang)
    update = {"multi_agent": True, "routing": routing, "primary_specialty": spec["key"],
              "secondary_specialties": routing["secondary_specialties"], "urgency": routing["urgency"], "updated_at": now()}
    p = _pending(first, "specialist", spec["key"], 1) if first else None
    if first:
        update |= {"conversation_stage": "specialist", "specialist_asked": [{"id": first.get("id"), "en": first["en"]}],
                   "pending_question": p}
        await multi_agent.agent_log(s["_id"], f"{spec['name']} Assistant", "question 1", {"id": first.get("id"), "why": reason}, "")
    else:
        update |= {"conversation_stage": "ready", "pending_question": None}
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": update})
    out = {"stage": "handoff" if first else "ready", "routing": _public_routing(routing, names),
           "specialty": {"key": spec["key"], "name": spec["name"]}, "question": None, "number": None,
           "max": specialist.MAX_Q, "language": lang}
    if p:
        out |= {"question": _shown(p, lang), "question_en": p["text"], "number": 1, "reask": False}
    return out


@router.post("/sessions/{session_id}/specialist-message")
async def specialist_message(session_id: str, body: ChatMessageIn, patient: PatientUser, background: BackgroundTasks):
    db = get_db()
    s = await _session_for_chat(session_id, patient)
    lang = _lang(s, body)
    stage = s.get("conversation_stage")
    names = await specialty_names()
    if stage == "emergency":
        return {"stage": "emergency", "message": EMERGENCY_ADVICE, "routing": _public_routing(s["routing"], names)}
    if stage == "ready":
        return {"stage": "ready"}
    if stage != "specialist":
        raise HTTPException(409, "Please finish talking to Codi first")

    spec = await get_specialty(s.get("primary_specialty"))
    spec_out = {"key": spec["key"], "name": spec["name"]}
    pending = s.get("pending_question")
    asked = _asked(s.get("specialist_asked", []))
    if pending and pending["stage"] == "specialist":
        if not body.message:
            return _turn("specialist", pending, lang, specialist.MAX_Q, specialty=spec_out)
        retry = await _take_answer(s, pending, body.message, lang)
        if retry:
            return {**_turn("specialist", pending, lang, specialist.MAX_Q, specialty=spec_out), **retry}

    qa = await multi_agent.load_qa(s["_id"])
    flags = detect_red_flags(answers_only(qa))
    if flags:
        return await _emergency(s, qa, flags, background, s.get("routing"))

    item, reason = await specialist.next_question_item(spec, qa, extract_profile(qa), asked, lang)
    if item:
        n = len(asked) + 1
        p = _pending(item, "specialist", spec["key"], n)
        await db.sessions.update_one({"_id": s["_id"]}, {
            "$set": {"pending_question": p, "updated_at": now()},
            "$push": {"specialist_asked": {"id": item.get("id"), "en": item["en"]}}})
        await multi_agent.agent_log(s["_id"], f"{spec['name']} Assistant", f"question {n}", {"id": item.get("id"), "why": reason}, "")
        return _turn("specialist", p, lang, specialist.MAX_Q, specialty=spec_out)
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"conversation_stage": "ready", "pending_question": None, "updated_at": now()}})
    await multi_agent.agent_log(s["_id"], f"{spec['name']} Assistant", "follow-up complete", {"questions": len(asked), "why": reason}, "")
    return {"stage": "ready"}


@router.post("/sessions/{session_id}/check-answer")
async def check_base_answer(session_id: str, body: AnswerCheckIn, patient: PatientUser):
    """Does this answer actually answer the clinic's question? Works in both modes (flag on or off).
    `accept` tells the app to save it: true when it is fine, or when the question was already re-asked once."""
    db = get_db()
    s = await _owned_session(session_id, patient)
    q = await db.questions.find_one({"_id": oid(body.question_id, "question")})
    if not q:
        raise HTTPException(404, "Question not found")
    lang = body.language or s.get("language") or "en"
    if body.language and s.get("language") != body.language:
        await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"language": body.language}})
    ok, hint = check_answer(q["text"], body.answer_text)
    if ok:
        return {"ok": True, "accept": True, "question": None}
    if body.attempt >= MAX_REASK:
        return {"ok": False, "accept": True, "question": None}
    shown = pick(lang, q["text"], q.get("text_ur") or DEFAULT_QUESTIONS_UR.get(q["text"]))
    return {"ok": False, "accept": False, "question": reask_text(shown, hint, lang)}


@router.get("/sessions/{session_id}/agent-trace")
async def agent_trace(session_id: str, _: DoctorUser):
    require_multi_agent()
    sid = oid(session_id, "session")
    docs = await get_db().agent_logs.find({"session_id": sid}).sort("at", 1).to_list(500)
    return serialize(docs)
