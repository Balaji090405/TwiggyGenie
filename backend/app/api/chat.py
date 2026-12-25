"""Authenticated Genie AI chat API routes."""

import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from agent.genie_agent import handle_genie_message
from agent.llm_providers import detect_active_provider
from agent.session_store import SESSION_STORE
from app.database import get_db
from app.models import User
from app.security.dependencies import get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=128)


@router.get("/status", summary="Report active Genie AI execution mode (never leaks keys)")
def chat_status() -> dict:
    provider, model = detect_active_provider()
    return {
        "mode": "llm" if provider else "deterministic_demo",
        "provider": provider,
        "model": model,
        "description": (
            f"Live tool-calling LLM ({provider} / {model})"
            if provider
            else "Deterministic demo mode (no LLM API key configured)"
        ),
    }


@router.post("", summary="Send a message to Genie AI ordering assistant")
def send_chat_message(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = handle_genie_message(
            db,
            current_user,
            message=payload.message,
            session_id=payload.session_id,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return result.to_dict()


@router.post("/stream", summary="Stream Genie AI tool calls and response via SSE")
def stream_chat_message(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    def sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data)}\n\n"

    def event_generator():
        emitted: list[str] = []

        def _capture(ev: str, data: dict) -> None:
            emitted.append(sse(ev, data))

        yield sse("status", {"stage": "Genie is understanding your request…"})
        try:
            result = handle_genie_message(
                db,
                current_user,
                message=payload.message,
                session_id=payload.session_id,
                on_event=_capture,
            )
            for chunk in emitted:
                yield chunk
            # Stream reply text progressively in clean word chunks.
            words = result.reply.split(" ")
            step = 4
            for i in range(0, len(words), step):
                part = " ".join(words[i : i + step])
                suffix = " " if i + step < len(words) else ""
                yield sse("delta", {"text": part + suffix})
            yield sse("done", result.to_dict())
        except PermissionError as exc:
            yield sse("error", {"detail": str(exc)})
        except Exception as exc:
            yield sse("error", {"detail": f"Genie stream failed ({type(exc).__name__})."})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/sessions/{session_id}",
    summary="Retrieve a Genie conversation session owned by the authenticated user",
)
def get_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    session = SESSION_STORE.get(current_user.id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )
    return {
        "session_id": session.session_id,
        "messages": session.messages,
        "recommendations": session.last_recommendations,
        "pending_confirmation": session.pending_confirmation,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
    }


@router.delete(
    "/sessions/{session_id}",
    summary="Clear a Genie conversation session owned by the authenticated user",
)
def delete_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    deleted = SESSION_STORE.delete(current_user.id, session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )
    return {"deleted": True, "session_id": session_id}
