"""
Jarvis OS — Chat API Routes.

POST /api/chat          — Send a message, get a full response
WS   /api/chat/stream   — Streaming chat via WebSocket
"""

from __future__ import annotations

import asyncio

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from jarvis.providers.base import ContextWindowError
from jarvis.server.auth import (
    AuthPrincipal,
    authenticate_websocket,
    credential_active,
    get_current_principal,
)
from jarvis.server.dependencies import get_brain
from jarvis.server.routes.reminders import reminder_chat_reply

router = APIRouter()
logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(
        ..., min_length=1, max_length=12_000_000, description="User message to Jarvis"
    )
    stream: bool = Field(False, description="Whether to stream the response")
    channel: str = Field("web", pattern="^(web|voice|desktop|mobile|telegram|whatsapp)$")
    review_plan: bool = False
    provider: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, min_length=1, max_length=256)

    async def model_target(self) -> dict[str, str]:
        if self.provider is None and self.model is None:
            return {}
        if not self.provider or not self.model or self.review_plan:
            raise HTTPException(422, "Select a model and provider for a direct answer")
        discovered = await get_brain().router.discover_models()
        if self.model not in {item["id"] for item in discovered.get(self.provider, [])}:
            raise HTTPException(422, "Choose an available model on a configured provider")
        return {"provider": self.provider, "model": self.model}


class ChatResponse(BaseModel):
    content: str
    provider: str = ""
    model: str = ""
    latency_ms: float = 0.0
    plan: dict | None = None
    tool_results: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# REST endpoint
# ---------------------------------------------------------------------------
@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    connection: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Send a message to Jarvis and receive a response."""
    brain = get_brain()
    target = await request.model_target()
    try:
        if target:
            parts = []
            async for chunk in brain.process_stream(
                request.message, principal=principal, channel=request.channel, model_target=target
            ):
                parts.append(chunk.content)
                if chunk.done:
                    return ChatResponse(
                        content="".join(parts), model=chunk.model, provider=chunk.provider
                    )
            raise ConnectionError("Model stream did not complete")
        result = await brain.process(
            request.message,
            principal=principal,
            channel=request.channel,
            correlation_id=getattr(connection.state, "correlation_id", None),
            deterministic_reply=lambda: reminder_chat_reply(connection, request.message),
            review_plan=request.review_plan,
        )
        return ChatResponse(
            content=result.content,
            provider=result.provider,
            model=result.model,
            latency_ms=round(result.latency_ms, 1),
            plan=result.plan,
            tool_results=result.tool_results,
        )
    except ContextWindowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ConnectionError as e:
        # All AI providers failed (rate-limit, timeout, network)
        error_str = str(e).lower()
        if "rate" in error_str or "cooldown" in error_str or "429" in error_str:
            raise HTTPException(
                status_code=429,
                detail=(
                    "All AI providers are currently rate-limited. Please wait a moment and "
                    "try again."
                ),
            )
        elif "timeout" in error_str:
            raise HTTPException(
                status_code=504,
                detail=(
                    "AI provider request timed out. The service may be overloaded — please "
                    "try again."
                ),
            )
        else:
            raise HTTPException(
                status_code=502,
                detail="Could not reach an AI provider.",
            )
    except RuntimeError as e:
        error_str = str(e)
        if "not available" in error_str:
            raise HTTPException(
                status_code=503,
                detail="No configured AI provider is available.",
            )
        raise HTTPException(
            status_code=500,
            detail="JARVIS could not complete this request.",
        )
    except Exception as e:
        error_str = str(e).lower()
        if "api" in error_str and (
            "key" in error_str or "auth" in error_str or "401" in error_str or "403" in error_str
        ):
            raise HTTPException(
                status_code=401,
                detail=(
                    "AI provider authentication failed. Please check your API key in the .env file."
                ),
            )
        logger.error(
            "chat.failed",
            correlation_id=getattr(connection.state, "correlation_id", None),
            error_type=type(e).__name__,
        )
        raise HTTPException(
            status_code=500,
            detail="JARVIS could not complete this request.",
        )


# ---------------------------------------------------------------------------
# WebSocket streaming endpoint
# ---------------------------------------------------------------------------
@router.websocket("/chat/stream")
async def chat_stream(ws: WebSocket):
    """
    Accept a chat message and send the consolidated response with `done: true`.

    Live workflow progress is published separately through the authenticated HUD.
    """
    if not await authenticate_websocket(ws):
        return
    await ws.accept()

    try:
        while True:
            data = await ws.receive_text()
            if not await credential_active(ws.state.principal, ws.url.path):
                await ws.close(code=1008, reason="Session revoked")
                return
            try:
                request = ChatRequest.model_validate_json(data)
                target = await request.model_target()
            except (ValidationError, HTTPException):
                await ws.send_json({"error": "Check the message, provider and selected model"})
                continue
            message = request.message
            async for chunk in get_brain().process_stream(
                message,
                principal=ws.state.principal,
                **({"model_target": target} if target else {}),
                channel="web",
                deterministic_reply=lambda: reminder_chat_reply(ws, message),
            ):
                if not await credential_active(ws.state.principal, ws.url.path):
                    await ws.close(code=1008, reason="Session revoked")
                    return
                response = {
                    "chunk": chunk.content,
                    "done": chunk.done,
                    "provider": chunk.provider,
                }
                if chunk.model:
                    response["model"] = chunk.model
                if chunk.plan:
                    response["plan"] = chunk.plan
                await ws.send_json(response)

    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass
    except ContextWindowError as exc:
        await ws.send_json({"error": str(exc)})
    except Exception as exc:
        logger.error("chat.socket_failed", error_type=type(exc).__name__)
        try:
            await ws.send_json({"error": "JARVIS could not complete this request."})
        except Exception:
            pass
