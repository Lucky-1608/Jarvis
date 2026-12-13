"""
Jarvis OS — Desktop Control Center & Live Screen Viewer API Routes.

All mutating desktop actions execute strictly through PolicyEngine / Executor
and wire directly into NativeDesktopEngine + TypingScheduler.
"""

from __future__ import annotations

import asyncio
import base64
import sys
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.typing_scheduler import (
    TYPING_PROFILES,
    TypingConfig,
    typing_scheduler,
)
from jarvis.security.policy import policy_engine
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain

router = APIRouter(prefix="/desktop", tags=["Desktop Control"])


class DesktopTypeRequest(BaseModel):
    text: str | None = Field(default=None, max_length=100_000)
    stream_prompt: str | None = Field(default=None, max_length=10_000)
    profile: str = Field(default="natural")
    wpm: float | None = Field(default=None, ge=10.0, le=600.0)
    sentence_pause_ms: float | None = Field(default=None, ge=0.0, le=3000.0)
    paragraph_pause_ms: float | None = Field(default=None, ge=0.0, le=5000.0)
    expected_hwnd: int | None = None
    expected_process: str | None = None
    expected_title: str | None = None
    approval_id: str | None = None
    allow_password_field: bool = False


class ActivateWindowRequest(BaseModel):
    hwnd: int | None = None
    title: str | None = None
    approval_id: str | None = None


class ScreenCaptureRequest(BaseModel):
    monitor_index: int = Field(default=0, ge=0, le=16)
    region: list[int] | None = None
    approval_id: str | None = None


class DesktopMouseRequest(BaseModel):
    action: str = Field(
        description="move | smooth_move | click | drag_select | scroll | uia_click"
    )
    x: int | None = None
    y: int | None = None
    start_x: int | None = None
    start_y: int | None = None
    end_x: int | None = None
    end_y: int | None = None
    button: str = Field(default="left")
    clicks: int = Field(default=1, ge=-50, le=50)
    duration: float = Field(default=0.25, ge=0.0, le=5.0)
    element_name: str | None = Field(default=None, max_length=256)
    hwnd: int = Field(default=0)
    approval_id: str | None = None


class DesktopHotkeyRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=6)
    approval_id: str | None = None


