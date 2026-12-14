"""
Jarvis OS — Native Desktop Tools.

Exposes verified Win32 desktop automation, character-by-character typing,
UI Automation inspection/clicking, clipboard reading, and native screen capture
to the AI Planner.
"""

from __future__ import annotations

import asyncio
import base64
from typing import Any

import structlog

from jarvis.tools.base import (
    RiskLevel,
    Tool,
    ToolCategory,
    ToolMetadata,
    ToolParameter,
    ToolResult,
)

logger = structlog.get_logger(__name__)


INPUT_TOOLS = frozenset(
    {
        "desktop_keyboard_type",
        "desktop_keyboard_hotkey",
        "desktop_type_stream",
        "desktop_scroll",
        "desktop_drag_drop",
        "desktop_mouse_drag",
        "desktop_mouse_move",
        "desktop_mouse_click",
        "desktop_uia_click",
        "desktop_window_manager",
    }
)


def snapshot_target(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Compute trusted approval fields from Windows. Never accept them from the caller."""
    from jarvis.automation.desktop.native_engine import native_desktop_engine as engine

    if name == "desktop_window_manager":
        if args.get("action") not in {"activate", "position", "close"}:
            return {}
        windows = [w for w in engine.enumerate_windows() if w.get("hwnd") == args.get("hwnd")]
        if len(windows) != 1 or not windows[0].get("pid") or windows[0].get("elevated"):
            raise ValueError("Select an accessible window")
        win = windows[0]
        if (
            not win.get("process")
            or str(args.get("title") or "").casefold() not in win["title"].casefold()
        ):
            raise ValueError("Window identity changed")
        return {k: win[k] for k in ("hwnd", "pid", "process")}

    keyboard = name.startswith("desktop_keyboard_") or name == "desktop_type_stream"
    hwnd = (
        args.get("expected_hwnd")
        if keyboard
        else (args.get("expected_hwnd") or args.get("hwnd") or None)
    )
    if keyboard and (type(hwnd) is not int or not 0 < hwnd < 2**63):
        raise ValueError("Select a valid window")
    valid, _, fg = engine.verify_target(
        expected_hwnd=hwnd,
        expected_title_substr=args.get("target_title"),
        expected_process="notepad.exe"
        if name == "desktop_type_stream"
        else args.get("target_process"),
    )
    if not valid:
        raise ValueError("Unable to verify foreground and keyboard focus")
    binding: dict[str, Any] = {k: fg[k] for k in ("hwnd", "pid", "process", "focus_id")}
    if keyboard or name == "desktop_uia_click":
        return binding

    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = wintypes.HWND
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    points: list[wintypes.POINT] = []
    if name == "desktop_mouse_drag":
        if not all(
            key in args and abs(int(args[key])) <= 131072
            for key in ("start_x", "start_y", "end_x", "end_y")
        ):
            raise ValueError("Supply valid drag start and end coordinates")
        points.append(wintypes.POINT(int(args["start_x"]), int(args["start_y"])))
        points.append(wintypes.POINT(int(args["end_x"]), int(args["end_y"])))
    else:
        if "x" not in args or name == "desktop_drag_drop":
            cursor = wintypes.POINT()
            if not user.GetCursorPos(ctypes.byref(cursor)):
                raise ValueError("Cursor position unavailable")
            points.append(cursor)
        if "x" in args or "y" in args:
            if not all(key in args and abs(args[key]) <= 131072 for key in ("x", "y")):
                raise ValueError("Supply a valid coordinate pair")
            points.append(wintypes.POINT(args["x"], args["y"]))
    for point in points:
        child = user.WindowFromPoint(point)
        if not child or user.GetAncestor(child, 2) != fg["hwnd"]:
            raise ValueError("Pointer must stay within the approved foreground window")
    binding["points"] = [[point.x, point.y] for point in points]
    return binding


def _use_companion_for_tool() -> bool:
    from jarvis.automation.desktop.companion_relay import has_pc_companion
    from jarvis.automation.desktop.native_engine import native_desktop_engine
    from jarvis.tools.execution_context import tool_actor

    return not native_desktop_engine.is_available and has_pc_companion(tool_actor.get())


async def snapshot_target_async(
    name: str, args: dict[str, Any], principal: Any = None
) -> dict[str, Any]:
    """Async target binding: uses local Win32 DLL when present, or PC companion relay."""
    from jarvis.automation.desktop.companion_relay import pc_connection, relay_desktop_command
    from jarvis.automation.desktop.native_engine import native_desktop_engine

    connection = pc_connection(principal)
    if native_desktop_engine.is_available or connection is None:
        return await asyncio.to_thread(snapshot_target, name, args)

    if name == "desktop_window_manager":
        if args.get("action") not in {"activate", "position", "close"}:
            return {}
        remote = await relay_desktop_command(
            "desktop_windows", principal=principal, expected_connection=connection, timeout=15
        )
        windows = [w for w in remote.get("windows", []) if w.get("hwnd") == args.get("hwnd")]
        if len(windows) != 1 or not windows[0].get("pid") or windows[0].get("elevated"):
            raise ValueError("Select an accessible window")
        win = windows[0]
        if (
            not win.get("process")
            or str(args.get("title") or "").casefold() not in str(win.get("title", "")).casefold()
        ):
            raise ValueError("Window identity changed")
        return {"connection_id": connection, **{k: win[k] for k in ("hwnd", "pid", "process")}}

    keyboard = name.startswith("desktop_keyboard_") or name == "desktop_type_stream"
    hwnd = (
        args.get("expected_hwnd")
        if keyboard
        else (args.get("expected_hwnd") or args.get("hwnd") or None)
    )
    if keyboard and (type(hwnd) is not int or not 0 < hwnd < 2**63):
        raise ValueError("Select a valid window")
    res = await relay_desktop_command(
        "desktop_verify_target",
        {
            "expected_hwnd": hwnd,
            "expected_title": args.get("target_title"),
            "expected_process": "notepad.exe"
            if name == "desktop_type_stream"
            else args.get("target_process"),
        },
        principal=principal,
        expected_connection=connection,
        timeout=15,
    )
    if not res.get("valid"):
        raise ValueError(str(res.get("reason") or "Unable to verify foreground and keyboard focus"))
    fg = dict(res.get("target") or {})
    if (
        not all(fg.get(k) for k in ("hwnd", "pid", "process", "focus_id"))
        or (hwnd and hwnd != fg["hwnd"])
        or fg.get("elevated")
    ):
        raise ValueError("Desktop companion returned an invalid target")
    return {
        "connection_id": connection,
        **{k: fg[k] for k in ("hwnd", "pid", "process", "focus_id")},
    }


class MouseMoveTool(Tool):
    """Move the physical mouse cursor."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_mouse_move",
            description="Move the mouse cursor to specific coordinates.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(name="x", type="integer", description="X coordinate"),
                ToolParameter(name="y", type="integer", description="Y coordinate"),
                ToolParameter(
                    name="smooth",
                    type="boolean",
                    description="Interpolate cursor smoothly using ease-in-out",
                    required=False,
                    default=False,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        x = params.get("x")
        y = params.get("y")
        if x is None or y is None:
            return ToolResult(success=False, error="x and y coordinates are required.")
        try:
            smooth = bool(params.get("smooth", False))
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_mouse",
                    {"action": "smooth_move" if smooth else "move", "x": int(x), "y": int(y)},
                    binding=params["_binding"],
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.mouse import MouseController

            result = await MouseController.move_to(int(x), int(y), smooth=smooth)
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class MouseClickTool(Tool):
    """Click the physical mouse."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_mouse_click",
            description="Click the mouse. Optionally move to coordinates first.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(
                    name="x", type="integer", description="Optional X coordinate", required=False
                ),
                ToolParameter(
                    name="y", type="integer", description="Optional Y coordinate", required=False
                ),
                ToolParameter(
                    name="button",
                    type="string",
                    description="'left', 'middle', or 'right'",
                    required=False,
                    default="left",
                ),
                ToolParameter(
                    name="clicks",
                    type="integer",
                    description="Number of clicks",
                    required=False,
                    default=1,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_mouse",
                    {
                        "action": "click",
                        "x": params.get("x"),
                        "y": params.get("y"),
                        "button": params.get("button", "left"),
                        "clicks": params.get("clicks", 1),
                    },
                    binding=params["_binding"],
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.mouse import MouseController

            result = await MouseController.click(
                x=params.get("x"),
                y=params.get("y"),
                button=params.get("button", "left"),
                clicks=params.get("clicks", 1),
            )
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class MouseScrollTool(Tool):
    """Scroll the mouse wheel vertically."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_scroll",
            description="Scroll mouse wheel up (positive clicks) or down (negative clicks).",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(
                    name="clicks",
                    type="integer",
                    description="Scroll ticks (positive up, negative down)",
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_mouse",
                    {"action": "scroll", "clicks": int(params.get("clicks", -3))},
                    binding=params["_binding"],
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.mouse import MouseController

            result = await MouseController.scroll(int(params.get("clicks", -3)))
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class KeyboardTypeTool(Tool):
    """Type Unicode text character-by-character via native Win32 SendInput."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_keyboard_type",
            timeout_s=600,
            max_retries=0,
            idempotent=False,
            description=(
                "Type Unicode text character-by-character into a verified window "
                "using native SendInput."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(
                    name="text", type="string", description="Text to type character-by-character"
                ),
                ToolParameter(
                    name="profile",
                    type="string",
                    description="Typing profile: slow, natural, fast, turbo or custom",
                    enum=["slow", "natural", "fast", "turbo", "custom"],
                    required=False,
                    default="natural",
                ),
                ToolParameter(
                    name="wpm", type="number", description="Optional custom WPM", required=False
                ),
                ToolParameter(
                    name="expected_hwnd",
                    type="integer",
                    description="Approved target window handle",
                ),
                ToolParameter(
                    name="target_title",
                    type="string",
                    description="Expected window title substring",
                    required=False,
                ),
                ToolParameter(
                    name="target_process",
                    type="string",
                    description="Expected process name (e.g. notepad.exe)",
                    required=False,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        text = params.get("text")
        if not text:
            return ToolResult(success=False, error="Text is required.")
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_type",
                    {
                        "text": str(text),
                        "profile": str(params.get("profile") or "natural"),
                        "wpm": params.get("wpm"),
                        "expected_title": params.get("target_title"),
                        "expected_hwnd": params["expected_hwnd"],
                        "expected_pid": params["_binding"]["pid"],
                        "expected_focus_id": params["_binding"]["focus_id"],
                        "expected_process": params.get("target_process"),
                    },
                    timeout=300,
                    binding=params["_binding"],
                )
                return ToolResult(
                    success=result.get("state") == "completed",
                    output=result,
                    error=result.get("error"),
                )
            from jarvis.automation.desktop.keyboard import KeyboardController

            result = await KeyboardController.type_text(
                str(text),
                profile=str(params.get("profile") or "natural"),
                wpm=params.get("wpm"),
                expected_title=params.get("target_title"),
                expected_hwnd=params["expected_hwnd"],
                expected_pid=params["_binding"]["pid"],
                expected_focus_id=params["_binding"]["focus_id"],
                expected_process=params.get("target_process"),
            )
            return ToolResult(
                success=result.get("state") == "completed", output=result, error=result.get("error")
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class KeyboardHotkeyTool(Tool):
    """Press a keyboard hotkey combination."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_keyboard_hotkey",
            description="Press a combination of keys (e.g., ctrl, c).",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(
                    name="expected_hwnd",
                    type="integer",
                    description="Approved target window handle",
                ),
                ToolParameter(
                    name="keys", type="string", description="Comma-separated list of keys"
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        keys_str = params.get("keys")
        if not keys_str:
            return ToolResult(success=False, error="Keys are required.")
        keys = [k.strip() for k in str(keys_str).split(",") if k.strip()]
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                v = await relay_desktop_command(
                    "desktop_verify_target",
                    {
                        "expected_hwnd": params["expected_hwnd"],
                        "expected_pid": params["_binding"]["pid"],
                    },
                )
                fg = dict(v.get("target") or {})
                if not v.get("valid") or fg.get("focus_id") != params["_binding"]["focus_id"]:
                    return ToolResult(success=False, error="Focused target changed")
                result = await relay_desktop_command(
                    "desktop_hotkey", {"keys": keys}, binding=params["_binding"]
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.keyboard import KeyboardController
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            valid, _, fg = await asyncio.to_thread(
                native_desktop_engine.verify_target,
                expected_hwnd=params["expected_hwnd"],
                expected_pid=params["_binding"]["pid"],
            )
            if not valid or fg.get("focus_id") != params["_binding"]["focus_id"]:
                return ToolResult(success=False, error="Focused target changed")
            result = await KeyboardController.hotkey(*keys)
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class WindowManagerTool(Tool):
    """Manage application windows and monitors natively."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_window_manager",
            description="Enumerate, inspect, activate, or position open desktop windows.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            parameters=[
                ToolParameter(
                    name="action",
                    type="string",
                    description=(
                        "'list_all', 'get_active', 'activate', 'position', 'monitors', or 'close'"
                    ),
                    enum=["list_all", "get_active", "activate", "position", "monitors", "close"],
                ),
                ToolParameter(
                    name="title",
                    type="string",
                    description="Window title or process substring",
                    required=False,
                ),
                ToolParameter(
                    name="hwnd", type="integer", description="Target window handle", required=False
                ),
                ToolParameter(
                    name="x",
                    type="integer",
                    description="X coordinate for position",
                    required=False,
                ),
                ToolParameter(
                    name="y",
                    type="integer",
                    description="Y coordinate for position",
                    required=False,
                ),
                ToolParameter(
                    name="width", type="integer", description="Width for position", required=False
                ),
                ToolParameter(
                    name="height", type="integer", description="Height for position", required=False
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        action = params.get("action")
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                if action == "list_all":
                    res = await relay_desktop_command("desktop_windows")
                    return ToolResult(success=True, output={"windows": res.get("windows", [])})
                if action == "get_active":
                    res = await relay_desktop_command("desktop_status")
                    return ToolResult(success=True, output=res.get("foreground_window", {}))
                if action == "monitors":
                    res = await relay_desktop_command("desktop_status")
                    return ToolResult(success=True, output={"monitors": res.get("monitors", [])})
                if action in {"activate", "position", "close"}:
                    hwnd = params.get("hwnd")
                    if not isinstance(hwnd, int) or not 0 < hwnd <= 2**63 - 1:
                        return ToolResult(success=False, error="Select a single target HWND")
                    if action == "activate":
                        outcome = await relay_desktop_command(
                            "desktop_window_activate", {"hwnd": hwnd}, binding=params["_binding"]
                        )
                    elif action == "close":
                        outcome = await relay_desktop_command(
                            "desktop_window_close", {"hwnd": hwnd}, binding=params["_binding"]
                        )
                    else:
                        outcome = await relay_desktop_command(
                            "desktop_window_position",
                            {
                                "hwnd": hwnd,
                                "x": params.get("x", 0),
                                "y": params.get("y", 0),
                                "width": params.get("width", 1024),
                                "height": params.get("height", 768),
                            },
                            binding=params["_binding"],
                        )
                    ok = outcome.get("status") == "success"
                    return ToolResult(
                        success=ok, output=outcome, error=None if ok else "Window operation failed"
                    )
                return ToolResult(success=False, error=f"Unknown action: {action}")
            from jarvis.automation.desktop.window import WindowManager

            if action == "list_all":
                return ToolResult(success=True, output={"windows": WindowManager.get_all_windows()})
            if action == "get_active":
                return ToolResult(success=True, output=WindowManager.get_active_window())
            if action == "monitors":
                return ToolResult(success=True, output={"monitors": WindowManager.get_monitors()})
            if action in {"activate", "position", "close"}:
                hwnd = params.get("hwnd")
                if not isinstance(hwnd, int) or not 0 < hwnd <= 2**63 - 1:
                    return ToolResult(success=False, error="Select a single target HWND")
                if action == "activate":
                    outcome = await asyncio.to_thread(
                        WindowManager.activate_window,
                        params.get("title"),
                        hwnd=hwnd,
                        binding=params["_binding"],
                    )
                elif action == "close":
                    outcome = await asyncio.to_thread(WindowManager.close_window, hwnd)
                else:
                    outcome = await asyncio.to_thread(
                        WindowManager.position_window,
                        hwnd,
                        params.get("x", 0),
                        params.get("y", 0),
                        params.get("width", 1024),
                        params.get("height", 768),
                    )
                ok = outcome.get("status") == "success"
                return ToolResult(
                    success=ok, output=outcome, error=None if ok else "Window operation failed"
                )
            return ToolResult(success=False, error=f"Unknown action: {action}")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class UIAInspectTool(Tool):
    """Inspect focused UI element and Microsoft UI Automation tree."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_uia_inspect",
            description=(
                "Inspect the focused UI control and Microsoft UI Automation accessibility tree."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="hwnd",
                    type="integer",
                    description="Optional HWND (0 = foreground)",
                    required=False,
                    default=0,
                ),
                ToolParameter(
                    name="max_depth",
                    type="integer",
                    description="Tree traversal depth (1-6)",
                    required=False,
                    default=3,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            hwnd = int(params.get("hwnd") or 0)
            depth = max(1, min(6, int(params.get("max_depth") or 3)))
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                res = await relay_desktop_command(
                    "desktop_uia", {"hwnd": hwnd, "max_depth": depth}, timeout=20
                )
                elements = res.get("elements", [])
                return ToolResult(
                    success=True,
                    output={
                        "focused": res.get("focused", {}),
                        "elements": elements,
                        "count": len(elements),
                    },
                )
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
            tree = await asyncio.to_thread(native_desktop_engine.inspect_uia_tree, hwnd, depth)
            return ToolResult(
                success=True, output={"focused": focused, "elements": tree, "count": len(tree)}
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class DesktopScreenCaptureTool(Tool):
    """Capture a monitor or screen region via native GDI BitBlt, DXGI, or WGC."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_screen_capture",
            description=(
                "Capture a screenshot of a monitor or region using the native Win32 engine."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="read_local",
            parameters=[
                ToolParameter(
                    name="backend",
                    type="string",
                    description="Capture backend",
                    required=False,
                    enum=["gdi", "dxgi", "wgc"],
                    default="gdi",
                ),
                ToolParameter(
                    name="monitor_index",
                    type="integer",
                    description="Monitor index",
                    required=False,
                    default=0,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                res = await relay_desktop_command(
                    "desktop_screenshot",
                    {
                        "monitor_index": params.get("monitor_index", 0),
                        "backend": params.get("backend", "gdi"),
                    },
                    timeout=30,
                )
                return ToolResult(
                    success=True,
                    output={
                        "bounds": res.get("bounds", {}),
                        "size_bytes": int(res.get("size_bytes", 0)),
                        "image_b64": str(res.get("image_b64") or res.get("image_base64") or ""),
                    },
                )
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            png_bytes, bounds = await asyncio.to_thread(
                native_desktop_engine.capture_screen_png,
                monitor_index=params.get("monitor_index", 0),
                backend=params.get("backend", "gdi"),
            )
            return ToolResult(
                success=True,
                output={
                    "bounds": bounds,
                    "size_bytes": len(png_bytes),
                    "image_b64": base64.b64encode(png_bytes).decode("ascii"),
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class MouseDragTool(Tool):
    """Drag from the current cursor position to a destination coordinate."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_drag_drop",
            description="Drag from the current cursor to a screen position.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            idempotent=False,
            max_retries=0,
            parameters=[
                ToolParameter("x", "integer", "Destination X"),
                ToolParameter("y", "integer", "Destination Y"),
                ToolParameter("duration", "number", "Seconds", required=False, default=0.25),
                ToolParameter(
                    "button",
                    "string",
                    "Mouse button",
                    required=False,
                    default="left",
                    enum=["left", "middle", "right"],
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        from jarvis.automation.desktop.mouse import MouseController

        try:
            values = self.metadata.validate_params(
                {k: v for k, v in params.items() if k != "_binding"}
            )
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                values["end_x"] = values.pop("x")
                values["end_y"] = values.pop("y")
                outcome = await relay_desktop_command(
                    "desktop_mouse", {"action": "drag", **values}, binding=params["_binding"]
                )
                return ToolResult(success=True, output=outcome)
            outcome = await MouseController.drag_to(**values)
            return ToolResult(success=True, output=outcome)
        except (RuntimeError, ValueError) as exc:
            return ToolResult(success=False, error=str(exc))


class MouseDragSelectTool(Tool):
    """Drag the mouse between two explicit points to select text, move items, or draw."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_mouse_drag",
            description=(
                "Click and drag from (start_x, start_y) to (end_x, end_y) using native Win32 "
                "SendInput to select text, drag windows, or interact with canvas controls."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            idempotent=False,
            max_retries=0,
            parameters=[
                ToolParameter(name="start_x", type="integer", description="Start X coordinate"),
                ToolParameter(name="start_y", type="integer", description="Start Y coordinate"),
                ToolParameter(name="end_x", type="integer", description="End X coordinate"),
                ToolParameter(name="end_y", type="integer", description="End Y coordinate"),
                ToolParameter(
                    name="button",
                    type="string",
                    description="'left', 'right', or 'middle'",
                    required=False,
                    default="left",
                    enum=["left", "middle", "right"],
                ),
                ToolParameter(
                    name="duration",
                    type="number",
                    description="Drag duration in seconds (default 0.25)",
                    required=False,
                    default=0.25,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_mouse",
                    {
                        "action": "drag_select",
                        "start_x": int(params["start_x"]),
                        "start_y": int(params["start_y"]),
                        "end_x": int(params["end_x"]),
                        "end_y": int(params["end_y"]),
                        "button": str(params.get("button", "left")),
                        "duration": float(params.get("duration", 0.25)),
                    },
                    binding=params["_binding"],
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.mouse import MouseController

            result = await MouseController.drag_to(
                x=int(params["end_x"]),
                y=int(params["end_y"]),
                start_x=int(params["start_x"]),
                start_y=int(params["start_y"]),
                button=str(params.get("button", "left")),
                duration=float(params.get("duration", 0.25)),
            )
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class MousePositionTool(Tool):
    """Read current physical cursor coordinates (X, Y) natively."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_get_cursor",
            description="Get the current physical mouse cursor (x, y) coordinates on screen.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                pos = await relay_desktop_command("desktop_cursor")
                return ToolResult(
                    success=True, output={"x": int(pos.get("x", 0)), "y": int(pos.get("y", 0))}
                )
            from jarvis.automation.desktop.mouse import MouseController

            pos = await MouseController.get_cursor_pos()
            return ToolResult(success=True, output=pos)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class UIAClickElementTool(Tool):
    """Find a visible UI element by name or AutomationId via Windows UIA and click its center."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_uia_click",
            description=(
                "Locate an enabled UI button, tab, menu item, or input field by name or "
                "AutomationId via Microsoft UI Automation and click its center."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            idempotent=False,
            max_retries=0,
            parameters=[
                ToolParameter(
                    name="name",
                    type="string",
                    description="Case-insensitive substring of element Name or AutomationId",
                ),
                ToolParameter(
                    name="hwnd",
                    type="integer",
                    description="Optional target window HWND (0 = foreground window)",
                    required=False,
                    default=0,
                ),
                ToolParameter(
                    name="button",
                    type="string",
                    description="'left', 'right', or 'middle'",
                    required=False,
                    default="left",
                    enum=["left", "middle", "right"],
                ),
                ToolParameter(
                    name="clicks",
                    type="integer",
                    description="Number of clicks (1 or 2)",
                    required=False,
                    default=1,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        name = str(params.get("name") or "").strip()
        if not name:
            return ToolResult(success=False, error="Element name is required.")
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                result = await relay_desktop_command(
                    "desktop_mouse",
                    {
                        "action": "uia_click",
                        "element_name": name,
                        "hwnd": int(params.get("hwnd") or 0),
                        "button": str(params.get("button", "left")),
                        "clicks": int(params.get("clicks", 1)),
                    },
                    binding=params["_binding"],
                )
                return ToolResult(success=True, output=result)
            from jarvis.automation.desktop.mouse import MouseController

            result = await MouseController.click_element(
                name=name,
                hwnd=int(params.get("hwnd") or 0),
                button=str(params.get("button", "left")),
                clicks=int(params.get("clicks", 1)),
            )
            return ToolResult(success=True, output=result)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class ClipboardReadTool(Tool):
    """Read current Unicode text from the Windows clipboard for screen/selection monitoring."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_read_clipboard",
            description="Read the current Unicode text content of the Windows clipboard.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="read_local",
            parameters=[],
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            if _use_companion_for_tool():
                from jarvis.automation.desktop.companion_relay import relay_desktop_command

                res = await relay_desktop_command("desktop_clipboard")
                text = str(res.get("text") or "")
                return ToolResult(success=True, output={"text": text, "length": len(text)})
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            text = await asyncio.to_thread(native_desktop_engine.get_clipboard_text)
            return ToolResult(success=True, output={"text": text, "length": len(text)})
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class StreamingTypingTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_type_stream",
            description="Stream a nonsensitive document into a selected Notepad editor.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.HIGH,
            side_effects="device_control",
            idempotent=False,
            max_retries=0,
            timeout_s=600,
            parameters=[
                ToolParameter("stream_prompt", "string", "Plain document request"),
                ToolParameter("expected_hwnd", "integer", "Approved Notepad window handle"),
                ToolParameter(
                    "profile",
                    "string",
                    "Profile",
                    required=False,
                    default="natural",
                    enum=["slow", "natural", "fast", "turbo", "custom"],
                ),
                ToolParameter("wpm", "number", "Words per minute", required=False),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        from jarvis.automation.desktop.keyboard import generated_text
        from jarvis.automation.desktop.typing_scheduler import TypingConfig, typing_scheduler
        from jarvis.tools.execution_context import tool_actor

        actor = tool_actor.get()
        if not actor or actor.user_id != 1 or not actor.is_admin or actor.device_id:
            return ToolResult(success=False, error="Interactive owner required")
        values = self.metadata.validate_params({k: v for k, v in params.items() if k != "_binding"})
        if (
            not 0 < values["expected_hwnd"] <= 2**63 - 1
            or not 0 < len(values["stream_prompt"]) <= 10000
        ):
            return ToolResult(success=False, error="Invalid window or prompt")
        if _use_companion_for_tool():
            from jarvis.automation.desktop.companion_relay import relay_desktop_command

            parts: list[str] = []
            async for chunk in generated_text(values["stream_prompt"], actor.user_id):
                parts.append(chunk)
            result = await relay_desktop_command(
                "desktop_type",
                {
                    "text": "".join(parts),
                    "profile": values["profile"],
                    "wpm": values.get("wpm"),
                    "expected_hwnd": values["expected_hwnd"],
                    "expected_pid": params["_binding"]["pid"],
                    "expected_process": "notepad.exe",
                    "expected_focus_id": params["_binding"]["focus_id"],
                },
                timeout=300,
                binding=params["_binding"],
            )
            return ToolResult(
                success=result.get("state") == "completed",
                output=result,
                error=result.get("error"),
            )
        result = await typing_scheduler.type_stream(
            generated_text(values["stream_prompt"], actor.user_id),
            config=TypingConfig(
                profile=values["profile"],
                wpm=values.get("wpm"),
                expected_focus_id=params["_binding"]["focus_id"],
            ),
            expected_hwnd=values["expected_hwnd"],
            expected_pid=params["_binding"]["pid"],
            expected_process="notepad.exe",
            user_id=actor.user_id,
            organization_id=actor.organization_id,
        )
        return ToolResult(
            success=result["state"] == "completed", output=result, error=result.get("error")
        )


class TypingControlTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_typing_control",
            description="Control an active typing session by ID.",
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="device_control",
            idempotent=False,
            max_retries=0,
            parameters=[
                ToolParameter("session_id", "string", "Current typing session"),
                ToolParameter("action", "string", "Action", enum=["pause", "resume", "cancel"]),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        from jarvis.automation.desktop.typing_scheduler import typing_scheduler

        values = self.metadata.validate_params({k: v for k, v in params.items() if k != "_binding"})
        if _use_companion_for_tool():
            from jarvis.automation.desktop.companion_relay import relay_desktop_command

            action_map = {
                "pause": "desktop_pause",
                "resume": "desktop_resume",
                "cancel": "desktop_cancel",
            }
            res = await relay_desktop_command(action_map[values["action"]])
            return ToolResult(success=True, output=res)
        status = typing_scheduler.status
        if status["session_id"] != values["session_id"] or status["state"] not in {
            "typing",
            "paused",
        }:
            return ToolResult(success=False, error="Session is no longer active")
        actions = {
            "pause": typing_scheduler.pause,
            "resume": typing_scheduler.resume,
            "cancel": typing_scheduler.cancel,
        }
        return ToolResult(success=True, output=actions[values["action"]]())


def get_desktop_tools() -> list[Tool]:
    """Return instances of all built-in native desktop tools."""
    return [
        MouseMoveTool(),
        MouseClickTool(),
        MouseDragSelectTool(),
        MousePositionTool(),
        MouseScrollTool(),
        KeyboardTypeTool(),
        StreamingTypingTool(),
        TypingControlTool(),
        MouseDragTool(),
        KeyboardHotkeyTool(),
        WindowManagerTool(),
        UIAInspectTool(),
        UIAClickElementTool(),
        ClipboardReadTool(),
        DesktopScreenCaptureTool(),
    ]
