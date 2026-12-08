"""嵌入服务 - text-embedding-3-small 1536维"""
from typing import List
from langchain_openai import OpenAIEmbeddings
from config import settings


class EmbeddingService:
    """懒加载：没有配置 embedding key 时不影响应用启动，RAG 调用会抛错并被检索器忽略。"""

    def __init__(self):
        self._embeddings = None

    def _get(self) -> OpenAIEmbeddings:
        if self._embeddings is None:
            api_key = settings.EMBEDDING_API_KEY or settings.OPENAI_API_KEY
            if not api_key:
                raise RuntimeError("EMBEDDING_API_KEY / OPENAI_API_KEY not configured")
            self._embeddings = OpenAIEmbeddings(
                model=settings.EMBEDDING_MODEL,
                api_key=api_key,
                base_url=settings.EMBEDDING_BASE_URL or settings.OPENAI_BASE_URL or None,
                # 避免 tiktoken 在首次调用时从被墙的 Azure CDN 下载词表
                check_embedding_ctx_length=False,
            )
        return self._embeddings

    async def embed_text(self, text: str) -> List[float]:
        return await self._get().aembed_query(text)

    async def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return await self._get().aembed_documents(texts)


embedding_service = EmbeddingService()
