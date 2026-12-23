import asyncio
import re
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query

from ..db import get_db
from ..models.schemas import ReportPatch, ReviewIn
from ..security import DoctorUser
from ..utils import now, oid, serialize

router = APIRouter(tags=["doctor: reports"])

LIST_FIELDS = {
    "history": 0, "possible_conditions": 0, "lab_analysis": 0,
    # multi-agent detail fields (only on the detail endpoint)
    "specialist_reports": 0, "reviewer_notes": 0, "sources_used": 0, "suggested_medicines": 0, "conflicts": 0,
    "non_drug_advice": 0,
}


@router.get("/reports")
async def list_reports(
    _: DoctorUser,
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|edited)$"),
    urgency: str | None = Query(default=None, pattern="^(low|medium|high|emergency)$"),
    q: str | None = Query(default=None, max_length=80),
    specialty: str | None = Query(default=None, max_length=40, pattern="^[a-z0-9_]+$"),
    limit: int = Query(default=100, ge=1, le=500),
):
    filt: dict = {}
    if status:
        filt["status"] = status
    if urgency:
        filt["urgency"] = urgency
    if specialty:  # multi-agent reports only (additive filter)
        filt["specialty"] = specialty
    if q and q.strip():
        filt["patient_name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    docs = await get_db().reports.find(filt, LIST_FIELDS).sort("created_at", -1).limit(limit).to_list(limit)
    return serialize(docs)


@router.get("/reports/{report_id}")
async def get_report(report_id: str, _: DoctorUser):
    db = get_db()
    report = await db.reports.find_one({"_id": oid(report_id, "report")})
    if not report:
        raise HTTPException(404, "Report not found")
    answers, uploads, session, patient = await asyncio.gather(  # four independent lookups at once
        db.answers.find({"session_id": report["session_id"]}, {"session_id": 0}).sort("order", 1).to_list(500),
        db.test_uploads.find({"session_id": report["session_id"]}, {"file_path": 0}).sort("uploaded_at", -1).to_list(20),
        db.sessions.find_one({"_id": report["session_id"]}, {"status": 1}),
        db.users.find_one({"_id": report["patient_id"]}, {"name": 1, "email": 1}),
    )
    out = serialize(report)
    out["answers"] = serialize(answers)
    out["uploads"] = serialize(uploads)
    out["session_status"] = session["status"] if session else None
    out["patient"] = serialize(patient) if patient else None
    return out


async def _review(report_id: str, doctor: dict, status: str, notes: str | None, extra: dict | None = None):
    db = get_db()
    report = await db.reports.find_one({"_id": oid(report_id, "report")})
    if not report:
        raise HTTPException(404, "Report not found")
    ts = now()
    changes = {"status": status, "updated_at": ts, "reviewed_by": doctor["_id"], "reviewed_by_name": doctor["name"], "reviewed_at": ts}
    if notes is not None:
        changes["doctor_notes"] = notes
    entry = {
        "version": report.get("version", 1), "kind": status, "by": doctor["name"], "at": ts,
        "diagnosis": report["diagnosis"], "recommended_action": report["recommended_action"], "urgency": report["urgency"],
        "note": notes or "",
    }
    if status == "approved" and report.get("multi_agent"):
        # Doctor approval releases the plan to the patient; medicines not rejected/modified become approved.
        changes["visible_to_patient"] = True
        changes["suggested_medicines"] = [
            {**m, "status": "approved" if m.get("status", "pending") == "pending" else m["status"]}
            for m in report.get("suggested_medicines", [])
        ]
    if extra:
        changes.update(extra)
        entry.update({k: v for k, v in extra.items() if k in ("diagnosis", "recommended_action", "urgency", "version")})
    res = await db.reports.find_one_and_update(
        {"_id": report["_id"]}, {"$set": changes, "$push": {"history": entry}}, return_document=True
    )
    return serialize(res)


@router.patch("/reports/{report_id}")
async def edit_report(report_id: str, body: ReportPatch, doctor: DoctorUser):
    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(400, "Nothing to update")
    report = await get_db().reports.find_one({"_id": oid(report_id, "report")}, {"version": 1})
    if not report:
        raise HTTPException(404, "Report not found")
    notes = data.pop("doctor_notes", None)
    extra = dict(data)
    if extra:  # clinical content changed -> new version
        extra["version"] = int(report.get("version", 1)) + 1
    return await _review(report_id, doctor, "edited", notes, extra)


@router.post("/reports/{report_id}/approve")
async def approve(report_id: str, doctor: DoctorUser, body: ReviewIn | None = None):
    return await _review(report_id, doctor, "approved", body.doctor_notes if body else None)


@router.post("/reports/{report_id}/reject")
async def reject(report_id: str, doctor: DoctorUser, body: ReviewIn | None = None):
    return await _review(report_id, doctor, "rejected", body.doctor_notes if body else None)


@router.get("/stats")
async def stats(_: DoctorUser, days: int = Query(default=14, ge=1, le=90)):
    db = get_db()
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=days - 1)
    statuses = ("pending", "approved", "rejected", "edited")
    # every count and list runs at the same time: one round-trip instead of nine
    total, *status_counts, emergency, awaiting_test, recent, specs = await asyncio.gather(
        db.reports.count_documents({}),
        *(db.reports.count_documents({"status": s}) for s in statuses),
        db.reports.count_documents({"urgency": "emergency"}),
        db.sessions.count_documents({"status": "awaiting_test"}),
        db.reports.find({"created_at": {"$gte": start}}, {"created_at": 1, "_id": 0}).to_list(None),
        db.reports.find({"specialty": {"$exists": True, "$ne": None}}, {"specialty": 1, "_id": 0}).to_list(None),
    )
    counts = dict(zip(statuses, status_counts))
    per_day = {(start + timedelta(days=i)).date().isoformat(): 0 for i in range(days)}
    for r in recent:
        key = r["created_at"].date().isoformat()
        if key in per_day:
            per_day[key] += 1
    out = {
        "total": total, **counts, "emergency": emergency, "awaiting_test": awaiting_test,
        "per_day": [{"date": d, "count": c} for d, c in per_day.items()],
    }
    per_spec: dict[str, int] = {}
    for r in specs:
        per_spec[r["specialty"]] = per_spec.get(r["specialty"], 0) + 1
    if per_spec:  # additive field, only when multi-agent reports exist
        out["per_specialty"] = [{"specialty": k, "count": v} for k, v in sorted(per_spec.items(), key=lambda kv: -kv[1])]
    return out
