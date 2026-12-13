"""Doctor actions on multi-agent reports: per-medicine review and re-routing (MULTI_AGENT_ENABLED=true)."""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException

from ..db import get_db
from ..models.agents import MedicineModifyIn, MedicineReviewIn, RerouteIn
from ..security import DoctorUser
from ..services import multi_agent
from ..services.specialties import all_specialties
from ..utils import now, oid, serialize
from .chat import require_multi_agent

router = APIRouter(tags=["doctor: multi-agent reports"])


async def _report(report_id: str) -> dict:
    r = await get_db().reports.find_one({"_id": oid(report_id, "report")})
    if not r:
        raise HTTPException(404, "Report not found")
    if not r.get("multi_agent"):
        raise HTTPException(400, "This report was not created by the multi-agent flow")
    return r


async def _set_medicine(report_id: str, index: int, doctor: dict, status: Literal["approved", "rejected", "modified"],
                        fields: dict | None = None, note: str | None = None):
    require_multi_agent()
    r = await _report(report_id)
    meds = r.get("suggested_medicines") or []
    if not 0 <= index < len(meds):
        raise HTTPException(404, "Medicine not found")
    prefix = f"suggested_medicines.{index}"
    update = {f"{prefix}.status": status, f"{prefix}.reviewed_by": doctor["name"], f"{prefix}.reviewed_at": now(),
              "updated_at": now()}
    if note is not None:
        update[f"{prefix}.doctor_note"] = note
    for k, v in (fields or {}).items():
        update[f"{prefix}.{k}"] = v
    res = await get_db().reports.find_one_and_update({"_id": r["_id"]}, {"$set": update}, return_document=True)
    return serialize(res)


@router.post("/reports/{report_id}/medicines/{index}/approve")
async def approve_medicine(report_id: str, index: int, doctor: DoctorUser, body: MedicineReviewIn | None = None):
    return await _set_medicine(report_id, index, doctor, "approved", note=body.doctor_note if body else None)


@router.post("/reports/{report_id}/medicines/{index}/reject")
async def reject_medicine(report_id: str, index: int, doctor: DoctorUser, body: MedicineReviewIn | None = None):
    return await _set_medicine(report_id, index, doctor, "rejected", note=body.doctor_note if body else None)


@router.post("/reports/{report_id}/medicines/{index}/modify")
async def modify_medicine(report_id: str, index: int, body: MedicineModifyIn, doctor: DoctorUser):
    data = body.model_dump(exclude_none=True)
    note = data.pop("doctor_note", None)
    if not data and note is None:
        raise HTTPException(400, "Nothing to update")
    return await _set_medicine(report_id, index, doctor, "modified", fields=data, note=note)


@router.post("/reports/{report_id}/reroute", status_code=202)
async def reroute(report_id: str, body: RerouteIn, doctor: DoctorUser, background: BackgroundTasks):
    require_multi_agent()
    db = get_db()
    r = await _report(report_id)
    specs = {s["key"]: s for s in await all_specialties(include_disabled=False)}
    if body.specialty not in specs:
        raise HTTPException(404, "Unknown or disabled specialty")
    session = await db.sessions.find_one({"_id": r["session_id"]}, {"status": 1})
    if session and session["status"] in ("processing", "reprocessing"):
        raise HTTPException(409, "The AI is still working on this report")
    r["_session_status_before"] = (session or {}).get("status", "completed")
    await db.sessions.update_one({"_id": r["session_id"]}, {"$set": {"status": "reprocessing", "updated_at": now()}})
    background.add_task(multi_agent.reroute, r, body.specialty, doctor, body.reason)
    return {"status": "reprocessing", "specialty": body.specialty}
