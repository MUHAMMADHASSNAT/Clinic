"""Knowledge base management (doctor only, MULTI_AGENT_ENABLED=true)."""
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from ..config import get_settings
from ..db import get_db
from ..security import DoctorUser
from ..services import rag
from ..services.specialties import all_specialties
from ..utils import oid, serialize
from .chat import require_multi_agent

router = APIRouter(tags=["doctor: knowledge"])
ALLOWED_EXT = (".pdf", ".txt", ".md")


async def _valid_folder(specialty: str) -> str:
    specs = await all_specialties()
    for s in specs:
        if specialty in (s["key"], s.get("knowledge_folder")):
            return s.get("knowledge_folder") or s["key"]
    raise HTTPException(404, "Unknown specialty")


@router.post("/knowledge/upload", status_code=201)
async def upload(doctor: DoctorUser, specialty: str = Form(..., max_length=40), title: str = Form(default="", max_length=200),
                 file: UploadFile = File(...)):
    require_multi_agent()
    folder = await _valid_folder(specialty)
    name = (file.filename or "document")[-150:].replace("/", "_").replace("\\", "_")
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(415, "Only PDF, TXT or MD files are allowed")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := await file.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is too large. Maximum size is {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    if ext == ".pdf" and not bytes(data[:5]) == b"%PDF-":
        raise HTTPException(415, "This file is not a valid PDF")
    if ext != ".pdf":
        try:
            bytes(data).decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(415, "Text files must be UTF-8") from None
    text = rag.read_file_text(bytes(data), ext)
    if len(text.strip()) < 20:
        raise HTTPException(422, "No readable text was found in this file")
    doc = await rag.ingest_document(folder, title.strip() or rag._title_from(text, name.rsplit(".", 1)[0]), text,
                                    filename=name, source="upload", uploaded_by=doctor["_id"])
    doc.pop("text", None)
    return serialize(doc)


@router.get("/knowledge")
async def list_docs(_: DoctorUser, specialty: str | None = Query(default=None, max_length=40)):
    require_multi_agent()
    filt = {"specialty": specialty} if specialty else {}
    docs = await get_db().knowledge_docs.find(filt, {"text": 0}).sort("created_at", -1).to_list(500)
    return {"documents": serialize(docs), "search_backend": rag.search_backend(), "embedding_model": rag.embedding_label()}


@router.delete("/knowledge/{doc_id}", status_code=204)
async def delete_doc(doc_id: str, _: DoctorUser):
    require_multi_agent()
    if not await rag.delete_document(oid(doc_id, "document")):
        raise HTTPException(404, "Document not found")


@router.post("/knowledge/reindex")
async def reindex(_: DoctorUser, specialty: str | None = Query(default=None, max_length=40)):
    require_multi_agent()
    return await rag.reindex(specialty)


@router.get("/knowledge/search")
async def search(_: DoctorUser, specialty: str = Query(..., max_length=40), q: str = Query(..., min_length=2, max_length=300)):
    """Try retrieval for one specialty (used by the Knowledge Base page)."""
    require_multi_agent()
    folder = await _valid_folder(specialty)
    return await rag.retrieve(folder, q)
