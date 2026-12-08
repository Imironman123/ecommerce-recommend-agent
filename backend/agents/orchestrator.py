"""Agent编排器 - 意图识别 + 任务分发"""
import logging
from typing import AsyncGenerator, Dict, List
from enum import Enum
from sqlalchemy import select
from config import settings
from database import async_session_factory
from models import Product
from agents.search_agent import SearchAgent
from agents.recommend_agent import RecommendAgent
from agents.critic_agent import CriticAgent
from agents.qa_agent import QAAgent
from rag.retriever import ProductRetriever

logger = logging.getLogger("ecom_agent.orchestrator")


class IntentType(str, Enum):
    SEARCH = "search"
    RECOMMEND = "recommend"
    QA = "qa"
    COMPARE = "compare"
    CHAT = "chat"


class RecommendationOrchestrator:
    def __init__(self):
        self.search_agent = SearchAgent()
        self.recommend_agent = RecommendAgent()
        self.critic_agent = CriticAgent()
        self.qa_agent = QAAgent()
        self.retriever = ProductRetriever()

    async def process_message(self, message: str, user_id: str,
                              history: List[Dict[str, str]],
                              use_catalog: bool = True) -> AsyncGenerator[str, None]:
        intent = self._parse_intent(message)
        knowledge = await self._retrieve_knowledge(message)
        if use_catalog and intent in (IntentType.SEARCH, IntentType.RECOMMEND,
                                      IntentType.QA, IntentType.COMPARE):
            catalog = await self._load_catalog()
            if catalog:
                knowledge = (knowledge + "\n\n" + catalog).strip()
        if intent == IntentType.SEARCH:
            async for c in self._handle_search(message, knowledge): yield c
        elif intent == IntentType.RECOMMEND:
            async for c in self._handle_recommend(message, user_id, knowledge): yield c
        elif intent == IntentType.QA:
            async for c in self._handle_qa(message, knowledge): yield c
        elif intent == IntentType.COMPARE:
            async for c in self._handle_compare(message, knowledge): yield c
        else:
            async for c in self._handle_chat(message, history): yield c

    async def _load_catalog(self, limit: int = 50) -> str:
        """把商品库真实数据作为候选集，避免模型凭空推荐。"""
        try:
            async with async_session_factory() as db:
                rows = (await db.execute(
                    select(Product).where(Product.status == "active")
                    .order_by(Product.sales_count.desc()).limit(limit)
                )).scalars().all()
            if not rows: return ""
            lines = [f"- {p.name} | brand: {p.brand} | price: ¥{p.price} | "
                     f"rating: {p.rating} | {p.description or ''}" for p in rows]
            return "Available products in our catalog:\n" + "\n".join(lines)
        except Exception as e:
            logger.warning(f"Catalog load failed: {e}")
            return ""

    def _parse_intent(self, message: str) -> IntentType:
        m = message.lower()
        if any(k in m for k in ["compare", "difference", "vs", "对比", "区别", "哪个好"]):
            return IntentType.COMPARE
        if any(k in m for k in ["recommend", "suggest", "best", "good", "推荐", "值得买", "选哪"]):
            return IntentType.RECOMMEND
        if any(k in m for k in ["what is", "how to", "review", "quality", "怎么样", "是什么", "怎么", "评价"]):
            return IntentType.QA
        if any(k in m for k in ["search", "find", "looking for", "want", "搜索", "找", "想要"]):
            return IntentType.SEARCH
        return IntentType.CHAT

    async def _retrieve_knowledge(self, message: str) -> str:
        try:
            results = await self.retriever.search(query=message, top_k=settings.RAG_TOP_K)
            if not results: return ""
            return "\n".join(["[Product Knowledge] "] +
                             [f"{i}. {r['title']}: {r['content'][:200]}" for i, r in enumerate(results, 1)])
        except Exception:
            return ""

    async def _handle_search(self, msg, knowledge):
        yield "Searching products...\n\n"
        results = ""
        async for c in self.search_agent.search(msg, knowledge): results += c; yield c
        review = await self.critic_agent.review(results, msg)
        if review["score"] >= 6:
            yield f"\nFound {review['score']}/10 relevance"
        else:
            yield f"\nRefining search ({review['score']}/10)..."

    async def _handle_recommend(self, msg, user_id, knowledge):
        yield "Analyzing your preferences...\n\n"
        result = ""
        async for c in self.recommend_agent.recommend(msg, user_id, knowledge): result += c; yield c
        yield "\n\nThese are personalized recommendations for you!"

    async def _handle_qa(self, msg, knowledge):
        yield "Looking up information...\n\n"
        async for c in self.qa_agent.answer(msg, knowledge): yield c

    async def _handle_compare(self, msg, knowledge):
        yield "Comparing products...\n\n"
        async for c in self.qa_agent.compare(msg, knowledge): yield c

    async def _handle_chat(self, msg, hist):
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(model=settings.OPENAI_MODEL_FAST, api_key=settings.OPENAI_API_KEY,
                         base_url=settings.OPENAI_BASE_URL or None, temperature=0.7, streaming=True)
        messages = [{"role": "system", "content": "You are a helpful e-commerce shopping assistant. Help users find products and answer questions."}]
        messages.extend(hist[-10:])
        messages.append({"role": "user", "content": msg})
        async for chunk in llm.astream(messages):
            if chunk.content: yield chunk.content
