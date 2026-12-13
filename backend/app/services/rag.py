"""RAG knowledge base ("training" without fine-tuning).

Documents are chunked and stored in MongoDB (`knowledge_docs` + `knowledge_chunks`), tagged by
specialty. Retrieval ALWAYS filters by the specialist's own specialty.

Search backends, tried in order (VECTOR_BACKEND=auto):
  1. MongoDB Atlas Vector Search ($vectorSearch) - when on Atlas, chunks have embeddings and the
     index named ATLAS_VECTOR_INDEX exists.
  2. In-app cosine similarity over stored embeddings (local MongoDB or Atlas without the index).
  3. Keyword (BM25-style) search - always available, needs no keys.

Embeddings: OpenAI (OPENAI_API_KEY) or Voyage (VOYAGE_API_KEY), else local sentence-transformers if
installed, else none (keyword search). Missing keys never crash the app.
"""
from __future__ import annotations

import logging
import math
import re
import tempfile
from collections import Counter
from pathlib import Path

from bson import ObjectId

from ..config import get_settings
from ..db import get_db
from ..utils import now

log = logging.getLogger("hst.rag")

CHUNK_CHARS = 700
STOP = set("""a an the and or of to in on for with without is are was were be been it its this that these those at by from as
if then than not no do does did can could should would may might will your you i me my we our they their he she his her
what when where which who how why all any each per more most less over under up down out into about after before""".split())


# ---------------------------------------------------------------- chunking
def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    blocks: list[str] = []
    heading = ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            first, _, rest = para.partition("\n")
            heading = first.lstrip("# ").strip()
            para = rest.strip()
            if not para:
                continue
        blocks.append(f"{heading}: {para}" if heading else para)
    chunks: list[str] = []
    cur = ""
    for b in blocks:
        if len(cur) + len(b) + 2 <= size:
            cur = f"{cur}\n\n{b}" if cur else b
            continue
        if cur:
            chunks.append(cur)
        while len(b) > size:  # very long paragraph: hard split on sentence-ish boundaries
            cut = b.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 2 else size
            chunks.append(b[:cut].strip())
            b = b[cut:].strip()
        cur = b
    if cur:
        chunks.append(cur)
    return chunks


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]


# ---------------------------------------------------------------- embeddings
def embedding_label() -> str | None:
    s = get_settings()
    if s.openai_api_key:
        return f"openai:{s.embedding_model or 'text-embedding-3-small'}"
    if s.voyage_api_key:
        return f"voyage:{s.embedding_model or 'voyage-3.5-lite'}"
    try:
        import sentence_transformers  # noqa: F401
        return f"local:{s.embedding_model or 'all-MiniLM-L6-v2'}"
    except Exception:
        return None


_local_model = None


async def embed(texts: list[str]) -> list[list[float]] | None:
    """Embed texts, or None when no embedding engine is available / the call fails."""
    label = embedding_label()
    if not label or not texts:
        return None
    kind, model = label.split(":", 1)
    s = get_settings()
    try:
        if kind in ("openai", "voyage"):
            import httpx

            url = "https://api.openai.com/v1/embeddings" if kind == "openai" else "https://api.voyageai.com/v1/embeddings"
            key = s.openai_api_key if kind == "openai" else s.voyage_api_key
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(url, headers={"Authorization": f"Bearer {key}"}, json={"model": model, "input": texts})
                r.raise_for_status()
                return [d["embedding"] for d in r.json()["data"]]
        global _local_model
        import asyncio

        from sentence_transformers import SentenceTransformer

        if _local_model is None:
            _local_model = SentenceTransformer(model)
        vecs = await asyncio.to_thread(_local_model.encode, texts, normalize_embeddings=True)
        return [list(map(float, v)) for v in vecs]
    except Exception as e:
        log.warning("Embedding failed (%s); using keyword search", type(e).__name__)
        return None


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- ingest
async def ingest_document(specialty: str, title: str, text: str, *, filename: str = "", source: str = "upload",
                          uploaded_by=None) -> dict:
    db = get_db()
    chunks = chunk_text(text)
    vectors = await embed(chunks) if chunks else None
    label = embedding_label() if vectors else None
    doc = {
        "specialty": specialty, "title": title[:200], "filename": filename[:200], "source": source,
        "chars": len(text), "chunk_count": len(chunks), "embedding_model": label,
        "uploaded_by": uploaded_by, "created_at": now(), "indexed_at": now(), "text": text[:200_000],
    }
    res = await db.knowledge_docs.insert_one(doc)
    doc["_id"] = res.inserted_id
    await _store_chunks(res.inserted_id, specialty, title, chunks, vectors, label)
    return doc


async def _store_chunks(doc_id: ObjectId, specialty: str, title: str, chunks: list[str], vectors, label) -> None:
    db = get_db()
    await db.knowledge_chunks.delete_many({"doc_id": doc_id})
    if not chunks:
        return
    rows = []
    for i, c in enumerate(chunks):
        row = {"doc_id": doc_id, "specialty": specialty, "title": title, "idx": i, "text": c, "tokens": tokens(c)}
        if vectors:
            row["embedding"] = vectors[i]
            row["embedding_model"] = label
        rows.append(row)
    await db.knowledge_chunks.insert_many(rows)


