"""Ingest the RAG knowledge base: backend/knowledge/<specialty>/*.md|*.txt|*.pdf

    python ingest.py             # add files not yet ingested
    python ingest.py --reset     # delete all knowledge documents, then ingest everything again
    python ingest.py --reindex   # re-chunk / re-embed stored documents (e.g. after adding an embedding key)

Chunks are stored in MongoDB (knowledge_chunks), tagged by specialty. With OPENAI_API_KEY or VOYAGE_API_KEY
(or sentence-transformers installed) they also get embeddings; on Atlas, create a Vector Search index named
ATLAS_VECTOR_INDEX on knowledge_chunks.embedding with a `specialty` filter field (see README).
"""
import asyncio
import sys

from app.db import ensure_indexes, get_db
from app.services import rag


async def main() -> None:
    db = get_db()
    await ensure_indexes(db)
    if "--reset" in sys.argv:
        await db.knowledge_docs.delete_many({})
        await db.knowledge_chunks.delete_many({})
        print("Knowledge base cleared.")
    if "--reindex" in sys.argv:
        print(await rag.reindex())
        return
    added = await rag.ingest_folder()
    total = await db.knowledge_docs.count_documents({})
    chunks = await db.knowledge_chunks.count_documents({})
    print(f"Ingested {added} new document(s). Total: {total} documents, {chunks} chunks. "
          f"Embeddings: {rag.embedding_label() or 'none (keyword search)'}; search backend: {rag.search_backend()}.")


if __name__ == "__main__":
    asyncio.run(main())
