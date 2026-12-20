"""
Jarvis OS — Desktop Control Center & Live Screen Viewer API Routes.

All mutating desktop actions execute strictly through PolicyEngine / Executor
and wire directly into NativeDesktopEngine + TypingScheduler (or relay over
the authenticated `/api/ws/companion` WebSocket to a connected Windows PC
companion when the server runs on Linux/cloud).
"""

from __future__ import annotations

import asyncio
import base64
import sys
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from jarvis.automation.desktop.companion_relay import (
    has_pc_companion,
    pc_connection,
    relay_desktop_command,
)
from jarvis.automation.desktop.keyboard import generated_text
from jarvis.automation.desktop.native_engine import native_desktop_engine
from jarvis.automation.desktop.tools import snapshot_target_async
from jarvis.automation.desktop.typing_scheduler import (
    TYPING_PROFILES,
    TypingConfig,
    typing_scheduler,
)
from jarvis.config.settings import get_settings
from jarvis.security.policy import policy_engine
from jarvis.server.auth import AuthPrincipal, get_current_principal
from jarvis.server.dependencies import get_brain


async def desktop_owner(principal: AuthPrincipal = Depends(get_current_principal)) -> AuthPrincipal:
    if (
        principal.user_id != 1
        or not principal.is_admin
        or principal.device_id
        or get_settings().server.deployment_profile == "public_demo"
    ):
        raise HTTPException(403, "Desktop access requires an interactive owner session")
    return principal


router = APIRouter(
    prefix="/desktop", tags=["Desktop Control"], dependencies=[Depends(desktop_owner)]
)


def _use_companion(principal: AuthPrincipal) -> bool:
    return not native_desktop_engine.is_available and has_pc_companion(principal)


class DesktopTypeRequest(BaseModel):
    text: str | None = Field(default=None, max_length=100_000)
    stream_prompt: str | None = Field(default=None, max_length=10_000)
    profile: Literal["slow", "natural", "fast", "turbo", "custom"] = "natural"
    wpm: float | None = Field(default=None, ge=10.0, le=600.0)
    sentence_pause_ms: float | None = Field(default=None, ge=0.0, le=3000.0)
    paragraph_pause_ms: float | None = Field(default=None, ge=0.0, le=5000.0)
    expected_hwnd: int | None = Field(default=None, gt=0, le=2**63 - 1)
    expected_pid: int | None = Field(default=None, gt=0, le=2**32 - 1)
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
    region: tuple[int, int, int, int] | None = None
    backend: Literal["gdi", "wgc", "dxgi"] = "gdi"
    approval_id: str | None = None


class DesktopMouseRequest(BaseModel):
    action: str = Field(description="move | smooth_move | click | drag_select | scroll | uia_click")
    x: int | None = None
    y: int | None = None
    start_x: int | None = None
    start_y: int | None = None
    end_x: int | None = None
    end_y: int | None = None
    button: Literal["left", "right", "middle"] = "left"
    clicks: int = Field(default=1, ge=-50, le=50)
    duration: float = Field(default=0.25, ge=0.0, le=5.0)
    element_name: str | None = Field(default=None, max_length=256)
    hwnd: int = Field(default=0, ge=0, le=2**63 - 1)
    approval_id: str | None = None


class DesktopHotkeyRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=6)
    expected_hwnd: int | None = Field(default=None, gt=0, le=2**63 - 1)
    approval_id: str | None = None


