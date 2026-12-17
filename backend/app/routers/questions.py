import asyncio

from fastapi import APIRouter, HTTPException

from ..db import get_db
from ..models.schemas import QuestionIn, QuestionUpdate, ReorderIn
from ..security import DoctorUser
from ..services.language import DEFAULT_QUESTIONS_UR
from ..utils import now, oid, serialize

router = APIRouter(prefix="/questions", tags=["doctor: questions"])

# Questions are clinic-wide: every doctor sees and edits the same list (doctor_id records the author).


@router.get("")
async def list_questions(_: DoctorUser):
    docs = await get_db().questions.find().sort([("order", 1), ("created_at", 1)]).to_list(500)
    for d in docs:  # show the built-in Roman Urdu version of the default questions
        d["text_ur"] = d.get("text_ur") or DEFAULT_QUESTIONS_UR.get(d["text"])
    return serialize(docs)


@router.post("", status_code=201)
async def create_question(body: QuestionIn, doctor: DoctorUser):
    db = get_db()
    last = await db.questions.find().sort("order", -1).limit(1).to_list(1)
    order = (last[0]["order"] + 1) if last else 0
    doc = {"doctor_id": doctor["_id"], "text": body.text, "order": order, "active": body.active, "created_at": now()}
    if body.text_ur and body.text_ur.strip():
        doc["text_ur"] = " ".join(body.text_ur.split())
    res = await db.questions.insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize(doc)


# Declared before /{question_id} so "reorder" is not captured as an id.
@router.put("/reorder")
async def reorder(body: ReorderIn, _: DoctorUser):
    db = get_db()
    ids = [oid(i, "question") for i in body.ids]
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "Duplicate ids in reorder list")
    count = await db.questions.count_documents({"_id": {"$in": ids}})
    if count != len(ids):
        raise HTTPException(400, "Some questions do not exist")
    await asyncio.gather(*(db.questions.update_one({"_id": i}, {"$set": {"order": n}}) for n, i in enumerate(ids)))
    docs = await db.questions.find().sort("order", 1).to_list(500)
    return serialize(docs)


@router.put("/{question_id}")
async def update_question(question_id: str, body: QuestionUpdate, _: DoctorUser):
    changes = body.model_dump(exclude_none=True)
    if "text" in changes:
        changes["text"] = " ".join(changes["text"].split())
    if "text_ur" in changes:
        changes["text_ur"] = " ".join(changes["text_ur"].split())
    if not changes:
        raise HTTPException(400, "Nothing to update")
    db = get_db()
    res = await db.questions.find_one_and_update({"_id": oid(question_id, "question")}, {"$set": changes}, return_document=True)
    if not res:
        raise HTTPException(404, "Question not found")
    return serialize(res)


@router.delete("/{question_id}", status_code=204)
async def delete_question(question_id: str, _: DoctorUser):
    res = await get_db().questions.delete_one({"_id": oid(question_id, "question")})
    if res.deleted_count == 0:
        raise HTTPException(404, "Question not found")
