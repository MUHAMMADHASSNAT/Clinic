from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from ..config import get_settings
from ..db import get_db
from ..security import CurrentUser
from ..utils import oid

router = APIRouter(tags=["files"])


@router.get("/files/{upload_id}")
async def get_file(upload_id: str, user: CurrentUser):
    """Protected file download: doctors, or the patient who owns the session."""
    db = get_db()
    up = await db.test_uploads.find_one({"_id": oid(upload_id, "file")})
    if not up:
        raise HTTPException(404, "File not found")
    if user["role"] != "doctor":
        s = await db.sessions.find_one({"_id": up["session_id"]}, {"patient_id": 1})
        if not s or s["patient_id"] != user["_id"]:
            raise HTTPException(404, "File not found")
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    media_type = up.get("mime_type", "application/octet-stream")
    base = get_settings().upload_dir.resolve()
    path = (base / up["file_path"]).resolve()
    if base in path.parents and path.exists():
        return FileResponse(path, media_type=media_type, headers=headers)
    blob = await db.file_blobs.find_one({"_id": up["_id"]})
    if blob:
        return Response(content=bytes(blob["data"]), media_type=media_type, headers=headers)
    raise HTTPException(404, "File not found")
