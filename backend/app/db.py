"""MongoDB access (Motor). Tests can swap the database with set_database()."""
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
    await db.users.create_index([("email", ASCENDING)], unique=True)
    await db.users.create_index([("name", ASCENDING)])
    await db.questions.create_index([("doctor_id", ASCENDING)])
    await db.questions.create_index([("order", ASCENDING)])
    await db.sessions.create_index([("patient_id", ASCENDING), ("created_at", DESCENDING)])
    await db.answers.create_index([("session_id", ASCENDING), ("question_id", ASCENDING)], unique=True)
    await db.reports.create_index([("session_id", ASCENDING)], unique=True)
    await db.reports.create_index([("patient_id", ASCENDING)])
    await db.reports.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    await db.test_uploads.create_index([("session_id", ASCENDING)])
    # multi-agent collections (additive)
    await db.reports.create_index([("specialty", ASCENDING)])
    await db.specialties.create_index([("key", ASCENDING)], unique=True)
    await db.knowledge_docs.create_index([("specialty", ASCENDING)])
    await db.knowledge_chunks.create_index([("specialty", ASCENDING), ("doc_id", ASCENDING)])
    await db.agent_logs.create_index([("session_id", ASCENDING), ("at", ASCENDING)])
