"""
Jarvis OS — Always-On System Tray & Floating Status Orb.

Lightweight Windows desktop companion providing:
- System tray icon with live color state (idle, hearing, thinking, speaking, error, paused)
- Always-on-top draggable transparent floating orb widget
- Right-click context menu:
  - Launch Jarvis HUD (loopback-first http://127.0.0.1:8000)
  - Toggle Floating Orb visibility
  - Toggle Listening mode
  - Toggle Private / Offline Voice mode
  - Select Microphone and TTS Voice
  - Quit Tray

Degrades gracefully when optional UI packages (``pystray``, ``Pillow``, ``tkinter``)
or audio backends are unavailable (e.g., headless CI or non-Windows servers).
"""

from __future__ import annotations

import json
import os
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

VALID_ORB_STATES: frozenset[str] = frozenset(
    {"idle", "hearing", "thinking", "speaking", "error", "paused", "starting"}
)

STATE_COLORS: dict[str, tuple[int, int, int]] = {
    "idle": (0, 195, 255),       # Arc-reactor cyan
    "hearing": (56, 239, 125),   # Bright emerald-cyan
    "thinking": (255, 179, 44),  # Warm amber
    "speaking": (99, 102, 241),  # Electric indigo
    "error": (239, 68, 68),      # Alert crimson
    "paused": (110, 118, 129),   # Muted slate
    "starting": (110, 118, 129),
}

STATE_ALPHA: dict[str, float] = {
    "idle": 0.88,
    "hearing": 1.0,
    "thinking": 1.0,
    "speaking": 1.0,
    "error": 0.95,
    "paused": 0.55,
    "starting": 0.65,
}

STATE_TIPS: dict[str, str] = {
    "idle": 'Jarvis: idle (say "Jarvis")',
    "hearing": "Jarvis: listening...",
    "thinking": "Jarvis: thinking...",
    "speaking": "Jarvis: speaking...",
    "error": "Jarvis: voice error",
    "paused": "Jarvis: listening paused",
    "starting": "Jarvis: starting up...",
}

DEFAULT_VOICES: tuple[str, ...] = (
    "offline (pyttsx3)",
    "en-US-GuyNeural",
    "en-GB-RyanNeural",
    "en-US-AriaNeural",
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "listening": True,
    "private_voice": False,
    "mic": "",
    "voice": "en-US-GuyNeural",
    "widget": True,
    "widget_pos": None,
}


