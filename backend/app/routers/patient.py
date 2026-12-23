import asyncio
import uuid

from bson import Binary
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from ..config import get_settings
from ..db import get_db
from ..models.schemas import DISCLAIMER, AnswerIn
from ..security import CurrentUser, PatientUser
from ..services import pipeline
from ..services.answer_check import base_verdict
from ..services.language import DEFAULT_QUESTIONS_UR
from ..services.report_extract import ALLOWED, extract_text, sniff_type
from ..utils import now, oid, serialize

router = APIRouter(tags=["patient"])

PATIENT_REPORT_FIELDS = (
    "id", "status", "urgency", "test_required", "test_name", "test_reason", "patient_friendly_summary",
    "recommended_action", "symptoms_summary", "version", "disclaimer", "created_at", "updated_at", "red_flags",
)


def _patient_plan(r: dict) -> dict:
    """Multi-agent reports: medicines stay hidden until the doctor approves (visible_to_patient)."""
    out = {"multi_agent": True, "specialty": r.get("specialty"), "specialty_name": r.get("specialty_name"),
           "visible_to_patient": bool(r.get("visible_to_patient")), "plan": None}
    if r.get("urgency") != "emergency" and not out["visible_to_patient"]:
        out["recommended_action"] = "Your doctor is reviewing your report. You will see your treatment plan here once it is approved."
    if out["visible_to_patient"]:
        meds = [
            {k: m.get(k) for k in ("generic_name", "brand_examples", "dose_range", "frequency", "duration", "purpose", "warnings", "doctor_note")}
            for m in r.get("suggested_medicines", []) if m.get("status") in ("approved", "modified")
        ]
        out["plan"] = {"medicines": meds, "advice": r.get("non_drug_advice", []), "tests": r.get("tests_recommended", []),
                       "follow_up": r.get("follow_up_timeline", ""), "disclaimer": r.get("specialist_disclaimer", "")}
    return out


@router.get("/patient/questions")
async def active_questions(_: PatientUser):
    docs = await get_db().questions.find({"active": True}, {"text": 1, "text_ur": 1, "order": 1}).sort("order", 1).to_list(200)
    for d in docs:  # Roman Urdu: the doctor's own version, else the built-in one for the default questions
        d["text_ur"] = d.get("text_ur") or DEFAULT_QUESTIONS_UR.get(d["text"])
    return serialize(docs)


@router.post("/sessions", status_code=201)
async def start_session(patient: PatientUser):
    db = get_db()
    n = await db.questions.count_documents({"active": True})
    if n == 0:
        raise HTTPException(409, "The clinic has not set up any questions yet. Please try again later.")
    doc = {"patient_id": patient["_id"], "status": "in_progress", "created_at": now(), "updated_at": now()}
    res = await db.sessions.insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize(doc)


@router.get("/sessions")
async def my_sessions(patient: PatientUser):
    docs = await get_db().sessions.find({"patient_id": patient["_id"]}).sort("created_at", -1).limit(20).to_list(20)
    return serialize(docs)


async def _owned_session(session_id: str, user: dict) -> dict:
    s = await get_db().sessions.find_one({"_id": oid(session_id, "session")})
    if not s:
        raise HTTPException(404, "Session not found")
    if user["role"] == "patient" and s["patient_id"] != user["_id"]:
        raise HTTPException(404, "Session not found")  # do not reveal existence
    return s


@router.post("/sessions/{session_id}/answers")
async def save_answer(session_id: str, body: AnswerIn, patient: PatientUser):
    db = get_db()
    s, q = await asyncio.gather(  # independent lookups: one round-trip instead of two
        _owned_session(session_id, patient),
        db.questions.find_one({"_id": oid(body.question_id, "question"), "active": True}),
    )
    if s["status"] != "in_progress":
        raise HTTPException(409, "This session has already been submitted")
    if not q:
        raise HTTPException(404, "Question not found")
    if body.check:  # check and save in one request (the app used to call /check-answer first)
        lang = body.language or s.get("language") or "en"
        verdict = base_verdict(q, body.answer_text, body.attempt, lang)
        if body.language and s.get("language") != body.language:
            await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"language": body.language}})
        if not verdict["accept"]:
            return {"ok": False, "saved": False, "accept": False, "question": verdict["question"]}
    await db.answers.update_one(
        {"session_id": s["_id"], "question_id": q["_id"]},
        {"$set": {"question_text": q["text"], "answer_text": body.answer_text, "order": q["order"], "answered_at": now()}},
        upsert=True,
    )
    count = await db.answers.count_documents({"session_id": s["_id"]})
    return {"ok": True, "saved": True, "accept": True, "question": None, "answered": count}


@router.post("/sessions/{session_id}/submit", status_code=202)
async def submit(session_id: str, patient: PatientUser, background: BackgroundTasks):
    db = get_db()
    s = await _owned_session(session_id, patient)
    if s["status"] != "in_progress":
        raise HTTPException(409, "This session has already been submitted")
    if await db.answers.count_documents({"session_id": s["_id"]}) == 0:
        raise HTTPException(400, "Please answer at least one question before submitting")
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"status": "processing", "updated_at": now()}, "$unset": {"error": ""}})
    background.add_task(pipeline.run_initial, s["_id"])
    return {"status": "processing"}


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, user: CurrentUser):
    db = get_db()
    s = await _owned_session(session_id, user)
    report = await db.reports.find_one({"session_id": s["_id"]})
    answered = await db.answers.count_documents({"session_id": s["_id"]})
    out = serialize(s)
    out["answered"] = answered
    out["disclaimer"] = DISCLAIMER
    if report:
        r = serialize(report)
        pr = {k: r.get(k) for k in PATIENT_REPORT_FIELDS}
        if r.get("status") in ("approved", "edited"):
            pr["doctor_notes"] = r.get("doctor_notes", "")
        if r.get("multi_agent"):
            pr.update(_patient_plan(r))
            pr["reviewed_by_name"] = r.get("reviewed_by_name")
        if r.get("lab_analysis"):
            pr["lab_findings"] = r["lab_analysis"].get("key_findings", [])
        out["report"] = pr
    else:
        out["report"] = None
    return out


@router.post("/sessions/{session_id}/upload-test", status_code=202)
async def upload_test(session_id: str, patient: PatientUser, background: BackgroundTasks, file: UploadFile = File(...)):
    settings = get_settings()
    db = get_db()
    s = await _owned_session(session_id, patient)
    if s["status"] != "awaiting_test":
        raise HTTPException(409, "This session is not waiting for a test report")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := await file.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is too large. Maximum size is {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    mime = sniff_type(bytes(data[:16]))
    if mime not in ALLOWED:
        raise HTTPException(415, "Only PDF, JPG or PNG files are allowed")

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ALLOWED[mime]}"
    path = settings.upload_dir / stored_name
    path.write_bytes(bytes(data))

    original = (file.filename or "report")[-120:].replace("/", "_").replace("\\", "_")
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"status": "reprocessing", "updated_at": now()}, "$unset": {"error": ""}})
    extracted = await extract_text(path, mime)
    upload = {
        "session_id": s["_id"], "file_path": stored_name, "file_name": original, "mime_type": mime,
        "size": len(data), "extracted_text": extracted, "analysis": None, "uploaded_at": now(),
    }
    res = await db.test_uploads.insert_one(upload)
    if settings.file_storage == "mongo":
        await db.file_blobs.insert_one({"_id": res.inserted_id, "data": Binary(bytes(data))})
    background.add_task(pipeline.run_lab, s["_id"], res.inserted_id)
    return {"status": "reprocessing", "upload_id": str(res.inserted_id)}
