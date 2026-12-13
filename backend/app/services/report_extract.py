"""Extract text from uploaded lab reports.

PDF  -> pdfplumber
Image -> Claude vision (if ANTHROPIC_API_KEY is set), else empty text (mock analysis handles it).
"""
from __future__ import annotations

import base64
import logging
from pathlib import Path

from ..config import get_settings

log = logging.getLogger("hst.extract")

ALLOWED = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


def sniff_type(head: bytes) -> str | None:
    """Detect file type from magic bytes (never trust the client's content-type)."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def extract_pdf_text(path: Path) -> str:
    import pdfplumber

    chunks: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages[:20]:
            chunks.append(page.extract_text() or "")
    return "\n".join(chunks).strip()


async def extract_image_text(path: Path, mime: str) -> str:
    s = get_settings()
    if s.ai_provider != "anthropic":
        return ""
    try:
        from anthropic import AsyncAnthropic

        client = AsyncAnthropic(api_key=s.anthropic_api_key)
        data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
        resp = await client.messages.create(
            model="claude-opus-5-5",
            max_tokens=4000,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}},
                    {"type": "text", "text": (
                        "This is a medical lab report. Transcribe every test name, result value, unit and "
                        "reference range as plain text lines, e.g. 'Fasting Glucose: 142 mg/dL (70-99)'. "
                        "Output only the transcription."
                    )},
                ],
            }],
        )
        if resp.stop_reason == "refusal":
            return ""
        return "".join(b.text for b in resp.content if b.type == "text").strip()
    except Exception as e:  # fall back to mock analysis
        log.error("Vision extraction failed: %s", type(e).__name__)
        return ""


async def extract_text(path: Path, mime: str) -> str:
    if mime == "application/pdf":
        try:
            return extract_pdf_text(path)
        except Exception as e:
            log.error("PDF extraction failed: %s", type(e).__name__)
            return ""
    return await extract_image_text(path, mime)
