"""Jarvis OS — Native Windows Desktop Interaction Subsystem."""

from jarvis.automation.desktop.keyboard import KeyboardController
from jarvis.automation.desktop.mouse import MouseController
from jarvis.automation.desktop.native_engine import NativeDesktopEngine, native_desktop_engine
from jarvis.automation.desktop.tools import get_desktop_tools
from jarvis.automation.desktop.typing_scheduler import (
    TypingConfig,
    TypingScheduler,
    typing_scheduler,
)
from jarvis.automation.desktop.window import WindowManager

__all__ = [
    "KeyboardController",
    "MouseController",
    "WindowManager",
    "NativeDesktopEngine",
    "native_desktop_engine",
    "TypingConfig",
    "TypingScheduler",
    "typing_scheduler",
    "get_desktop_tools",
]
