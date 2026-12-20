"""
Jarvis OS — Pilot Floating Cursor Overlay.

Provides an optional, click-through, always-on-top Windows layered overlay
that tracks Pilot's active step, verb, target label, and typing preview.
Degrades cleanly to an in-memory state tracker on non-Windows hosts or when
Pillow/Win32 GDI APIs are unavailable.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

BOX_SIZE = (360, 84)
LINGER_SECONDS = 2.5


@dataclass
class PilotCursorState:
    """Thread-safe mutable snapshot of Pilot's floating cursor overlay."""

    x: float = 0.0
    y: float = 0.0
    state: str = "idle"  # idle | thinking | flying | click | typing | confirm | done | error
    verb: str = ""
    label: str = ""
    step: int = 0
    typed: str = ""
    hidden: bool = False
    linger_until: float = 0.0
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "state": self.state,
            "verb": self.verb,
            "label": self.label,
            "step": self.step,
            "typed": self.typed[-48:],
            "hidden": self.hidden,
            "linger_until": self.linger_until,
            "updated_at": self.updated_at,
        }


class PilotCursorOverlay:
    """Manages Pilot's floating status chip and optional Win32 layered cursor window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = PilotCursorState()
        self._active = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def update(self, **kwargs: Any) -> dict[str, Any]:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._state, key):
                    setattr(self._state, key, value)
            self._state.updated_at = time.time()
            return self._state.to_dict()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._state.to_dict()

    def set_active(self, active: bool) -> None:
        with self._lock:
            self._active = active

    def is_visible(self) -> bool:
        with self._lock:
            if self._state.hidden:
                return False
            return self._active or time.time() < self._state.linger_until

    def start(self, *, enable_win32_overlay: bool = False) -> None:
        """Mark overlay active and optionally start the Win32 layered window thread."""
        self.set_active(True)
        if not enable_win32_overlay or sys.platform != "win32":
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_safe,
                daemon=True,
                name="jarvis-pilot-cursor",
            )
            self._thread.start()

    def stop(self) -> None:
        self.set_active(False)
        self._stop_event.set()

    def render_chip_image(self, width: int = BOX_SIZE[0], height: int = BOX_SIZE[1]) -> Any:
        """Render the floating status chip to an RGBA Pillow image."""
        from PIL import Image, ImageDraw

        snap = self.snapshot()
        palette = {
            "thinking": (255, 179, 44),
            "flying": (0, 195, 255),
            "click": (56, 239, 125),
            "typing": (99, 102, 241),
            "confirm": (245, 158, 11),
            "done": (34, 197, 94),
            "error": (239, 68, 68),
            "idle": (0, 195, 255),
        }
        accent = palette.get(snap["state"], (0, 195, 255))
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Pointer dart
        draw.polygon(
            [(6, 6), (22, 16), (14, 24)],
            fill=(*accent, 255),
            outline=(255, 255, 255, 240),
        )
        # Translucent pill chip
        draw.rounded_rectangle(
            (26, 12, width - 6, height - 10),
            radius=14,
            fill=(12, 18, 28, 224),
            outline=(*accent, 230),
            width=2,
        )
        header = f"PILOT #{snap['step']}  {snap['verb'].upper() or snap['state'].upper()}"
        detail = snap["typed"] if snap["state"] == "typing" and snap["typed"] else snap["label"]
        draw.text((40, 22), header[:40], fill=(*accent, 255))
        if detail:
            draw.text((40, 44), detail[:42], fill=(235, 244, 255, 255))
        return img

    def _run_safe(self) -> None:
        try:
            self._win32_loop()
        except Exception as exc:
            logger.debug("pilot_cursor.overlay_stopped", error=str(exc))

    def _win32_loop(self) -> None:
        import ctypes.wintypes as w

        import numpy as np

        class _BMI(ctypes.Structure):
            _fields_ = [
                ("size", w.DWORD),
                ("width", w.LONG),
                ("height", w.LONG),
                ("planes", w.WORD),
                ("bits", w.WORD),
                ("compression", w.DWORD),
                ("image_size", w.DWORD),
                ("xppm", w.LONG),
                ("yppm", w.LONG),
                ("used", w.DWORD),
                ("important", w.DWORD),
            ]

        class _Blend(ctypes.Structure):
            _fields_ = [
                ("op", ctypes.c_byte),
                ("flags", ctypes.c_byte),
                ("alpha", ctypes.c_ubyte),
                ("format", ctypes.c_byte),
            ]

        u32 = ctypes.windll.user32
        g32 = ctypes.windll.gdi32
        bw, bh = BOX_SIZE
        ex = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
        u32.CreateWindowExW.restype = w.HWND
        hwnd = u32.CreateWindowExW(
            ex, "STATIC", None, 0x80000000, 0, 0, 1, 1, None, None, None, None
        )
        screen = u32.GetDC(None)
        mem = g32.CreateCompatibleDC(screen)
        bmi = _BMI(ctypes.sizeof(_BMI), bw, -bh, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        g32.CreateDIBSection.restype = w.HBITMAP
        dib = g32.CreateDIBSection(mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        g32.SelectObject(mem, dib)
        blend = _Blend(0, 0, 255, 1)
        size, origin = w.SIZE(bw, bh), w.POINT(0, 0)
        msg = w.MSG()
        shown = False

        try:
            while not self._stop_event.is_set():
                while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    u32.TranslateMessage(ctypes.byref(msg))
                    u32.DispatchMessageW(ctypes.byref(msg))

                if not self.is_visible():
                    if shown:
                        u32.ShowWindow(hwnd, 0)
                        shown = False
                    time.sleep(0.05)
                    continue

                snap = self.snapshot()
                img = self.render_chip_image(bw, bh)
                arr = np.asarray(img, dtype=np.uint16)
                alpha = arr[..., 3:4]
                bgra = np.concatenate([arr[..., 2::-1] * alpha // 255, alpha], axis=2).astype(
                    np.uint8
                )
                ctypes.memmove(bits, bgra.tobytes(), bw * bh * 4)
                pos = w.POINT(round(snap["x"] - 6), round(snap["y"] - 6))
                u32.UpdateLayeredWindow(
                    hwnd,
                    screen,
                    ctypes.byref(pos),
                    ctypes.byref(size),
                    mem,
                    ctypes.byref(origin),
                    0,
                    ctypes.byref(blend),
                    2,
                )
                if not shown:
                    u32.ShowWindow(hwnd, 8)
                    shown = True
                time.sleep(1 / 30)
        finally:
            u32.DestroyWindow(hwnd)
            g32.DeleteObject(dib)
            g32.DeleteDC(mem)
            u32.ReleaseDC(None, screen)


pilot_cursor = PilotCursorOverlay()

__all__ = [
    "BOX_SIZE",
    "LINGER_SECONDS",
    "PilotCursorOverlay",
    "PilotCursorState",
    "pilot_cursor",
]
