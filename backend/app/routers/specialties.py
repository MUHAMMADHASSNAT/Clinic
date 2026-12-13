"""Specialty configuration (doctor only, MULTI_AGENT_ENABLED=true). Adding a specialist needs no code change."""
from fastapi import APIRouter, HTTPException

from ..db import get_db
from ..models.agents import SpecialtyIn, SpecialtyUpdate
from ..security import CurrentUser, DoctorUser
from ..services.specialties import FALLBACK, all_specialties, ensure_seeded
from ..utils import now
from .chat import require_multi_agent

router = APIRouter(tags=["doctor: specialties"])


@router.get("/specialties")
async def list_specialties(_: CurrentUser):
    require_multi_agent()
    specs = await all_specialties()
    counts = {}
    async for row in get_db().knowledge_docs.aggregate([{"$group": {"_id": "$specialty", "n": {"$sum": 1}}}]):
        counts[row["_id"]] = row["n"]
    return [{**s, "knowledge_docs": counts.get(s.get("knowledge_folder") or s["key"], 0)} for s in specs]


@router.post("/specialties", status_code=201)
async def create_specialty(body: SpecialtyIn, _: DoctorUser):
    require_multi_agent()
    db = get_db()
    await ensure_seeded()
    if await db.specialties.find_one({"key": body.key}):
        raise HTTPException(409, "A specialty with this key already exists")
    doc = body.model_dump()
    doc["knowledge_folder"] = doc["knowledge_folder"] or doc["key"]
    doc["created_at"] = now()
    await db.specialties.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/specialties/{key}")
async def update_specialty(key: str, body: SpecialtyUpdate, _: DoctorUser):
    require_multi_agent()
    db = get_db()
    await ensure_seeded()
    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(400, "Nothing to update")
    if key == FALLBACK and data.get("enabled") is False:
        raise HTTPException(400, "The General Physician is the fallback and cannot be disabled")
    data["updated_at"] = now()
    res = await db.specialties.find_one_and_update({"key": key}, {"$set": data}, return_document=True, projection={"_id": 0})
    if not res:
        raise HTTPException(404, "Specialty not found")
    return res


@router.delete("/specialties/{key}", status_code=204)
async def delete_specialty(key: str, _: DoctorUser):
    require_multi_agent()
    if key == FALLBACK:
        raise HTTPException(400, "The General Physician is the fallback and cannot be deleted")
    db = get_db()
    await ensure_seeded()
    res = await db.specialties.delete_one({"key": key})
    if res.deleted_count == 0:
        raise HTTPException(404, "Specialty not found")
