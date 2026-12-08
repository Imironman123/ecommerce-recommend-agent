"""将 PostgreSQL 中的知识库文档写入 ChromaDB（需要可用的 embedding 接口）。

用法（在 backend/ 下）:
    python ../scripts/ingest_knowledge.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402
from database import async_session_factory, engine  # noqa: E402
from models import KnowledgeDocument  # noqa: E402
from config import settings  # noqa: E402
from rag.embeddings import embedding_service  # noqa: E402
from rag.vector_store import init_vector_store, VectorStoreManager  # noqa: E402


async def main():
    await init_vector_store()
    store = VectorStoreManager()
    col = store.get_or_create_collection()
    async with async_session_factory() as db:
        docs = (await db.execute(select(KnowledgeDocument))).scalars().all()
    if not docs:
        print("No knowledge documents found. Run seed.py first.")
        return
    print(f"Embedding {len(docs)} knowledge documents ...")
    vectors = await embedding_service.embed_documents([d.content for d in docs])
    col.add(
        ids=[str(d.id) for d in docs],
        documents=[d.content for d in docs],
        embeddings=vectors,
        metadatas=[{"title": d.title, "category": d.category} for d in docs],
    )
    print(f"Done. Collection '{settings.CHROMA_COLLECTION}' now has {col.count()} documents.")
    await engine.dispose()


asyncio.run(main())