async def reindex(specialty: str | None = None) -> dict:
    """Re-chunk and re-embed stored documents (e.g. after adding an embedding key)."""
    db = get_db()
    filt = {"specialty": specialty} if specialty else {}
    n_docs = n_chunks = 0
    async for d in db.knowledge_docs.find(filt):
        chunks = chunk_text(d.get("text", ""))
        vectors = await embed(chunks) if chunks else None
        label = embedding_label() if vectors else None
        await _store_chunks(d["_id"], d["specialty"], d["title"], chunks, vectors, label)
        await db.knowledge_docs.update_one({"_id": d["_id"]}, {"$set": {
            "chunk_count": len(chunks), "embedding_model": label, "indexed_at": now()}})
        n_docs += 1
        n_chunks += len(chunks)
    return {"documents": n_docs, "chunks": n_chunks, "embedding_model": embedding_label(), "backend": search_backend()}


async def delete_document(doc_id: ObjectId) -> bool:
    db = get_db()
    res = await db.knowledge_docs.delete_one({"_id": doc_id})
    await db.knowledge_chunks.delete_many({"doc_id": doc_id})
    return res.deleted_count == 1


async def ingest_folder(folder: Path | None = None, *, skip_existing: bool = True) -> int:
    """Ingest backend/knowledge/<specialty>/*.md|*.txt|*.pdf. Returns number of new documents."""
    db = get_db()
    root = folder or get_settings().knowledge_dir
    if not root.exists():
        return 0
    added = 0
    for spec_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for f in sorted(spec_dir.iterdir()):
            if f.suffix.lower() not in (".md", ".txt", ".pdf"):
                continue
            if skip_existing and await db.knowledge_docs.find_one({"specialty": spec_dir.name, "filename": f.name}):
                continue
            text = read_file_text(f.read_bytes(), f.suffix.lower())
            title = _title_from(text, f.stem)
            await ingest_document(spec_dir.name, title, text, filename=f.name, source="seed")
            added += 1
    return added


def _title_from(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()[:200]
    return fallback.replace("-", " ").replace("_", " ").title()


def read_file_text(data: bytes, ext: str) -> str:
    if ext == ".pdf":
        from .report_extract import extract_pdf_text

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(data)
            path = Path(tmp.name)
        try:
            return extract_pdf_text(path)
        finally:
            path.unlink(missing_ok=True)
    return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- search
def search_backend() -> str:
    s = get_settings()
    if s.vector_backend == "keyword" or not embedding_label():
        return "keyword"
    if s.vector_backend in ("auto", "atlas") and s.mongodb_uri.startswith("mongodb+srv"):
        return "atlas"
    return "cosine"


async def retrieve(specialty: str, query: str, k: int | None = None) -> list[dict]:
    """Top-k chunks for `query`, restricted to `specialty`."""
    k = k or get_settings().rag_top_k
    db = get_db()
    if not query.strip():
        return []
    backend = search_backend()
    if backend in ("atlas", "cosine"):
        qv = await embed([query])
        label = embedding_label()
        if qv:
            if backend == "atlas":
                try:
                    pipeline = [
                        {"$vectorSearch": {"index": get_settings().atlas_vector_index, "path": "embedding",
                                           "queryVector": qv[0], "numCandidates": 100, "limit": k,
                                           "filter": {"specialty": specialty}}},
                        {"$project": {"embedding": 0, "tokens": 0, "score": {"$meta": "vectorSearchScore"}}},
                    ]
                    hits = await db.knowledge_chunks.aggregate(pipeline).to_list(k)
                    hits = [h for h in hits if h.get("specialty") == specialty]  # belt and braces
                    if hits:
                        return [_hit(h, h.get("score", 0), "atlas-vector") for h in hits]
                except Exception as e:
                    log.info("Atlas vector search unavailable (%s); using in-app cosine", type(e).__name__)
            rows = await db.knowledge_chunks.find({"specialty": specialty, "embedding_model": label}).to_list(3000)
            if rows:
                scored = sorted(((_cosine(qv[0], r["embedding"]), r) for r in rows), key=lambda x: x[0], reverse=True)
                return [_hit(r, sc, "cosine") for sc, r in scored[:k]]
    return await _keyword(specialty, query, k)


async def _keyword(specialty: str, query: str, k: int) -> list[dict]:
    rows = await get_db().knowledge_chunks.find({"specialty": specialty}, {"embedding": 0}).to_list(3000)
    if not rows:
        return []
    q = set(tokens(query))
    n = len(rows)
    df = Counter(t for r in rows for t in set(r.get("tokens") or tokens(r["text"])))
    scored = []
    for r in rows:
        toks = r.get("tokens") or tokens(r["text"])
        tf = Counter(toks)
        length = len(toks) or 1
        score = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * (tf[t] * 2.2) / (tf[t] + 1.2 * (0.25 + 0.75 * length / 80))
        if score > 0:
            scored.append((score, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [_hit(r, sc, "keyword") for sc, r in scored[:k]]


def _hit(r: dict, score: float, method: str) -> dict:
    return {
        "doc_id": str(r.get("doc_id")), "specialty": r.get("specialty"), "title": r.get("title"),
        "chunk": r.get("idx"), "text": r.get("text", ""), "score": round(float(score), 4), "method": method,
    }


def source_label(hit: dict) -> str:
    return f"{hit['title']} (#{hit['chunk'] + 1}, {hit['specialty']})"
