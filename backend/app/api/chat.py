import asyncio
import json
import uuid
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import run_genie_turn
from app.api.deps import get_current_user
from app.db.models import ChatMessage, User
from app.db.session import AsyncSessionLocal, get_db

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None


async def _load_history(db: AsyncSession, user_id: str, session_id: str) -> list[dict[str, str]]:
    res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    rows = res.scalars().all()
    return [{"role": r.role, "content": r.content} for r in rows]


async def _persist_turn(
    db: AsyncSession,
    user_id: str,
    session_id: str,
    user_msg: str,
    assistant_msg: str,
    tool_trace: list,
) -> None:
    db.add(ChatMessage(session_id=session_id, user_id=user_id, role="user", content=user_msg, tool_trace=[]))
    db.add(
        ChatMessage(
            session_id=session_id,
            user_id=user_id,
            role="assistant",
            content=assistant_msg,
            tool_trace=tool_trace,
        )
    )
    await db.commit()


@router.get("/history")
async def get_chat_history(
    session_id: str = Query(..., min_length=1),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.user_id == user.id, ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    rows = res.scalars().all()
    return {
        "session_id": session_id,
        "messages": [
            {
                "id": r.id,
                "role": r.role,
                "content": r.content,
                "tool_trace": r.tool_trace or [],
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.delete("/history")
async def clear_chat_history(
    session_id: str = Query(..., min_length=1),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.session_id == session_id)
    )
    await db.commit()
    return {"cleared": True, "session_id": session_id}


@router.post("")
async def chat_sync(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Synchronous Genie chat endpoint (ideal for eval scripts and automated tests)."""
    session_id = payload.session_id or str(uuid.uuid4())
    history = await _load_history(db, user.id, session_id)
    result = await run_genie_turn(db=db, user=user, user_message=payload.message, history=history)
    await _persist_turn(db, user.id, session_id, payload.message, result["reply"], result["tool_trace"])
    return {"session_id": session_id, **result}


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
):
    """SSE streaming endpoint emitting live tool traces, reply tokens, cart updates, and order updates."""
    session_id = payload.session_id or str(uuid.uuid4())

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()
        result_holder: dict = {}

        async def worker():
            try:
                async with AsyncSessionLocal() as db:
                    fresh_user = await db.get(User, user.id)
                    history = await _load_history(db, fresh_user.id, session_id)
                    res = await run_genie_turn(
                        db=db,
                        user=fresh_user,
                        user_message=payload.message,
                        history=history,
                        event_queue=queue,
                    )
                    await _persist_turn(
                        db, fresh_user.id, session_id, payload.message, res["reply"], res["tool_trace"]
                    )
                    result_holder["res"] = res
            except Exception as err:
                await queue.put({"event": "error", "data": {"message": str(err)}})
            finally:
                await queue.put({"event": "__END__", "data": {}})

        task = asyncio.create_task(worker())
        yield f"event: session\ndata: {json.dumps({'session_id': session_id})}\n\n"

        while True:
            item = await queue.get()
            if item["event"] == "__END__":
                break
            yield f"event: {item['event']}\ndata: {json.dumps(item['data'])}\n\n"

        await task
        if "res" in result_holder:
            res = result_holder["res"]
            # Stream reply smoothly in small word chunks for responsive UI UX
            words = res["reply"].split(" ")
            for idx in range(0, len(words), 4):
                chunk = " ".join(words[idx : idx + 4]) + (" " if idx + 4 < len(words) else "")
                yield f"event: token\ndata: {json.dumps({'chunk': chunk})}\n\n"
                await asyncio.sleep(0.015)

            yield f"event: done\ndata: {json.dumps({'session_id': session_id, **res})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")