@router.get("/status")
async def desktop_status(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return real target window, UIA focus, cursor, typing, monitors, and emergency state."""
    available = native_desktop_engine.is_available
    foreground: dict[str, Any] = {}
    focused: dict[str, Any] = {}
    monitors: list[dict[str, Any]] = []
    cursor: dict[str, int] = {"x": 0, "y": 0}
    if available:
        try:
            foreground = await asyncio.to_thread(native_desktop_engine.get_foreground_info)
            focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
            monitors = await asyncio.to_thread(native_desktop_engine.get_monitors)
            cursor = await asyncio.to_thread(native_desktop_engine.get_cursor_pos)
        except Exception as exc:
            foreground = {"error": str(exc)}

    return {
        "native_engine_available": available,
        "platform": sys.platform,
        "emergency_stopped": native_desktop_engine.is_emergency_stopped,
        "global_paused": policy_engine.is_paused,
        "foreground_window": foreground,
        "focused_element": focused,
        "cursor": cursor,
        "mouse_status": native_desktop_engine.last_mouse_status,
        "monitors": monitors,
        "typing": typing_scheduler.status,
        "profiles": TYPING_PROFILES,
    }


@router.get("/windows")
async def list_desktop_windows(principal: AuthPrincipal = Depends(get_current_principal)):
    if not native_desktop_engine.is_available:
        return {"available": False, "windows": []}
    windows = await asyncio.to_thread(native_desktop_engine.enumerate_windows)
    return {"available": True, "count": len(windows), "windows": windows}


@router.get("/uia")
async def inspect_uia(
    hwnd: int = 0,
    max_depth: int = 3,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not native_desktop_engine.is_available:
        return {"available": False, "focused": {}, "elements": []}
    focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
    elements = await asyncio.to_thread(
        native_desktop_engine.inspect_uia_tree, hwnd, max(1, min(6, max_depth))
    )
    return {"available": True, "focused": focused, "elements": elements}


@router.post("/type")
async def desktop_type(
    body: DesktopTypeRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Policy-gated character-by-character typing (literal text or real-time LLM stream)."""
    if not body.text and not body.stream_prompt:
        raise HTTPException(status_code=422, detail="Provide either text or stream_prompt")

    brain = get_brain()
    tool = brain.tools.get("desktop_keyboard_type")
    if tool is None:
        raise HTTPException(status_code=503, detail="desktop_keyboard_type tool unavailable")

    decision = await policy_engine.evaluate_tool_call(
        principal=principal,
        tool=tool,
        validated_args={
            "text": body.text or body.stream_prompt or "",
            "profile": body.profile,
            "target_title": body.expected_title or "",
            "target_process": body.expected_process or "",
        },
        approval_id=body.approval_id,
        target_resource=body.expected_title or body.expected_process or "foreground_window",
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    if decision.decision == "deny":
        raise HTTPException(status_code=403, detail=decision.reason)
    if decision.decision == "require_approval":
        return {
            "status": "awaiting_approval",
            "approval_id": decision.approval_id,
            "risk_level": decision.risk_level.value,
            "reason": decision.reason,
        }

    cfg = TypingConfig(
        profile=body.profile,
        wpm=body.wpm,
        sentence_pause_ms=body.sentence_pause_ms,
        paragraph_pause_ms=body.paragraph_pause_ms,
        allow_password_field=body.allow_password_field,
    )

    if body.stream_prompt:
        from jarvis.providers.base import Message

        async def _llm_stream() -> AsyncIterator[str]:
            async for chunk in brain.router.chat_stream(
                [
                    Message(
                        role="system",
                        content=(
                            "Generate clean plain text to type directly into the user's "
                            "document. No markdown code fences unless requested."
                        ),
                    ),
                    Message(role="user", content=body.stream_prompt),
                ],
                max_tokens=1500,
            ):
                if chunk.content:
                    yield chunk.content

        result = await typing_scheduler.type_stream(
            _llm_stream(),
            config=cfg,
            expected_hwnd=body.expected_hwnd,
            expected_process=body.expected_process,
            expected_title_substr=body.expected_title,
            user_id=principal.user_id,
        )
        return result

    return await typing_scheduler.type_text(
        body.text or "",
        config=cfg,
        expected_hwnd=body.expected_hwnd,
        expected_process=body.expected_process,
        expected_title_substr=body.expected_title,
        user_id=principal.user_id,
    )


@router.post("/pause")
async def pause_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    return typing_scheduler.pause()


@router.post("/resume")
async def resume_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    return typing_scheduler.resume()


@router.post("/cancel")
async def cancel_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    return typing_scheduler.cancel()


@router.post("/emergency-stop")
async def desktop_emergency_stop(principal: AuthPrincipal = Depends(get_current_principal)):
    policy_engine.pause_autonomous_execution()
    native_desktop_engine.emergency_stop()
    typing_scheduler.emergency_stop()
    return {
        "emergency_stopped": True,
        "global_paused": policy_engine.is_paused,
        "typing": typing_scheduler.status,
    }


@router.post("/emergency-reset")
async def desktop_emergency_reset(principal: AuthPrincipal = Depends(get_current_principal)):
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to reset emergency stop")
    policy_engine.resume_autonomous_execution()
    native_desktop_engine.reset_emergency_stop()
    return {"emergency_stopped": False, "global_paused": policy_engine.is_paused}


@router.post("/window/activate")
async def activate_window_route(
    body: ActivateWindowRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    from jarvis.automation.desktop.window import WindowManager

    brain = get_brain()
    tool = brain.tools.get("desktop_window_manager")
    if tool is not None:
        decision = await policy_engine.evaluate_tool_call(
            principal=principal,
            tool=tool,
            validated_args={
                "action": "activate",
                "title": body.title or "",
                "hwnd": body.hwnd or 0,
            },
            approval_id=body.approval_id,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        if decision.decision == "deny":
            raise HTTPException(status_code=403, detail=decision.reason)
        if decision.decision == "require_approval":
            return {"status": "awaiting_approval", "approval_id": decision.approval_id}

    return WindowManager.activate_window(body.title, hwnd=body.hwnd)


@router.post("/screenshot")
async def desktop_screenshot(
    body: ScreenCaptureRequest | None = None,
    request: Request = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    if not native_desktop_engine.is_available:
        raise HTTPException(
            status_code=503, detail="Native desktop capture unavailable on this host"
        )
    req = body or ScreenCaptureRequest()
    region = tuple(req.region) if req.region and len(req.region) == 4 else None
    png_bytes, bounds = await asyncio.to_thread(
        native_desktop_engine.capture_screen_png,
        region=region,
        monitor_index=req.monitor_index,
    )
    return {
        "bounds": bounds,
        "size_bytes": len(png_bytes),
        "image_b64": base64.b64encode(png_bytes).decode("ascii"),
    }


@router.post("/mouse")
async def desktop_mouse_action(
    body: DesktopMouseRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Policy-gated native Win32 mouse move, click, drag-select, scroll, or UIA click."""
    if not native_desktop_engine.is_available:
        raise HTTPException(
            status_code=503, detail="Native Win32 desktop engine unavailable on this host"
        )

    from jarvis.automation.desktop.mouse import MouseController

    tool_name_map = {
        "move": "desktop_mouse_move",
        "smooth_move": "desktop_mouse_move",
        "click": "desktop_mouse_click",
        "drag_select": "desktop_mouse_drag",
        "scroll": "desktop_scroll",
        "uia_click": "desktop_uia_click",
    }
    tool_name = tool_name_map.get(body.action)
    if not tool_name:
        raise HTTPException(status_code=422, detail=f"Unsupported mouse action: {body.action}")

    brain = get_brain()
    tool = brain.tools.get(tool_name)
    if tool is not None:
        decision = await policy_engine.evaluate_tool_call(
            principal=principal,
            tool=tool,
            validated_args=body.model_dump(exclude_none=True),
            approval_id=body.approval_id,
            target_resource=body.element_name or f"cursor({body.x},{body.y})",
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        if decision.decision == "deny":
            raise HTTPException(status_code=403, detail=decision.reason)
        if decision.decision == "require_approval":
            return {
                "status": "awaiting_approval",
                "approval_id": decision.approval_id,
                "risk_level": decision.risk_level.value,
                "reason": decision.reason,
            }

    if body.action in ("move", "smooth_move"):
        if body.x is None or body.y is None:
            raise HTTPException(status_code=422, detail="x and y are required for move")
        return await MouseController.move_to(
            body.x, body.y, duration=body.duration if body.action == "smooth_move" else 0.0,
            smooth=(body.action == "smooth_move"),
        )
    if body.action == "click":
        return await MouseController.click(
            x=body.x, y=body.y, button=body.button, clicks=max(1, min(3, body.clicks))
        )
    if body.action == "scroll":
        return await MouseController.scroll(body.clicks)
    if body.action == "drag_select":
        if body.end_x is None or body.end_y is None:
            raise HTTPException(
                status_code=422, detail="end_x and end_y are required for drag_select"
            )
        return await MouseController.drag_to(
            x=body.end_x,
            y=body.end_y,
            start_x=body.start_x,
            start_y=body.start_y,
            button=body.button,
            duration=body.duration,
        )
    if body.action == "uia_click":
        if not body.element_name:
            raise HTTPException(status_code=422, detail="element_name is required for uia_click")
        return await MouseController.click_element(
            name=body.element_name,
            hwnd=body.hwnd,
            button=body.button,
            clicks=max(1, min(3, body.clicks)),
        )
    raise HTTPException(status_code=422, detail="Invalid mouse action")


@router.post("/hotkey")
async def desktop_hotkey_action(
    body: DesktopHotkeyRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Policy-gated native C++ Win32 hotkey chord (e.g. ['ctrl', 'a'], ['ctrl', 'c'])."""
    if not native_desktop_engine.is_available:
        raise HTTPException(
            status_code=503, detail="Native Win32 desktop engine unavailable on this host"
        )
    from jarvis.automation.desktop.keyboard import KeyboardController

    brain = get_brain()
    tool = brain.tools.get("desktop_keyboard_hotkey")
    if tool is not None:
        decision = await policy_engine.evaluate_tool_call(
            principal=principal,
            tool=tool,
            validated_args={"keys": ",".join(body.keys)},
            approval_id=body.approval_id,
            target_resource="foreground_window",
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        if decision.decision == "deny":
            raise HTTPException(status_code=403, detail=decision.reason)
        if decision.decision == "require_approval":
            return {
                "status": "awaiting_approval",
                "approval_id": decision.approval_id,
                "risk_level": decision.risk_level.value,
                "reason": decision.reason,
            }

    return await KeyboardController.hotkey(*body.keys)