@router.get("/status")
async def desktop_status(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return target window, UIA focus, cursor, typing, monitors, and emergency state."""
    if _use_companion(principal):
        try:
            remote = await relay_desktop_command("desktop_status", principal=principal, timeout=15)
            return {
                "native_engine_available": bool(remote.get("native_engine_available", False)),
                "platform": remote.get("platform", "win32"),
                "transport": "pc_companion",
                "companion_connected": True,
                "emergency_stopped": bool(remote.get("emergency_stopped"))
                or policy_engine.is_paused,
                "global_paused": policy_engine.is_paused,
                "foreground_window": remote.get("foreground_window", {}),
                "focused_element": remote.get("focused_element", {}),
                "cursor": remote.get("cursor", {"x": 0, "y": 0}),
                "mouse_status": remote.get("mouse_status", {}),
                "monitors": remote.get("monitors", []),
                "typing": remote.get("typing", typing_scheduler.status),
                "profiles": TYPING_PROFILES,
            }
        except Exception as exc:
            return {
                "native_engine_available": False,
                "platform": sys.platform,
                "transport": "pc_companion",
                "companion_connected": True,
                "emergency_stopped": policy_engine.is_paused,
                "global_paused": policy_engine.is_paused,
                "foreground_window": {"error": str(exc)},
                "focused_element": {},
                "cursor": {"x": 0, "y": 0},
                "mouse_status": {},
                "monitors": [],
                "typing": typing_scheduler.status,
                "profiles": TYPING_PROFILES,
            }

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
        "transport": "local_dll" if available else "none",
        "companion_connected": has_pc_companion(principal),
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
    if _use_companion(principal):
        try:
            remote = await relay_desktop_command("desktop_windows", principal=principal, timeout=15)
            windows = remote.get("windows", [])
            return {"available": True, "count": len(windows), "windows": windows}
        except Exception:
            return {"available": False, "windows": []}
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
    clamped = max(1, min(6, max_depth))
    if _use_companion(principal):
        try:
            remote = await relay_desktop_command(
                "desktop_uia",
                {"hwnd": hwnd, "max_depth": clamped},
                principal=principal,
                timeout=20,
            )
            return {
                "available": True,
                "focused": remote.get("focused", {}),
                "elements": remote.get("elements", []),
            }
        except Exception:
            return {"available": False, "focused": {}, "elements": []}
    if not native_desktop_engine.is_available:
        return {"available": False, "focused": {}, "elements": []}
    focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
    elements = await asyncio.to_thread(native_desktop_engine.inspect_uia_tree, hwnd, clamped)
    return {"available": True, "focused": focused, "elements": elements}


@router.post("/type")
async def desktop_type(
    body: DesktopTypeRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Policy-gated character-by-character typing (literal text or real-time LLM stream)."""
    if bool(body.text) == bool(body.stream_prompt) or body.allow_password_field:
        raise HTTPException(422, "Specify exactly one input mode. Password fields are prohibited.")
    if not (body.expected_hwnd or body.expected_process or body.expected_title):
        raise HTTPException(422, "Specify an intended target window or process")

    connection = pc_connection(principal) if not native_desktop_engine.is_available else None
    use_remote = connection is not None
    if not native_desktop_engine.is_available and not use_remote:
        raise HTTPException(503, "Windows desktop unavailable")

    if use_remote:
        try:
            v = await relay_desktop_command(
                "desktop_verify_target",
                {
                    "expected_hwnd": body.expected_hwnd,
                    "expected_pid": body.expected_pid,
                    "expected_process": body.expected_process,
                    "expected_title": body.expected_title,
                },
                principal=principal,
                expected_connection=connection,
                timeout=15,
            )
            valid = v.get("valid") is True
            reason = str(v.get("reason") or "Target verification failed")
            target = dict(v.get("target") or {})
            if valid and (
                not all(target.get(k) for k in ("hwnd", "pid", "process", "focus_id"))
                or target.get("elevated")
                or (body.expected_hwnd and body.expected_hwnd != target["hwnd"])
                or (body.expected_pid and body.expected_pid != target["pid"])
            ):
                raise ValueError("Invalid companion target")
        except Exception as exc:
            raise HTTPException(503, f"Desktop companion unreachable: {exc}") from exc
    else:
        valid, reason, target = await asyncio.to_thread(
            native_desktop_engine.verify_target,
            expected_hwnd=body.expected_hwnd,
            expected_pid=body.expected_pid,
            expected_process=body.expected_process,
            expected_title_substr=body.expected_title,
        )
    if not valid:
        raise HTTPException(409, reason)
    if body.stream_prompt and str(target.get("process", "")).casefold() != "notepad.exe":
        raise HTTPException(422, "Stream into Notepad or review a generated draft before typing")

    brain = get_brain()
    tool = brain.tools.get("desktop_type_stream" if body.stream_prompt else "desktop_keyboard_type")
    if tool is None:
        raise HTTPException(status_code=503, detail="desktop_keyboard_type tool unavailable")

    decision = await policy_engine.evaluate_tool_call(
        principal=principal,
        tool=tool,
        validated_args={
            **body.model_dump(exclude={"approval_id"}),
            **({"connection_id": connection} if connection else {}),
            "actual_hwnd": target["hwnd"],
            "actual_pid": target["pid"],
            "actual_process": target["process"],
            "focus_id": target["focus_id"],
        },
        approval_id=body.approval_id,
        target_resource=f"window:{target['pid']}:{target['hwnd']}",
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

    if use_remote:
        text_to_send = body.text or ""
        if body.stream_prompt:
            parts: list[str] = []
            async for chunk in generated_text(body.stream_prompt, principal.user_id):
                parts.append(chunk)
            text_to_send = "".join(parts)
        try:
            return await relay_desktop_command(
                "desktop_type",
                {
                    "text": text_to_send,
                    "profile": body.profile,
                    "wpm": body.wpm,
                    "sentence_pause_ms": body.sentence_pause_ms,
                    "paragraph_pause_ms": body.paragraph_pause_ms,
                    "expected_hwnd": target["hwnd"],
                    "expected_pid": target["pid"],
                    "expected_process": target["process"],
                    "expected_title": body.expected_title,
                    "expected_focus_id": target["focus_id"],
                },
                principal=principal,
                expected_connection=connection,
                timeout=300,
            )
        except Exception as exc:
            raise HTTPException(409, f"Desktop companion typing failed: {exc}") from exc

    cfg = TypingConfig(
        profile=body.profile,
        wpm=body.wpm,
        sentence_pause_ms=body.sentence_pause_ms,
        paragraph_pause_ms=body.paragraph_pause_ms,
        expected_focus_id=target["focus_id"],
    )

    options: dict[str, Any] = dict(
        config=cfg,
        expected_hwnd=target["hwnd"],
        expected_pid=target["pid"],
        expected_process=target["process"],
        expected_title_substr=body.expected_title,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
    )
    try:
        if body.stream_prompt:
            return await typing_scheduler.type_stream(
                generated_text(body.stream_prompt, principal.user_id), **options
            )
        return await typing_scheduler.type_text(body.text or "", **options)
    except RuntimeError as exc:
        raise HTTPException(409, "Typing unavailable or already active") from exc


@router.post("/pause")
async def pause_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    if _use_companion(principal):
        return await relay_desktop_command("desktop_pause", principal=principal, timeout=10)
    return typing_scheduler.pause()


@router.post("/resume")
async def resume_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    if _use_companion(principal):
        return await relay_desktop_command("desktop_resume", principal=principal, timeout=10)
    return typing_scheduler.resume()


@router.post("/cancel")
async def cancel_typing(principal: AuthPrincipal = Depends(get_current_principal)):
    if _use_companion(principal):
        return await relay_desktop_command("desktop_cancel", principal=principal, timeout=10)
    return typing_scheduler.cancel()


@router.post("/emergency-stop")
async def desktop_emergency_stop(principal: AuthPrincipal = Depends(get_current_principal)):
    policy_engine.pause_autonomous_execution()
    native_desktop_engine.emergency_stop()
    typing_scheduler.emergency_stop()
    typing_status = typing_scheduler.status
    if _use_companion(principal):
        try:
            remote = await relay_desktop_command(
                "desktop_emergency_stop", principal=principal, timeout=10
            )
            if isinstance(remote.get("typing"), dict):
                typing_status = remote["typing"]
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, "Local stop active. Remote stop unconfirmed") from exc
    return {
        "emergency_stopped": True,
        "global_paused": policy_engine.is_paused,
        "typing": typing_status,
    }


@router.post("/emergency-reset")
async def desktop_emergency_reset(principal: AuthPrincipal = Depends(get_current_principal)):
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Admin role required to reset emergency stop")
    if _use_companion(principal):
        try:
            await relay_desktop_command("desktop_emergency_reset", principal=principal, timeout=35)
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, "Companion reset unconfirmed") from exc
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
    if not body.hwnd or body.hwnd < 1:
        raise HTTPException(422, "Select the target window handle")
    if tool is None:
        raise HTTPException(503, "Desktop window tool unavailable")

    args = {"action": "activate", "title": body.title or "", "hwnd": body.hwnd}
    try:
        binding = await snapshot_target_async(tool.name, args, principal)
        decision = await policy_engine.evaluate_tool_call(
            principal=principal,
            tool=tool,
            validated_args={**args, "_binding": binding},
            approval_id=body.approval_id,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        if decision.decision == "deny":
            raise HTTPException(status_code=403, detail=decision.reason)
        if decision.decision == "require_approval":
            return {"status": "awaiting_approval", "approval_id": decision.approval_id}

        if binding != await snapshot_target_async(tool.name, args, principal):
            raise ValueError("Window identity changed")
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(409, "Window unavailable or changed") from exc
    if "connection_id" in binding:
        return await relay_desktop_command(
            "desktop_window_activate", args, principal=principal, binding=binding
        )
    return await asyncio.to_thread(
        WindowManager.activate_window, body.title, hwnd=body.hwnd, binding=binding
    )


@router.post("/screenshot")
async def desktop_screenshot(
    request: Request,
    body: ScreenCaptureRequest | None = None,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await capture_authorized(request, body or ScreenCaptureRequest(), principal)


async def capture_authorized(
    request: Request,
    req: ScreenCaptureRequest,
    principal: AuthPrincipal,
    *,
    analysis: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Bind capture, destination and analysis in the same single-use authorization."""
    connection = pc_connection(principal) if not native_desktop_engine.is_available else None
    use_remote = connection is not None
    if not native_desktop_engine.is_available and not use_remote:
        raise HTTPException(
            status_code=503, detail="Native desktop capture unavailable on this host"
        )
    if req.region:
        x, y, width, height = req.region
        if (
            req.backend != "gdi"
            or not 0 < width <= 16384
            or not 0 < height <= 16384
            or width * height > 33_554_432
            or max(abs(x), abs(y)) > 131072
        ):
            raise HTTPException(422, "Invalid capture region or backend")
    tool = get_brain().tools.get("desktop_screen_capture")
    if tool is None:
        raise HTTPException(503, "Desktop capture unavailable")
    decision = await policy_engine.evaluate_tool_call(
        principal=principal,
        tool=tool,
        validated_args={
            **req.model_dump(exclude={"approval_id"}),
            **({"connection_id": connection} if connection else {}),
            **({"analysis": analysis} if analysis else {}),
        },
        approval_id=req.approval_id,
        target_resource=f"display:{req.monitor_index}",
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    if decision.decision == "deny":
        raise HTTPException(403, decision.reason)
    if decision.decision == "require_approval":
        return {"status": "awaiting_approval", "approval_id": decision.approval_id}

    if use_remote:
        try:
            remote = await relay_desktop_command(
                "desktop_screenshot",
                {
                    "monitor_index": req.monitor_index,
                    "region": list(req.region) if req.region else None,
                    "backend": req.backend,
                },
                principal=principal,
                expected_connection=connection,
                timeout=30,
            )
            return {
                "bounds": remote.get("bounds", {}),
                "size_bytes": int(remote.get("size_bytes", 0)),
                "image_b64": str(remote.get("image_b64") or remote.get("image_base64") or ""),
            }
        except Exception as exc:
            raise HTTPException(503, f"Desktop companion capture unavailable: {exc}") from exc

    try:
        png_bytes, bounds = await asyncio.to_thread(
            native_desktop_engine.capture_screen_png,
            region=req.region,
            monitor_index=req.monitor_index,
            backend=req.backend,
        )
    except ValueError as exc:
        raise HTTPException(422, "Invalid monitor or bounds") from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Screen capture unavailable") from exc
    return {
        "bounds": bounds,
        "size_bytes": len(png_bytes),
        "image_b64": base64.b64encode(png_bytes).decode("ascii"),
    }


async def _dispatch_input(
    body: DesktopMouseRequest | DesktopHotkeyRequest,
    tool_name: str,
    request: Request,
    principal: AuthPrincipal,
) -> dict[str, Any]:
    """Bind approval to the physical target, then check it again under exclusive ownership."""
    if not native_desktop_engine.is_available and not _use_companion(principal):
        raise HTTPException(503, "Native Windows input unavailable")
    tool = get_brain().tools.get(tool_name)
    if tool is None:
        raise HTTPException(503, "Desktop input tool unavailable")
    args = body.model_dump(exclude={"approval_id"}, exclude_none=True)
    try:
        binding = await snapshot_target_async(tool_name, args, principal)
    except (ValueError, OSError, RuntimeError) as exc:
        raise HTTPException(409, "Select and focus the intended target window") from exc
    decision = await policy_engine.evaluate_tool_call(
        principal=principal,
        tool=tool,
        validated_args={**args, "_binding": binding},
        approval_id=body.approval_id,
        target_resource=f"window:{binding['pid']}:{binding['hwnd']}",
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    if decision.decision == "deny":
        raise HTTPException(403, decision.reason)
    if decision.decision == "require_approval":
        return {
            "status": "awaiting_approval",
            "approval_id": decision.approval_id,
            "risk_level": decision.risk_level.value,
            "reason": decision.reason,
        }
    if decision.decision != "allow":
        raise HTTPException(403, "Desktop action not authorized")
    try:
        if "connection_id" in binding:
            if binding != await snapshot_target_async(tool_name, args, principal):
                raise HTTPException(409, "Desktop target changed")
            return await relay_desktop_command(
                "desktop_hotkey" if isinstance(body, DesktopHotkeyRequest) else "desktop_mouse",
                args,
                principal=principal,
                binding=binding,
            )
        with native_desktop_engine.keyboard_session():
            if binding != await snapshot_target_async(tool_name, args, principal):
                raise HTTPException(409, "Desktop target changed")
            if isinstance(body, DesktopHotkeyRequest):
                from jarvis.automation.desktop.keyboard import KeyboardController

                return await KeyboardController.hotkey(*body.keys)
            return await _send_pointer(body, binding["hwnd"])
    except (ValueError, OSError, RuntimeError) as exc:
        raise HTTPException(409, "Input unavailable, busy or blocked by Windows") from exc


@router.post("/mouse")
async def desktop_mouse_action(
    body: DesktopMouseRequest,
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    names = {
        "move": "desktop_mouse_move",
        "smooth_move": "desktop_mouse_move",
        "click": "desktop_mouse_click",
        "drag_select": "desktop_mouse_drag",
        "scroll": "desktop_scroll",
        "uia_click": "desktop_uia_click",
    }
    if body.action not in names:
        raise HTTPException(422, "Unsupported pointer action")
    if body.action in {"move", "smooth_move"} and (body.x is None or body.y is None):
        raise HTTPException(422, "Supply both coordinates")
    if body.action in {"click", "uia_click"} and body.clicks not in {1, 2, 3}:
        raise HTTPException(422, "Supply one to three clicks")
    if body.action == "uia_click" and not (body.element_name or "").strip():
        raise HTTPException(422, "Supply an accessible element name")
    if body.action == "scroll" and (not body.clicks or body.x is not None or body.y is not None):
        raise HTTPException(422, "Scroll uses the current pointer position and nonzero clicks")
    if body.action == "drag_select" and (
        None in (body.start_x, body.start_y, body.end_x, body.end_y) or body.duration < 0.02
    ):
        raise HTTPException(422, "Supply start and end coordinates and at least 20 ms")
    return await _dispatch_input(body, names[body.action], request, principal)


async def _send_pointer(body: DesktopMouseRequest, hwnd: int) -> dict[str, Any]:
    from jarvis.automation.desktop.mouse import MouseController

    if body.action in ("move", "smooth_move"):
        if body.x is None or body.y is None:
            raise HTTPException(status_code=422, detail="x and y are required for move")
        return await MouseController.move_to(
            body.x,
            body.y,
            duration=body.duration if body.action == "smooth_move" else 0.0,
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
            hwnd=hwnd,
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
    if not body.expected_hwnd or any(not key.strip() or len(key) > 32 for key in body.keys):
        raise HTTPException(422, "Supply the target window and valid key names")
    return await _dispatch_input(body, "desktop_keyboard_hotkey", request, principal)


# ---------------------------------------------------------------------------
# Streaming Pilot Computer-Use Mode
# ---------------------------------------------------------------------------
class PilotToggleRequest(BaseModel):
    enabled: bool


class PilotRunRequest(BaseModel):
    request: str = Field(..., min_length=1, max_length=2000)
    approval_id: str | None = None
    enable_overlay: bool = False


@router.get("/pilot/status")
async def pilot_status(principal: AuthPrincipal = Depends(get_current_principal)):
    """Return Pilot mode active state, safety limits, step progress, and cursor overlay state."""
    from jarvis.automation.desktop.pilot import pilot_runner

    return pilot_runner.status_dict()


@router.post("/pilot/toggle")
async def pilot_toggle(
    body: PilotToggleRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Enable or disable Pilot mode (enforces public_demo prohibition)."""
    from jarvis.automation.desktop.pilot import pilot_runner

    try:
        message = pilot_runner.set_enabled(body.enabled)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    return {"message": message, **pilot_runner.status_dict()}


@router.post("/pilot/stop")
async def pilot_stop(principal: AuthPrincipal = Depends(get_current_principal)):
    """Trigger immediate Pilot abort and native desktop emergency stop."""
    from jarvis.automation.desktop.pilot import pilot_runner

    pilot_runner.abort("Stopped via /api/desktop/pilot/stop")
    native_desktop_engine.emergency_stop()
    return {"stopped": True, **pilot_runner.status_dict()}


@router.post("/pilot/run")
async def pilot_run(
    body: PilotRunRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """Execute a streaming Pilot task through PolicyEngine + NativeDesktopEngine."""
    from jarvis.automation.desktop.pilot import pilot_runner

    if not native_desktop_engine.is_available:
        raise HTTPException(503, "Native Windows desktop engine is unavailable")

    events = []
    async for ev in pilot_runner.run_stream(
        body.request,
        principal=principal,
        approval_id=body.approval_id,
        enable_overlay=body.enable_overlay,
    ):
        events.append(
            {
                "kind": ev.kind,
                "message": ev.message,
                "step": ev.step,
                "command": ev.command,
                "approval_id": ev.approval_id,
            }
        )
    final_kind = events[-1]["kind"] if events else "done"
    return {
        "status": final_kind,
        "events": events,
        "pilot": pilot_runner.status_dict(),
    }
