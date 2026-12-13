import os
import tempfile
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

os.environ["AI_MOCK_MODE"] = "true"
os.environ["MULTI_AGENT_ENABLED"] = "false"  # tests turn it on explicitly (fixture `multi`)
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="hst-test-uploads-")

from app import db as dbmod  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

get_settings.cache_clear()


@pytest.fixture
async def client():
    mock_db = AsyncMongoMockClient()["hst_test"]
    dbmod.set_database(mock_db)
    await dbmod.ensure_indexes(mock_db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    dbmod.set_database(None)


async def _register(client, role: str, email: str) -> dict:
    r = await client.post("/api/auth/register", json={"name": f"Test {role}", "email": email, "password": "Passw0rd!", "role": role})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def doctor(client):
    return await _register(client, "doctor", "doc@test.com")


@pytest.fixture
async def patient(client):
    return await _register(client, "patient", "pat@test.com")


@pytest.fixture
def lab_pdf(tmp_path: Path) -> bytes:
    """Minimal valid PDF containing lab text."""
    text = "Fasting Blood Glucose 168 mg/dL  HbA1c 7.4 %"
    stream = f"BT /F1 12 Tf 50 750 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
