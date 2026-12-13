"""
Jarvis OS — Native Desktop Tools.

Exposes verified Win32 desktop automation, character-by-character typing,
UI Automation inspection, and native screen capture to the AI Planner.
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
                    default=True,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        x = params.get("x")
        y = params.get("y")
        if x is None or y is None:
            return ToolResult(success=False, error="x and y coordinates are required.")
        try:
            from jarvis.automation.desktop.mouse import MouseController

            smooth = bool(params.get("smooth", True))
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
                    description="Typing speed profile: slow | natural | fast | turbo",
                    required=False,
                    default="natural",
                ),
                ToolParameter(
                    name="wpm", type="number", description="Optional custom WPM", required=False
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
            from jarvis.automation.desktop.keyboard import KeyboardController

            result = await KeyboardController.type_text(
                str(text),
                profile=str(params.get("profile") or "natural"),
                wpm=params.get("wpm"),
                expected_title=params.get("target_title"),
                expected_process=params.get("target_process"),
            )
            return ToolResult(success=True, output=result)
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
            from jarvis.automation.desktop.keyboard import KeyboardController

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
                    description="'list_all', 'get_active', 'activate', 'position', or 'monitors'",
                    enum=["list_all", "get_active", "activate", "position", "monitors"],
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
            from jarvis.automation.desktop.window import WindowManager

            if action == "list_all":
                return ToolResult(success=True, output={"windows": WindowManager.get_all_windows()})
            if action == "get_active":
                return ToolResult(success=True, output=WindowManager.get_active_window())
            if action == "monitors":
                return ToolResult(success=True, output={"monitors": WindowManager.get_monitors()})
            if action == "activate":
                return ToolResult(
                    success=True,
                    output=WindowManager.activate_window(
                        params.get("title"), hwnd=params.get("hwnd")
                    ),
                )
            if action == "position":
                hwnd = params.get("hwnd")
                if not hwnd:
                    return ToolResult(success=False, error="hwnd is required for position action.")
                return ToolResult(
                    success=True,
                    output=WindowManager.position_window(
                        int(hwnd),
                        int(params.get("x", 0)),
                        int(params.get("y", 0)),
                        int(params.get("width", 1024)),
                        int(params.get("height", 768)),
                    ),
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
                "Inspect the focused UI control and Microsoft UI Automation "
                "accessibility tree."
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
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            hwnd = int(params.get("hwnd") or 0)
            depth = max(1, min(6, int(params.get("max_depth") or 3)))
            focused = await asyncio.to_thread(native_desktop_engine.get_focused_element)
            tree = await asyncio.to_thread(native_desktop_engine.inspect_uia_tree, hwnd, depth)
            return ToolResult(
                success=True, output={"focused": focused, "elements": tree, "count": len(tree)}
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class DesktopScreenCaptureTool(Tool):
    """Capture a monitor or screen region via native GDI BitBlt."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_screen_capture",
            description=(
                "Capture a screenshot of a monitor or region using the "
                "native Win32 engine."
            ),
            category=ToolCategory.DESKTOP,
            risk_level=RiskLevel.MEDIUM,
            side_effects="read_local",
            parameters=[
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
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            png_bytes, bounds = await asyncio.to_thread(
                native_desktop_engine.capture_screen_png,
                monitor_index=params.get("monitor_index", 0),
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
    """Drag the mouse between two points to select text, move items, or draw."""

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
            from jarvis.automation.desktop.native_engine import native_desktop_engine

            text = await asyncio.to_thread(native_desktop_engine.get_clipboard_text)
            return ToolResult(success=True, output={"text": text, "length": len(text)})
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


def get_desktop_tools() -> list[Tool]:
    """Return instances of all built-in native desktop tools."""
    return [
        MouseMoveTool(),
        MouseClickTool(),
        MouseDragTool(),
        MousePositionTool(),
        MouseScrollTool(),
        KeyboardTypeTool(),
        KeyboardHotkeyTool(),
        WindowManagerTool(),
        UIAInspectTool(),
        UIAClickElementTool(),
        ClipboardReadTool(),
        DesktopScreenCaptureTool(),
    ]