def get_settings_path() -> Path:
    configured = os.environ.get("JARVIS_TRAY_SETTINGS", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".jarvis" / "tray_orb.json"


def load_tray_settings(path: Path | None = None) -> dict[str, Any]:
    target = path or get_settings_path()
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            return {**DEFAULT_SETTINGS, **loaded}
    except (OSError, ValueError):
        pass
    return dict(DEFAULT_SETTINGS)


def save_tray_settings(settings: dict[str, Any], path: Path | None = None) -> None:
    target = path or get_settings_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError as exc:
        logger.warning("tray_orb.save_settings_failed", error=str(exc))


def get_api_base() -> str:
    return os.environ.get("JARVIS_API_URL", "http://127.0.0.1:8000").rstrip("/")


def get_hud_url() -> str:
    return os.environ.get("JARVIS_HUD_URL", f"{get_api_base()}/").strip()


def report_presence(state: str, *, api_base: str | None = None) -> None:
    """Publish tray orb voice state to the local Jarvis presence endpoint (best-effort)."""
    normalized = state if state in VALID_ORB_STATES else "idle"
    url = f"{(api_base or get_api_base()).rstrip('/')}/api/presence"

    def _post() -> None:
        try:
            import httpx

            headers: dict[str, str] = {}
            api_key = os.environ.get("JARVIS_SECRET_KEY", "").strip()
            if api_key:
                headers["X-API-Key"] = api_key
            httpx.post(url, json={"state": normalized}, headers=headers, timeout=2.0)
        except Exception:
            pass

    threading.Thread(target=_post, daemon=True, name="jarvis-presence").start()


def render_orb_icon(state: str, size: int = 64) -> Any:
    """Render a glowing concentric Jarvis orb RGBA image via Pillow."""
    from PIL import Image, ImageDraw

    rgb = STATE_COLORS.get(state, STATE_COLORS["idle"])
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer glow halo
    pad_outer = max(2, size // 16)
    draw.ellipse(
        (pad_outer, pad_outer, size - pad_outer, size - pad_outer),
        fill=(*rgb, 48),
        outline=(*rgb, 220),
        width=max(2, size // 14),
    )
    # Mid ring
    pad_mid = max(6, size // 5)
    draw.ellipse(
        (pad_mid, pad_mid, size - pad_mid, size - pad_mid),
        outline=(*rgb, 180),
        width=max(1, size // 22),
    )
    # Inner bright core
    pad_core = max(10, size // 3)
    draw.ellipse(
        (pad_core, pad_core, size - pad_core, size - pad_core),
        fill=(*rgb, 255),
    )
    return img


def list_microphones() -> list[str]:
    """Return available local audio input device names without raising."""
    try:
        from jarvis.voice.assistant import list_audio_devices

        info = list_audio_devices()
        if not info.get("available"):
            return []
        return [str(d["name"]) for d in info.get("inputs", []) if d.get("name")]
    except Exception:
        return []


class FloatingOrbWidget:
    """Always-on-top transparent Tkinter floating orb window."""

    TRANSPARENT_KEY = "#010203"

    def __init__(self, app: JarvisTrayOrb) -> None:
        import tkinter as tk

        self.app = app
        self.size = 88
        self.label_h = 24
        self.root = tk.Tk()
        self.root.withdraw()
        self.win = tk.Toplevel(self.root)
        self.win.overrideredirect(True)
        self.win.attributes(
            "-topmost",
            True,
            "-transparentcolor",
            self.TRANSPARENT_KEY,
            "-alpha",
            STATE_ALPHA["idle"],
        )
        self.win.configure(bg=self.TRANSPARENT_KEY)

        self.canvas = tk.Canvas(
            self.win,
            width=self.size,
            height=self.size + self.label_h,
            bg=self.TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self._img_item = self.canvas.create_image(0, 0, anchor="nw")
        ty = self.size + self.label_h // 2
        self.canvas.create_text(
            self.size // 2 + 1,
            ty + 1,
            text="JARVIS",
            fill="#021018",
            font=("Segoe UI", 10, "bold"),
        )
        self.canvas.create_text(
            self.size // 2,
            ty,
            text="JARVIS",
            fill="#38e8ff",
            font=("Segoe UI", 10, "bold"),
        )

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        pos = app.settings.get("widget_pos")
        if isinstance(pos, list) and len(pos) == 2:
            x, y = int(pos[0]), int(pos[1])
        else:
            x, y = sw - self.size - 28, sh - self.size - 96
        self.win.geometry(f"{self.size}x{self.size + self.label_h}+{x}+{y}")

        self._photo_cache: dict[str, Any] = {}
        self._press: list[Any] | None = None
        self._shown: bool | None = None

        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Open Jarvis HUD", command=app.launch_hud)
        self.menu.add_command(label="Toggle Listening", command=app.toggle_listening)
        self.menu.add_command(label="Toggle Private Voice", command=app.toggle_private_voice)
        self.menu.add_command(label="Hide Floating Orb", command=app.toggle_widget)
        self.menu.add_separator()
        self.menu.add_command(label="Quit Jarvis Tray", command=app.stop)

        self.canvas.bind("<ButtonPress-1>", self._on_down)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_up)
        self.canvas.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self._tick()

    def _on_down(self, event: Any) -> None:
        self._press = [event.x_root, event.y_root, self.win.winfo_x(), self.win.winfo_y(), False]

    def _on_drag(self, event: Any) -> None:
        if not self._press:
            return
        x0, y0, wx, wy, moved = self._press
        dx, dy = event.x_root - x0, event.y_root - y0
        if moved or abs(dx) + abs(dy) > 4:
            self._press[4] = True
            self.win.geometry(f"+{wx + dx}+{wy + dy}")

    def _on_up(self, _event: Any) -> None:
        if self._press and self._press[4]:
            self.app.settings["widget_pos"] = [self.win.winfo_x(), self.win.winfo_y()]
            self.app.persist_settings()
        else:
            self.app.launch_hud()
        self._press = None

    def _tick(self) -> None:
        if self.app.stopped:
            self.root.destroy()
            return
        visible = bool(self.app.settings.get("widget", True))
        if visible != self._shown:
            (self.win.deiconify if visible else self.win.withdraw)()
            self._shown = visible
        if visible:
            state = self.app.state
            self.win.attributes("-topmost", True, "-alpha", STATE_ALPHA.get(state, 0.9))
            if state not in self._photo_cache:
                from PIL import ImageTk

                self._photo_cache[state] = ImageTk.PhotoImage(render_orb_icon(state, self.size))
            self.canvas.itemconfigure(self._img_item, image=self._photo_cache[state])
        self.root.after(120, self._tick)

    def run(self) -> None:
        self.root.mainloop()


class JarvisTrayOrb:
    """Controller for the Jarvis system tray icon and floating status orb."""

    def __init__(
        self,
        *,
        settings_path: Path | None = None,
        on_state_change: Callable[[str], None] | None = None,
        hud_url: str | None = None,
        api_base: str | None = None,
    ) -> None:
        self._settings_path = settings_path
        self.settings = load_tray_settings(settings_path)
        self._on_state_change = on_state_change
        self._hud_url = hud_url or get_hud_url()
        self._api_base = api_base or get_api_base()
        self.state: str = "idle" if self.settings.get("listening", True) else "paused"
        self.stopped = False
        self._icon: Any = None

    def persist_settings(self) -> None:
        save_tray_settings(self.settings, self._settings_path)

    def set_state(self, state: str, *, publish: bool = True) -> str:
        """Update orb state (idle | hearing | thinking | speaking | error | paused)."""
        if state not in VALID_ORB_STATES:
            raise ValueError(f"Unsupported orb state: {state}")
        if state == self.state:
            return self.state
        self.state = state
        if publish:
            report_presence(state, api_base=self._api_base)
        if self._icon is not None:
            try:
                self._icon.icon = render_orb_icon(state, 64)
                self._icon.title = STATE_TIPS.get(state, "Jarvis")
            except Exception as exc:
                logger.warning("tray_orb.icon_update_failed", error=str(exc))
        if self._on_state_change:
            self._on_state_change(state)
        return self.state

    def toggle_listening(self) -> bool:
        self.settings["listening"] = not bool(self.settings.get("listening", True))
        self.persist_settings()
        self.set_state("idle" if self.settings["listening"] else "paused")
        return bool(self.settings["listening"])

    def toggle_private_voice(self) -> bool:
        self.settings["private_voice"] = not bool(self.settings.get("private_voice", False))
        if self.settings["private_voice"]:
            os.environ["TTS_PROVIDER"] = "pyttsx3"
            os.environ["STT_PROVIDER"] = "offline"
        self.persist_settings()
        return bool(self.settings["private_voice"])

    def toggle_widget(self) -> bool:
        self.settings["widget"] = not bool(self.settings.get("widget", True))
        self.persist_settings()
        return bool(self.settings["widget"])

    def select_mic(self, name: str) -> str:
        self.settings["mic"] = name
        self.persist_settings()
        return name

    def select_voice(self, voice: str) -> str:
        self.settings["voice"] = voice
        self.settings["private_voice"] = voice.startswith("offline")
        self.persist_settings()
        return voice

    def launch_hud(self) -> bool:
        try:
            webbrowser.open(self._hud_url)
            return True
        except Exception as exc:
            logger.warning("tray_orb.launch_hud_failed", error=str(exc))
            return False

    def build_menu_spec(self) -> list[dict[str, Any]]:
        """Declarative menu descriptor (testable without GUI / pystray)."""
        mics = list_microphones()
        return [
            {"id": "launch_hud", "label": "Open Jarvis HUD", "default": True},
            {
                "id": "toggle_widget",
                "label": "Floating Orb",
                "checked": bool(self.settings.get("widget", True)),
            },
            {
                "id": "toggle_listening",
                "label": 'Listening ("Jarvis")',
                "checked": bool(self.settings.get("listening", True)),
            },
            {
                "id": "toggle_private_voice",
                "label": "Private / Offline Voice",
                "checked": bool(self.settings.get("private_voice", False)),
            },
            {
                "id": "microphone",
                "label": "Microphone",
                "items": mics or ["System Default"],
                "selected": self.settings.get("mic", ""),
            },
            {
                "id": "voice",
                "label": "Voice",
                "items": list(DEFAULT_VOICES),
                "selected": self.settings.get("voice", DEFAULT_VOICES[1]),
            },
            {"id": "quit", "label": "Quit Jarvis Tray"},
        ]

    def _build_pystray_menu(self) -> Any:
        import pystray
        from pystray import MenuItem as Item

        mics = list_microphones() or ["System Default"]
        mic_items = [
            Item(
                name,
                lambda _icon, _item, n=name: self.select_mic("" if n == "System Default" else n),
                checked=lambda _item, n=name: (
                    self.settings.get("mic", "") == ("" if n == "System Default" else n)
                ),
                radio=True,
            )
            for name in mics
        ]
        voice_items = [
            Item(
                v,
                lambda _icon, _item, voice_name=v: self.select_voice(voice_name),
                checked=lambda _item, voice_name=v: self.settings.get("voice") == voice_name,
                radio=True,
            )
            for v in DEFAULT_VOICES
        ]
        return pystray.Menu(
            Item("Open Jarvis HUD", lambda *_: self.launch_hud(), default=True),
            Item(
                "Floating Orb",
                lambda *_: self.toggle_widget(),
                checked=lambda _item: bool(self.settings.get("widget", True)),
            ),
            Item(
                'Listening ("Jarvis")',
                lambda *_: self.toggle_listening(),
                checked=lambda _item: bool(self.settings.get("listening", True)),
            ),
            Item(
                "Private / Offline Voice",
                lambda *_: self.toggle_private_voice(),
                checked=lambda _item: bool(self.settings.get("private_voice", False)),
            ),
            Item("Microphone", pystray.Menu(*mic_items)),
            Item("Voice", pystray.Menu(*voice_items)),
            pystray.Menu.SEPARATOR,
            Item("Quit Jarvis Tray", lambda *_: self.stop()),
        )

    def stop(self) -> None:
        self.stopped = True
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass

    def run(self, *, show_widget: bool = True) -> bool:
        """Start tray icon and floating orb. Returns False if GUI dependencies are absent."""
        try:
            import pystray
        except ImportError:
            logger.warning("tray_orb.pystray_unavailable")
            return False

        try:
            icon_img = render_orb_icon(self.state, 64)
        except ImportError:
            logger.warning("tray_orb.pillow_unavailable")
            return False

        self._icon = pystray.Icon(
            "jarvis",
            icon_img,
            STATE_TIPS.get(self.state, "Jarvis"),
            self._build_pystray_menu(),
        )
        if show_widget:
            try:
                self._icon.run_detached()
                FloatingOrbWidget(self).run()
                return True
            except Exception as exc:
                logger.warning("tray_orb.widget_unavailable", error=str(exc))
                self._icon.run()
                return True
        self._icon.run()
        return True


def main() -> None:
    app = JarvisTrayOrb()
    if not app.run():
        logger.error("tray_orb.cannot_start_missing_gui_deps")


__all__ = [
    "DEFAULT_SETTINGS",
    "DEFAULT_VOICES",
    "FloatingOrbWidget",
    "JarvisTrayOrb",
    "STATE_ALPHA",
    "STATE_COLORS",
    "STATE_TIPS",
    "VALID_ORB_STATES",
    "get_api_base",
    "get_hud_url",
    "get_settings_path",
    "list_microphones",
    "load_tray_settings",
    "main",
    "render_orb_icon",
    "report_presence",
    "save_tray_settings",
]
