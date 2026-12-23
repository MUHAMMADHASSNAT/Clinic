"""MongoDB access (Motor). Tests can swap the database with set_database()."""
import asyncio

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from .config import get_settings

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


def get_db() -> AsyncIOMotorDatabase:
    global _client, _db
    if _db is None:
        settings = get_settings()
        _client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000, uuidRepresentation="standard")
        _db = _client[settings.db_name]
    return _db


def set_database(db) -> None:
    """Used by tests to inject a mock database."""
    global _db
    _db = db


async def close_db() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client, _db = None, None


async def ensure_indexes(db: AsyncIOMotorDatabase | None = None) -> None:
    db = db if db is not None else get_db()
    # all index builds run at the same time (one round-trip instead of one per index)
    await asyncio.gather(
        db.users.create_index([("email", ASCENDING)], unique=True),
        db.users.create_index([("name", ASCENDING)]),
        db.questions.create_index([("doctor_id", ASCENDING)]),
        db.questions.create_index([("order", ASCENDING)]),
        db.sessions.create_index([("patient_id", ASCENDING), ("created_at", DESCENDING)]),
        db.answers.create_index([("session_id", ASCENDING), ("question_id", ASCENDING)], unique=True),
        db.reports.create_index([("session_id", ASCENDING)], unique=True),
        db.reports.create_index([("patient_id", ASCENDING)]),
        db.reports.create_index([("status", ASCENDING), ("created_at", DESCENDING)]),
        db.test_uploads.create_index([("session_id", ASCENDING)]),
        db.reports.create_index([("specialty", ASCENDING)]),
        db.specialties.create_index([("key", ASCENDING)], unique=True),
        db.knowledge_docs.create_index([("specialty", ASCENDING)]),
        db.knowledge_chunks.create_index([("specialty", ASCENDING), ("doc_id", ASCENDING)]),
        db.agent_logs.create_index([("session_id", ASCENDING), ("at", ASCENDING)]),
        db.reports.create_index([("created_at", DESCENDING)]),  # unfiltered newest-first list
    )
