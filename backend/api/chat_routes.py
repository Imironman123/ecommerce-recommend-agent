"""对话路由 - SSE流式"""
import json, asyncio
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database import get_db, async_session_factory
from models import User, ChatMessage
from schemas import ChatRequest, SuccessResponse
from auth import get_current_user
from agents.orchestrator import RecommendationOrchestrator

router = APIRouter()


async def _save_assistant_message(user_id, content: str):
    """流式响应期间请求级 Session 已结束，单独开会话落库。"""
    async with async_session_factory() as session:
        session.add(ChatMessage(user_id=user_id, role="assistant", content=content))
        await session.commit()


@router.post("/")
async def chat(req: ChatRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # 先取历史（不含本轮消息），避免把自己重复传给 LLM
    recent = (await db.execute(select(ChatMessage).where(ChatMessage.user_id == user.id)
                               .order_by(ChatMessage.created_at.desc()).limit(20))).scalars().all()
    history = [{"role": m.role, "content": m.content} for m in reversed(recent)]
    db.add(ChatMessage(user_id=user.id, role="user", content=req.message))
    await db.flush()

    try:
        orchestrator = RecommendationOrchestrator()
    except Exception as e:
        # 未配置 LLM key 时给出明确提示，而不是 500
        msg = f"LLM not configured: {e}"
        if req.stream:
            async def err_stream():
                yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"
            return StreamingResponse(err_stream(), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        return SuccessResponse(success=False, message=msg)

    if req.stream:
        async def event_stream():
            full = ""
            try:
                async for chunk in orchestrator.process_message(req.message, str(user.id), history):
                    full += chunk
                    yield f"data: {json.dumps({'type': 'chunk', 'content': chunk})}\n\n"
                    await asyncio.sleep(0.01)
                await _save_assistant_message(user.id, full)
                yield f"data: {json.dumps({'type': 'done', 'action': 'completed'})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        return StreamingResponse(event_stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    else:
        full = ""
        async for chunk in orchestrator.process_message(req.message, str(user.id), history): full += chunk
        await _save_assistant_message(user.id, full)
        return SuccessResponse(data={"content": full})


@router.get("/history")
async def get_history(limit: int = 50, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ChatMessage).where(ChatMessage.user_id == user.id)
                             .order_by(ChatMessage.created_at.desc()).limit(limit))).scalars().all()
    msgs = list(reversed(rows))
    return SuccessResponse(data=[{"id": str(m.id), "role": m.role, "content": m.content,
                                  "created_at": m.created_at.isoformat()} for m in msgs])
