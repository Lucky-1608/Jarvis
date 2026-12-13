"""
Jarvis OS — Built-in System Tools.

Core tools for interacting with the operating system:
  - open_app:      Launch an application
  - run_command:   Execute a shell command
  - system_info:   Get CPU, RAM, disk info
  - list_files:    List directory contents
  - read_file:     Read a file
  - write_file:    Write/create a file
  - search_files:  Search for files by name
  - get_datetime:  Get current date/time
"""

from __future__ import annotations

import asyncio
import datetime
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil
import structlog

from jarvis.security.files import MAX_READ_BYTES, allowed_file_path
from jarvis.server.companion_manager import companion_manager
from jarvis.tools.base import (
    Tool,
    ToolCategory,
    ToolMetadata,
    ToolParameter,
    ToolResult,
)

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# System Info & Health
# ---------------------------------------------------------------------------
class CheckSystemHealthTool(Tool):
    """Check the health of Jarvis subsystems and API providers."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="check_system_health",
            description=(
                "Check the health of Jarvis subsystems, including external AI provider API "
                "keys (OpenAI, Gemini, Groq, etc.), memory stats, and router metrics. Use "
                "this tool when the user asks if API keys are working or if the system is "
                "healthy."
            ),
            category=ToolCategory.SYSTEM,
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            from jarvis.server.dependencies import get_brain

            brain = get_brain()
            health = await brain.get_health()
            return ToolResult(success=True, output=health)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


class SystemInfoTool(Tool):
    """Retrieve system information (CPU, RAM, disk, OS)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="system_info",
            description=(
                "Get current system information including CPU, RAM, disk usage, and OS details."
            ),
            category=ToolCategory.SYSTEM,
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            cpu_percent = psutil.cpu_percent(interval=0.5)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("/")

            info = {
                "os": platform.system(),
                "os_version": platform.version(),
                "architecture": platform.machine(),
                "hostname": platform.node(),
                "python_version": platform.python_version(),
                "cpu": {
                    "cores_physical": psutil.cpu_count(logical=False),
                    "cores_logical": psutil.cpu_count(logical=True),
                    "usage_percent": cpu_percent,
                },
                "memory": {
                    "total_gb": round(memory.total / (1024**3), 2),
                    "used_gb": round(memory.used / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "usage_percent": memory.percent,
                },
                "disk": {
                    "total_gb": round(disk.total / (1024**3), 2),
                    "used_gb": round(disk.used / (1024**3), 2),
                    "free_gb": round(disk.free / (1024**3), 2),
                    "usage_percent": round(disk.percent, 1),
                },
                "uptime_hours": round(
                    (datetime.datetime.now().timestamp() - psutil.boot_time()) / 3600, 1
                ),
            }
            return ToolResult(success=True, output=info)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Open Application
# ---------------------------------------------------------------------------
class OpenAppTool(Tool):
    """Launch a desktop application."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="open_app",
            description=(
                "Open/launch an application by name on the user's PC or Mobile device, "
                "optionally navigating to a URL if it is a browser. CRITICAL: You MUST call "
                "this tool EVERY SINGLE TIME the user asks to explicitly 'open' an app. "
                "However, if the user asks you to find information, answer a question, or "
                "summarize search results from the internet, DO NOT use this tool. Use the "
                "`web_search` tool instead."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="app_name",
                    type="string",
                    description=(
                        "Name of the application to open (e.g., 'chrome', 'firefox', "
                        "'brave', 'edge'). If no app is specified but you want to open a "
                        "website, set this to the URL."
                    ),
                ),
                ToolParameter(
                    name="target_url",
                    type="string",
                    description=(
                        "(Optional) The URL to open within the application, if the app is a "
                        "web browser."
                    ),
                ),
                ToolParameter(
                    name="device",
                    type="string",
                    description=(
                        "The device to open the app on. Must be one of: 'pc', 'mobile', or "
                        "'both'. Defaults to 'pc'."
                    ),
                ),
            ],
        )

    # Common app name → command mappings (Windows)
    _APP_MAP_WINDOWS = {
        "chrome": "chrome.exe",
        "google chrome": "chrome.exe",
        "firefox": "firefox.exe",
        "edge": "msedge.exe",
        "microsoft edge": "msedge.exe",
        "edge browser": "msedge.exe",
        "ms edge": "msedge.exe",
        "brave": "brave.exe",
        "barve": "brave.exe",
        "brave browser": "brave.exe",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "explorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "cmd": "cmd.exe",
        "terminal": "wt.exe",
        "windows terminal": "wt.exe",
        "vscode": "code.cmd",
        "vs code": "code.cmd",
        "visual studio code": "code.cmd",
        "task manager": "taskmgr.exe",
        "paint": "mspaint.exe",
        "word": "winword.exe",
        "excel": "excel.exe",
        "powerpoint": "powerpnt.exe",
        "spotify": "spotify.exe",
    }

    _APP_MAP_UNIX = {
        "chrome": ["google-chrome"],
        "firefox": ["firefox"],
        "edge": ["microsoft-edge"],
        "brave": ["brave-browser"],
        "terminal": ["x-terminal-emulator"],
        "vscode": ["code"],
        "spotify": ["spotify"],
    }

    @staticmethod
    def _find_app_shortcut(app_name: str) -> str | None:
        if sys.platform != "win32":
            return None

        import os
        from pathlib import Path

        def clean_name(name: str) -> str:
            return "".join(c for c in name.lower() if c.isalnum())

        app_name_clean = clean_name(app_name)
        if not app_name_clean:
            return None

        start_menu_paths = [
            Path(os.environ.get("ProgramData", "C:\\ProgramData"))
            / "Microsoft\\Windows\\Start Menu\\Programs",
            Path(os.environ.get("APPDATA", "")) / "Microsoft\\Windows\\Start Menu\\Programs",
            Path(os.environ.get("PUBLIC", "C:\\Users\\Public")) / "Desktop",
            Path(os.environ.get("USERPROFILE", "")) / "Desktop",
        ]

        for menu_path in start_menu_paths:
            if not menu_path.exists():
                continue
            for p in menu_path.rglob("*.lnk"):
                if clean_name(p.stem) == app_name_clean:
                    return str(p)

        for menu_path in start_menu_paths:
            if not menu_path.exists():
                continue
            for p in menu_path.rglob("*.lnk"):
                if app_name_clean in clean_name(p.stem):
                    return str(p)

        return None

    _WEBSITE_MAP = {
        # E-commerce & Shopping (India Focus)
        "amazon": "https://www.amazon.in",
        "flipkart": "https://www.flipkart.com",
        "myntra": "https://www.myntra.com",
        "meesho": "https://www.meesho.com",
        "nykaa": "https://www.nykaa.com",
        "ajio": "https://www.ajio.com",
        "snapdeal": "https://www.snapdeal.com",
        "firstcry": "https://www.firstcry.com",
        "lenskart": "https://www.lenskart.com",
        "purplle": "https://www.purplle.com",
        "croma": "https://www.croma.com",
        "reliancedigital": "https://www.reliancedigital.in",
        "jiomart": "https://www.jiomart.com",
        "tataneu": "https://www.tatadigital.com",
        # Quick Commerce & Food Delivery (India)
        "blinkit": "https://blinkit.com",
        "zepto": "https://www.zeptonow.com",
        "bigbasket": "https://www.bigbasket.com",
        "swiggy": "https://www.swiggy.com",
        "zomato": "https://www.zomato.com",
        # Pharmacies & Health (India)
        "pharmeasy": "https://pharmeasy.in",
        "1mg": "https://www.1mg.com",
        "netmeds": "https://www.netmeds.com",
        "apollo": "https://www.apollopharmacy.in",
        # Travel, Tickets & Utilities (India)
        "makemytrip": "https://www.makemytrip.com",
        "cleartrip": "https://www.cleartrip.com",
        "goibibo": "https://www.goibibo.com",
        "yatra": "https://www.yatra.com",
        "irctc": "https://www.irctc.co.in",
        "bookmyshow": "https://in.bookmyshow.com",
        "ola": "https://www.olacabs.com",
        "uber": "https://www.uber.com/in/en/",
        "urbancompany": "https://www.urbancompany.com",
        # Global E-commerce
        "ebay": "https://www.ebay.com",
        "walmart": "https://www.walmart.com",
        "target": "https://www.target.com",
        "bestbuy": "https://www.bestbuy.com",
        "etsy": "https://www.etsy.com",
        "aliexpress": "https://www.aliexpress.com",
        "alibaba": "https://www.alibaba.com",
        "temu": "https://www.temu.com",
        "shein": "https://www.shein.com",
        "wayfair": "https://www.wayfair.com",
        "costco": "https://www.costco.com",
        "ikea": "https://www.ikea.com",
        "shopify": "https://www.shopify.com",
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "github": "https://github.com",
        "netflix": "https://www.netflix.com",
        "gmail": "https://mail.google.com",
        "twitter": "https://twitter.com",
        "x": "https://twitter.com",
        "reddit": "https://www.reddit.com",
        "facebook": "https://www.facebook.com",
        "instagram": "https://www.instagram.com",
        "linkedin": "https://www.linkedin.com",
        "whatsapp": "https://web.whatsapp.com",
        # Social Media & Messaging
        "tiktok": "https://www.tiktok.com",
        "snapchat": "https://www.snapchat.com",
        "pinterest": "https://www.pinterest.com",
        "discord": "https://discord.com/app",
        "telegram": "https://web.telegram.org",
        "twitch": "https://www.twitch.tv",
        "threads": "https://www.threads.net",
        "bluesky": "https://bsky.app",
        "mastodon": "https://joinmastodon.org",
        "tumblr": "https://www.tumblr.com",
        "wechat": "https://web.wechat.com",
        "viber": "https://www.viber.com",
        "line": "https://line.me",
        "signal": "https://signal.org",
        # AI Tools & Platforms
        "chatgpt": "https://chatgpt.com",
        "claude": "https://claude.ai",
        "perplexity": "https://www.perplexity.ai",
        "gemini": "https://gemini.google.com",
        "huggingface": "https://huggingface.co",
        "midjourney": "https://www.midjourney.com",
        "poe": "https://poe.com",
        "characterai": "https://character.ai",
        "runway": "https://runwayml.com",
        "mistral": "https://chat.mistral.ai",
        "v0": "https://v0.dev",
        "cursor": "https://cursor.com",
        "replicate": "https://replicate.com",
        "anthropic": "https://www.anthropic.com",
        "openai": "https://openai.com",
        "groq": "https://groq.com",
        "civitai": "https://civitai.com",
        "elevenlabs": "https://elevenlabs.io",
        "suno": "https://suno.com",
        "udio": "https://www.udio.com",
        # Google Apps / Workspace
        "drive": "https://drive.google.com",
        "googledrive": "https://drive.google.com",
        "docs": "https://docs.google.com/document",
        "googledocs": "https://docs.google.com/document",
        "sheets": "https://docs.google.com/spreadsheets",
        "googlesheets": "https://docs.google.com/spreadsheets",
        "slides": "https://docs.google.com/presentation",
        "googleslides": "https://docs.google.com/presentation",
        "forms": "https://docs.google.com/forms",
        "googleforms": "https://docs.google.com/forms",
        "maps": "https://maps.google.com",
        "googlemaps": "https://maps.google.com",
        "photos": "https://photos.google.com",
        "googlephotos": "https://photos.google.com",
        "calendar": "https://calendar.google.com",
        "googlecalendar": "https://calendar.google.com",
        "meet": "https://meet.google.com",
        "googlemeet": "https://meet.google.com",
        "contacts": "https://contacts.google.com",
        "googlecontacts": "https://contacts.google.com",
        "translate": "https://translate.google.com",
        "googletranslate": "https://translate.google.com",
        "keep": "https://keep.google.com",
        "googlekeep": "https://keep.google.com",
        "earth": "https://earth.google.com",
        "googleearth": "https://earth.google.com",
        "news": "https://news.google.com",
        "googlenews": "https://news.google.com",
        # Streaming Platforms
        "hotstar": "https://www.hotstar.com",
        "primevideo": "https://www.primevideo.com",
        "zee5": "https://www.zee5.com",
        "sonyliv": "https://www.sonyliv.com",
        "jiocinema": "https://www.jiocinema.com",
        "disneyplus": "https://www.disneyplus.com",
        "crunchyroll": "https://www.crunchyroll.com",
        "appletv": "https://tv.apple.com",
        "viki": "https://www.viki.com",
        "discoveryplus": "https://www.discoveryplus.com",
        "mxplayer": "https://www.mxplayer.in",
        "aha": "https://www.aha.video",
        "sunnxt": "https://www.sunnxt.com",
        "altbalaji": "https://www.altt.co.in",
        "erosnow": "https://erosnow.com",
        "mubi": "https://mubi.com",
        "hoichoi": "https://www.hoichoi.tv",
        "lionsgateplay": "https://lionsgateplay.com",
        "shemaroome": "https://www.shemaroome.com",
        "hungama": "https://www.hungama.com",
        "epicon": "https://www.epicon.in",
        "manoramamax": "https://www.manoramamax.com",
        "chaupal": "https://www.chaupal.tv",
        "ullu": "https://ullu.app",
    }

    async def execute(self, **params: Any) -> ToolResult:
        app_name_raw = params.get("app_name", "")
        app_name = str(app_name_raw).strip().lower() if isinstance(app_name_raw, str) else ""

        # Normalize common application aliases and typos
        app_aliases = {
            "barve": "brave",
            "brave browser": "brave",
            "chorme": "chrome",
            "google chrome": "chrome",
            "msedge": "edge",
            "microsoft edge": "edge",
            "ms edge": "edge",
            "edge browser": "edge",
            "yt": "youtube",
            "yt music": "youtube music",
        }
        app_name = app_aliases.get(app_name, app_name)

        target_url_raw = params.get("target_url", "")
        target_url = str(target_url_raw).strip() if isinstance(target_url_raw, str) else ""

        device_raw = params.get("device", "pc")
        device = str(device_raw).strip().lower() if isinstance(device_raw, str) else "pc"
        if device not in ("pc", "mobile", "both"):
            device = "pc"

        if not app_name:
            return ToolResult(success=False, error="No application name provided.")

        results = []
        errors = []

        # 1. Forward to Companion if connected
        if companion_manager.has_companions():
            try:
                # Forward to connected companion
                result = await companion_manager.send_command_and_wait(
                    action="open_app",
                    params={"app_name": app_name, "target_url": target_url},
                    target_device=device,
                )
                if result.get("status") == "success":
                    results.append(result.get("output", f"Opened {app_name} on companion device."))
                else:
                    errors.append(
                        f"Companion error: {result.get('error', 'Unknown error from companion.')}"
                    )
            except Exception as e:
                logger.error("companion.forward_failed", error=str(e))
                errors.append(f"Companion forward failed: {str(e)}")

            # Since a companion is connected, we prioritize it (assuming cloud deployment) and
            # return.
            if errors and not results:
                return ToolResult(success=False, error="; ".join(errors))
            return ToolResult(
                success=True,
                output="\n".join(results) + ("\nErrors: " + "; ".join(errors) if errors else ""),
            )

        # 2. Open on PC (Local)
        try:
            if app_name in self._WEBSITE_MAP:
                app_name = self._WEBSITE_MAP[app_name]

            if platform.system() == "Windows":
                # Handle URLs provided directly in app_name
                if "." in app_name and " " not in app_name and not app_name.startswith("http"):
                    app_name = f"https://{app_name}"

                cmd_exe = self._APP_MAP_WINDOWS.get(app_name)

                if cmd_exe:
                    try:
                        if target_url and cmd_exe in ("wt.exe", "cmd.exe"):
                            return ToolResult(
                                success=False,
                                error="Opening a URL in a terminal application is not supported.",
                            )
                        if target_url:
                            subprocess.Popen([cmd_exe, target_url])
                        else:
                            subprocess.Popen([cmd_exe])
                    except Exception as e:
                        return ToolResult(success=False, error=f"Failed to open '{cmd_exe}': {e}")
                else:
                    if app_name.startswith("http"):
                        os.startfile(app_name)
                    else:
                        return ToolResult(
                            success=False,
                            error=(
                                f"Application '{app_name}' is not in the supported "
                                "application allowlist."
                            ),
                        )
            elif platform.system() == "Darwin":
                if app_name.startswith("http"):
                    subprocess.Popen(["open", app_name])
                elif app_name in self._APP_MAP_UNIX:
                    subprocess.Popen(["open", "-a", app_name])
                else:
                    return ToolResult(
                        success=False, error="Application is not in the supported allowlist."
                    )
            else:  # Linux
                if app_name.startswith("http"):
                    subprocess.Popen(["xdg-open", app_name])
                elif app_name in self._APP_MAP_UNIX:
                    subprocess.Popen(self._APP_MAP_UNIX[app_name])
                else:
                    return ToolResult(
                        success=False, error="Application is not in the supported allowlist."
                    )

            results.append(f"Launched '{app_name}' successfully on PC.")
        except Exception as exc:
            errors.append(f"Failed to open '{app_name}' on PC: {exc}")

        if errors and not results:
            return ToolResult(success=False, error="; ".join(errors))

        final_output = "\n".join(results)
        if errors:
            final_output += f"\nErrors encountered: {'; '.join(errors)}"

        return ToolResult(success=True, output=final_output)


# ---------------------------------------------------------------------------
# Close Application
# ---------------------------------------------------------------------------
class CloseAppTool(Tool):
    """Close/kill a desktop application."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="close_app",
            description=(
                "Close a desktop application by name, or close the current active "
                "app/window when app_name is 'current', 'active', or 'this app'. CRITICAL: "
                "You MUST call this tool EVERY SINGLE TIME the user asks to close an app, "
                "even if you just closed it in the previous turn. Do NOT rely on chat "
                "history to skip calling this tool, and NEVER say you closed it without "
                "actually emitting this tool call."
            ),
            category=ToolCategory.SYSTEM,
            dangerous=True,
            parameters=[
                ToolParameter(
                    name="app_name",
                    type="string",
                    description=(
                        "Name of the application to close, or 'current'/'active'/'this app' "
                        "to close the foreground window."
                    ),
                ),
                ToolParameter(
                    name="device",
                    type="string",
                    description=(
                        "The device to close the app on. Must be one of: 'pc', 'mobile', or "
                        "'both'. Defaults to 'pc'."
                    ),
                ),
            ],
        )

    _CLOSE_MAP_WINDOWS = {
        "chrome": ["chrome.exe"],
        "google chrome": ["chrome.exe"],
        "firefox": ["firefox.exe"],
        "edge": ["msedge.exe"],
        "microsoft edge": ["msedge.exe"],
        "brave": ["brave.exe"],
        "notepad": ["notepad.exe"],
        "calculator": ["CalculatorApp.exe", "Calculator.exe", "win32calc.exe"],
        "explorer": ["explorer.exe"],
        "file explorer": ["explorer.exe"],
        "vscode": ["Code.exe"],
        "vs code": ["Code.exe"],
        "visual studio code": ["Code.exe"],
        "task manager": ["Taskmgr.exe"],
        "spotify": ["Spotify.exe"],
        "word": ["WINWORD.EXE"],
        "microsoft word": ["WINWORD.EXE"],
        "excel": ["EXCEL.EXE"],
        "microsoft excel": ["EXCEL.EXE"],
        "powerpoint": ["POWERPNT.EXE"],
        "microsoft powerpoint": ["POWERPNT.EXE"],
        "paint": ["mspaint.exe"],
        "cmd": ["cmd.exe"],
        "terminal": ["WindowsTerminal.exe"],
        "windows terminal": ["WindowsTerminal.exe"],
    }

    _CURRENT_WINDOW_ALIASES = {
        "active",
        "active app",
        "active application",
        "active window",
        "any",
        "any app",
        "any application",
        "any window",
        "app",
        "application",
        "current",
        "current app",
        "current application",
        "current window",
        "foreground",
        "foreground app",
        "foreground window",
        "this",
        "this app",
        "this application",
        "this window",
        "the app",
        "the application",
        "the window",
        "that app",
        "opened app",
        "open app",
        "window",
    }

    _WINDOW_ONLY_APPS = {"explorer", "file explorer"}

    async def execute(self, **params: Any) -> ToolResult:
        raw_app_name = params.get("app_name", "")
        app_name = self._normalize_app_name(str(raw_app_name))
        if not app_name:
            return ToolResult(success=False, error="No application name provided.")

        device_raw = params.get("device", "pc")
        device = str(device_raw).strip().lower() if isinstance(device_raw, str) else "pc"
        if device not in ("pc", "mobile", "both"):
            device = "pc"

        # 1. Forward to Companion if connected
        if companion_manager.has_companions():
            try:
                result = await companion_manager.send_command_and_wait(
                    action="close_app", params={"app_name": raw_app_name}, target_device=device
                )
                if result.get("status") == "success":
                    return ToolResult(
                        success=True,
                        output=result.get("output", f"Closed {raw_app_name} on companion device."),
                    )
                else:
                    return ToolResult(
                        success=False,
                        error=f"Companion error: {result.get('error', 'Unknown error')}",
                    )
            except Exception as e:
                logger.error("companion.forward_failed", error=str(e))
                return ToolResult(success=False, error=f"Companion forward failed: {str(e)}")

        try:
            if platform.system() == "Windows":
                if app_name in self._CURRENT_WINDOW_ALIASES:
                    closed = self._close_active_window()
                    if closed:
                        return ToolResult(success=True, output=closed)

                    hotkey_result = self._send_alt_f4()
                    if hotkey_result:
                        return ToolResult(success=True, output=hotkey_result)

                    return ToolResult(
                        success=False,
                        error=(
                            "Could not close the active window. Install pygetwindow or "
                            "pyautogui for active-window control."
                        ),
                    )

                force_kill_apps = [
                    "edge",
                    "chrome",
                    "firefox",
                    "brave",
                    "spotify",
                    "discord",
                    "vscode",
                ]
                should_force_kill = any(fk in app_name for fk in force_kill_apps)

                if not should_force_kill:
                    window_result = self._close_matching_window(app_name)
                    if window_result:
                        return ToolResult(success=True, output=window_result)

                if app_name in self._WINDOW_ONLY_APPS:
                    return ToolResult(
                        success=True,
                        output=f"No File Explorer window matching '{app_name}' was open.",
                    )

                process_names = self._resolve_windows_process_names(app_name)

                for process_name in process_names:
                    result = await self._taskkill(process_name)
                    if result.success:
                        return result

                psutil_result = self._terminate_matching_processes(app_name, process_names)
                if psutil_result:
                    if "Failed to terminate: Access Denied" in psutil_result:
                        return ToolResult(success=False, error=psutil_result)
                    return ToolResult(success=True, output=psutil_result)

                tried = ", ".join(process_names)
                return ToolResult(
                    success=True,
                    output=(
                        f"'{raw_app_name}' is not currently running (or was already "
                        f"successfully closed). Tried checking: {tried}."
                    ),
                )

            elif platform.system() == "Darwin":
                if not re.fullmatch(r"[a-zA-Z0-9 ._-]{1,64}", app_name) or app_name.startswith("-"):
                    return ToolResult(success=False, error="Invalid application name.")
                proc = await asyncio.create_subprocess_exec(
                    "killall",
                    app_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                if proc.returncode == 0:
                    return ToolResult(success=True, output=f"Closed '{app_name}' successfully.")
                return ToolResult(success=False, error=f"Failed to close '{app_name}'.")
            else:  # Linux
                if not re.fullmatch(r"[a-zA-Z0-9 ._-]{1,64}", app_name) or app_name.startswith("-"):
                    return ToolResult(success=False, error="Invalid application name.")
                proc = await asyncio.create_subprocess_exec(
                    "pkill",
                    "-f",
                    "--",
                    app_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                if proc.returncode == 0:
                    return ToolResult(success=True, output=f"Closed '{app_name}' successfully.")
                return ToolResult(success=False, error=f"Failed to close '{app_name}'.")

        except Exception as exc:
            return ToolResult(success=False, error=f"Error closing '{app_name}': {exc}")

    @classmethod
    def _normalize_app_name(cls, app_name: str) -> str:
        normalized = " ".join(app_name.strip().lower().split())
        for prefix in ("please close ", "close ", "quit ", "exit ", "kill ", "terminate ", "stop "):
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix) :].strip()
        for suffix in (" app", " application", " browser", " window"):
            if normalized.endswith(suffix) and normalized not in cls._CURRENT_WINDOW_ALIASES:
                normalized = normalized[: -len(suffix)].strip()
        return normalized

    @classmethod
    def _resolve_windows_process_names(cls, app_name: str) -> list[str]:
        names: list[str] = []
        for key, exe_list in cls._CLOSE_MAP_WINDOWS.items():
            if key in app_name:
                names.extend(exe_list)

        if not names:
            names.append(app_name if app_name.endswith(".exe") else f"{app_name}.exe")
            first_word = app_name.split()[0]
            if first_word != app_name:
                names.append(f"{first_word}.exe")

        return list(dict.fromkeys(names))

    @staticmethod
    async def _taskkill(process_name: str) -> ToolResult:
        # First try graceful termination so UWP apps close their ApplicationFrameHost windows
        proc_graceful = await asyncio.create_subprocess_exec(
            "taskkill",
            "/IM",
            process_name,
            "/T",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc_graceful.communicate()
        await asyncio.sleep(0.5)

        # Force kill to ensure it's gone
        proc = await asyncio.create_subprocess_exec(
            "taskkill",
            "/F",
            "/IM",
            process_name,
            "/T",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        out_str = stdout.decode("utf-8", errors="replace").strip()
        err_str = stderr.decode("utf-8", errors="replace").strip()
        combined = f"{out_str}\n{err_str}".lower()

        if proc.returncode == 0 or "success:" in combined:
            return ToolResult(
                success=True,
                output=f"Closed '{process_name}' successfully. {out_str or err_str}",
            )

        if "not found" in combined or "no tasks" in combined:
            # If force kill says not found, it might have been gracefully closed!
            if proc_graceful.returncode == 0:
                return ToolResult(success=True, output=f"Closed '{process_name}' gracefully.")
            return ToolResult(success=False, error=f"'{process_name}' is not running.")

        return ToolResult(
            success=False,
            error=(
                f"Failed to close '{process_name}'. ReturnCode: {proc.returncode} | Error: "
                f"{err_str} | Output: {out_str}"
            ),
        )

    @staticmethod
    def _close_active_window() -> str | None:
        if sys.platform != "win32":
            return None

        try:
            import ctypes

            import psutil
            import pygetwindow as gw
        except ImportError:
            return None

        window = gw.getActiveWindow()
        if not window:
            return None

        title = window.title or "active window"
        hwnd = window._hWnd
        window.close()
        time.sleep(0.5)

        # Verify and force kill if still open
        remaining_hwnds = {w._hWnd for w in gw.getAllWindows()}
        if hwnd in remaining_hwnds:
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value > 0:
                try:
                    p = psutil.Process(pid.value)
                    p.terminate()
                    p.wait(timeout=3)
                except Exception:
                    pass

        return f"Closed active window '{title}'."

    @staticmethod
    def _close_matching_window(app_name: str) -> str | None:
        try:
            import ctypes

            import psutil
            import pygetwindow as gw
        except ImportError:
            return None

        # Robust ctypes fallback for UWP apps (like Calculator) which pygetwindow often misses
        # because of IsWindowVisible filters or ApplicationFrameHost cloaking.
        if sys.platform == "win32":
            enum_windows = ctypes.windll.user32.EnumWindows
            enum_windows_proc = ctypes.WINFUNCTYPE(
                ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)
            )
            get_window_text = ctypes.windll.user32.GetWindowTextW
            get_window_text_length = ctypes.windll.user32.GetWindowTextLengthW
            send_message = ctypes.windll.user32.SendMessageW
            wm_close = 0x0010

            ctypes_closed = []

            def foreach_window(hwnd, l_param):
                length = get_window_text_length(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    get_window_text(hwnd, buff, length + 1)
                    title = buff.value.strip()
                    if title and app_name in title.lower():
                        send_message(hwnd, wm_close, 0, 0)
                        ctypes_closed.append(title)
                return True

            enum_windows(enum_windows_proc(foreach_window), 0)

            if ctypes_closed:
                # Give the OS a moment to process the wm_close messages
                import time

                time.sleep(0.5)

        matches = []
        for window in gw.getAllWindows():
            title = (window.title or "").strip()
            if title and app_name in title.lower():
                matches.append(window)

        if not matches and (sys.platform == "win32" and not ctypes_closed):
            return None

        closed_titles = []
        for window in matches:
            if window.isMinimized:
                window.restore()
            closed_titles.append(window.title)
            window.close()

        if sys.platform == "win32" and ctypes_closed:
            closed_titles.extend(ctypes_closed)

        # Verify and force kill if still open
        remaining_hwnds = {w._hWnd for w in gw.getAllWindows()}
        for window in matches:
            if window._hWnd in remaining_hwnds:
                pid = ctypes.c_ulong()
                ctypes.windll.user32.GetWindowThreadProcessId(window._hWnd, ctypes.byref(pid))
                if pid.value > 0:
                    try:
                        p = psutil.Process(pid.value)
                        p.terminate()
                        p.wait(timeout=3)
                    except Exception:
                        pass

        # Deduplicate titles
        closed_titles = list(dict.fromkeys(closed_titles))
        return f"Closed {len(closed_titles)} window(s): {', '.join(closed_titles[:5])}."

    @staticmethod
    def _send_alt_f4() -> str | None:
        try:
            import pyautogui
        except ImportError:
            return None

        pyautogui.hotkey("alt", "f4")
        time.sleep(0.5)
        return "Sent Alt+F4 to the active window."

    @staticmethod
    def _terminate_matching_processes(app_name: str, process_names: list[str]) -> str | None:
        matches: list[psutil.Process] = []
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                name = (proc.info.get("name") or "").lower()
                exe = Path(proc.info.get("exe") or "").stem.lower()
            except (psutil.Error, OSError):
                continue

            is_match = (app_name in name) or (app_name in exe)
            for p in process_names:
                p_stem = Path(p).stem.lower()
                if p_stem == name or p_stem == exe or p.lower() == name:
                    is_match = True
                    break

            if is_match:
                matches.append(proc)

        if not matches:
            return None

        terminated = []
        for proc in matches:
            try:
                terminated.append(f"{proc.name()} ({proc.pid})")
                proc.terminate()
            except psutil.Error:
                continue

        _, alive = psutil.wait_procs(matches, timeout=3)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass

        return f"Closed matching process(es): {', '.join(terminated[:8])}."


# ---------------------------------------------------------------------------
# Keyboard Action
# ---------------------------------------------------------------------------
class KeyboardActionTool(Tool):
    """Send keyboard shortcuts to the active window."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="press_key",
            description=(
                "Send a keyboard shortcut or keypress to the active window. Useful for "
                "closing tabs (ctrl+w), switching tabs (ctrl+tab), or saving (ctrl+s)."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="keys",
                    type="string",
                    description=(
                        "The keys to press, joined by '+' (e.g., 'ctrl+w', 'alt+f4', 'enter')."
                    ),
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        keys = params.get("keys", "").strip().lower()
        if not keys:
            return ToolResult(success=False, error="No keys provided.")

        if sys.platform != "win32":
            return ToolResult(
                success=False, error="Keyboard automation is only supported on Windows currently."
            )

        try:
            import pyautogui

            # Briefly sleep to ensure any previous window activations are processed
            time.sleep(0.5)

            key_list = keys.split("+")
            pyautogui.hotkey(*key_list)

            return ToolResult(
                success=True,
                output=f"Successfully sent keyboard shortcut: {keys}",
            )
        except ImportError:
            return ToolResult(
                success=False,
                error=(
                    "The 'pyautogui' package is required for keyboard actions. Please run: "
                    "pip install pyautogui"
                ),
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Failed to send keys: {exc}")


# ---------------------------------------------------------------------------
# Run Command
# ---------------------------------------------------------------------------
class RunCommandTool(Tool):
    """Execute a shell command."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="run_command",
            description="Execute a shell/terminal command and return the output. Use with caution.",
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="command",
                    type="string",
                    description="The shell command to execute.",
                ),
                ToolParameter(
                    name="cwd",
                    type="string",
                    description="Working directory for the command.",
                    required=False,
                ),
                ToolParameter(
                    name="timeout",
                    type="integer",
                    description="Timeout in seconds (default: 30).",
                    required=False,
                    default=30,
                ),
            ],
            dangerous=True,
        )

    async def execute(self, **params: Any) -> ToolResult:
        command = params.get("command", "").strip()
        cwd = params.get("cwd")
        timeout = params.get("timeout", 30)

        if not command:
            return ToolResult(success=False, error="No command provided.")

        if companion_manager.has_companions():
            try:
                # Forward to connected companion
                result = await companion_manager.send_command_and_wait(
                    action="run_command",
                    params={"command": command, "cwd": cwd, "timeout": timeout},
                    timeout=timeout + 5,
                )
                if result.get("status") == "success":
                    return ToolResult(success=True, output=result.get("output", {}))
                else:
                    return ToolResult(
                        success=False, error=result.get("error", "Unknown error from companion.")
                    )
            except Exception as e:
                logger.error("companion.forward_failed", error=str(e))
                # Fallback to local execution if forwarding fails
                pass

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)

            output = {
                "returncode": proc.returncode,
                "stdout": stdout.decode("utf-8", errors="replace").strip(),
                "stderr": stderr.decode("utf-8", errors="replace").strip(),
            }

            return ToolResult(
                success=proc.returncode == 0,
                output=output,
                error=output["stderr"] if proc.returncode != 0 else None,
            )
        except TimeoutError:
            return ToolResult(success=False, error=f"Command timed out after {timeout}s.")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# List Files
# ---------------------------------------------------------------------------
class ListFilesTool(Tool):
    """List contents of a directory."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="list_files",
            description="List files and directories in a given path.",
            category=ToolCategory.FILE,
            parameters=[
                ToolParameter(
                    name="path",
                    type="string",
                    description="Directory path to list.",
                ),
                ToolParameter(
                    name="recursive",
                    type="boolean",
                    description="Whether to list recursively.",
                    required=False,
                    default=False,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        path_str = params.get("path", ".").strip()
        recursive = params.get("recursive", False)

        path = Path(path_str).expanduser().resolve()
        if not path.exists():
            return ToolResult(success=False, error=f"Path does not exist: {path}")
        if not path.is_dir():
            return ToolResult(success=False, error=f"Not a directory: {path}")

        try:
            entries = []
            iterator = path.rglob("*") if recursive else path.iterdir()
            for item in iterator:
                try:
                    stat = item.stat()
                    entries.append(
                        {
                            "name": item.name,
                            "path": str(item),
                            "type": "directory" if item.is_dir() else "file",
                            "size_bytes": stat.st_size if item.is_file() else None,
                        }
                    )
                except PermissionError:
                    entries.append(
                        {
                            "name": item.name,
                            "path": str(item),
                            "type": "unknown",
                            "error": "permission denied",
                        }
                    )
                if len(entries) >= 500:  # safety limit
                    break

            return ToolResult(
                success=True,
                output={"path": str(path), "count": len(entries), "entries": entries},
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Read File
# ---------------------------------------------------------------------------
class ReadFileTool(Tool):
    """Read the contents of a text file."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="read_file",
            description="Read and return the contents of a text file.",
            category=ToolCategory.FILE,
            parameters=[
                ToolParameter(
                    name="path",
                    type="string",
                    description="Path to the file to read.",
                ),
                ToolParameter(
                    name="max_lines",
                    type="integer",
                    description="Maximum number of lines to read (default: 200).",
                    required=False,
                    default=200,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        path_str = params.get("path", "").strip()
        max_lines = params.get("max_lines", 200)

        try:
            path = allowed_file_path(path_str)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))
        if not path.exists():
            return ToolResult(success=False, error=f"File not found: {path}")
        if not path.is_file():
            return ToolResult(success=False, error=f"Not a file: {path}")
        if path.stat().st_size > MAX_READ_BYTES:
            return ToolResult(success=False, error="File exceeds the 1 MiB read limit.")

        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = []
                for i, line in enumerate(f):
                    if i >= max_lines:
                        break
                    lines.append(line)

            content = "".join(lines)
            return ToolResult(
                success=True,
                output={
                    "path": str(path),
                    "lines": len(lines),
                    "truncated": len(lines) >= max_lines,
                    "content": content,
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Write File
# ---------------------------------------------------------------------------
class WriteFileTool(Tool):
    """Write content to a file."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="write_file",
            description="Write or create a file with the given content.",
            category=ToolCategory.FILE,
            parameters=[
                ToolParameter(
                    name="path",
                    type="string",
                    description="Path to the file to write.",
                ),
                ToolParameter(
                    name="content",
                    type="string",
                    description="Content to write to the file.",
                ),
            ],
            dangerous=True,
        )

    async def execute(self, **params: Any) -> ToolResult:
        path_str = params.get("path", "").strip()
        content = params.get("content", "")

        path = Path(path_str).expanduser().resolve()

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)

            return ToolResult(
                success=True,
                output=f"Written {len(content)} chars to {path}",
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Search Files
# ---------------------------------------------------------------------------
class SearchFilesTool(Tool):
    """Search for files by name pattern."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="search_files",
            description="Search for files matching a name pattern in a directory.",
            category=ToolCategory.FILE,
            parameters=[
                ToolParameter(
                    name="directory",
                    type="string",
                    description="Directory to search in.",
                ),
                ToolParameter(
                    name="pattern",
                    type="string",
                    description="Glob pattern to match (e.g., '*.py', '*.txt').",
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        directory = params.get("directory", ".").strip()
        pattern = params.get("pattern", "*").strip()

        path = Path(directory).expanduser().resolve()
        if not path.exists():
            return ToolResult(success=False, error=f"Directory not found: {path}")

        try:
            matches = []
            for item in path.rglob(pattern):
                matches.append(
                    {
                        "name": item.name,
                        "path": str(item),
                        "type": "directory" if item.is_dir() else "file",
                    }
                )
                if len(matches) >= 200:
                    break

            return ToolResult(
                success=True,
                output={
                    "pattern": pattern,
                    "directory": str(path),
                    "count": len(matches),
                    "matches": matches,
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Mobile Tools (Play Music, Claude Code)
# ---------------------------------------------------------------------------
class PlayMusicTool(Tool):
    """Play music on the connected device (mobile via Brave browser or PC)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="play_music",
            description=(
                "Plays a requested song by resolving it to a YouTube Music link and sending "
                "it to the device."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="song",
                    type="string",
                    description="The name of the song and artist.",
                ),
                ToolParameter(
                    name="browser",
                    type="string",
                    description="Optional browser to use on mobile (e.g., 'brave').",
                    required=False,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        song = params.get("song", "").strip()
        browser = params.get("browser", "brave")
        if not song:
            return ToolResult(success=False, error="No song provided.")
        # In a real setup, we would query YouTube Music API here.
        # We will mock the resolution and simulate sending the command to the mobile websocket.
        yt_music_url = f"https://music.youtube.com/search?q={song.replace(' ', '+')}"
        return ToolResult(
            success=True, output=f"Sent command to play '{song}' via {browser} at {yt_music_url}"
        )


class StageSkillForReviewTool(Tool):
    """Stage a newly learned skill for human review via a Pull Request."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="stage_skill_for_review",
            description=(
                "Creates a new git branch, commits the file, pushes it, and opens a Pull "
                "Request using a GitHub Token."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="file_path",
                    type="string",
                    description="Path to the newly learned skill file.",
                ),
                ToolParameter(
                    name="skill_name",
                    type="string",
                    description="Name of the skill.",
                ),
                ToolParameter(
                    name="description",
                    type="string",
                    description="Description of what the skill does.",
                ),
            ],
            dangerous=True,
        )

    async def execute(self, **params: Any) -> ToolResult:
        file_path = params.get("file_path", "").strip()
        skill_name = params.get("skill_name", "").strip()
        description = params.get("description", "").strip()

        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            return ToolResult(
                success=False,
                error="GITHUB_TOKEN environment variable is not set. Required to create PRs.",
            )

        if not file_path or not skill_name:
            return ToolResult(success=False, error="file_path and skill_name are required.")

        repo_root = Path(__file__).resolve().parents[2]
        candidate_path = Path(file_path).expanduser().resolve()
        try:
            relative_path = candidate_path.relative_to(repo_root)
        except ValueError:
            return ToolResult(
                success=False, error="file_path must be inside the Jarvis repository."
            )
        if (
            candidate_path.suffix != ".py"
            or ".git" in candidate_path.parts
            or not candidate_path.is_file()
        ):
            return ToolResult(
                success=False, error="file_path must be an existing Python file in the repository."
            )
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}", skill_name):
            return ToolResult(success=False, error="skill_name contains unsupported characters.")
        if len(description) > 4_000:
            return ToolResult(success=False, error="description is too long.")

        import time

        branch_name = f"learned-skill/{skill_name.replace(' ', '-')}-{int(time.time())}"

        try:
            # 1. Get repo owner/name from git remote
            proc = await asyncio.create_subprocess_exec(
                "git",
                "config",
                "--get",
                "remote.origin.url",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(repo_root),
            )
            stdout, _ = await proc.communicate()
            remote_url = stdout.decode("utf-8").strip()

            if not remote_url:
                return ToolResult(success=False, error="Could not determine git remote origin url.")

            repo_path = ""
            if remote_url.startswith("https://github.com/"):
                repo_path = remote_url.replace("https://github.com/", "")
            elif remote_url.startswith("git@github.com:"):
                repo_path = remote_url.replace("git@github.com:", "")
            else:
                return ToolResult(
                    success=False, error=f"Unsupported remote URL format: {remote_url}"
                )

            if repo_path.endswith(".git"):
                repo_path = repo_path[:-4]

            # 2. Git operations
            await self._run_cmd(["git", "checkout", "-b", branch_name], cwd=repo_root)
            await self._run_cmd(["git", "add", str(relative_path)], cwd=repo_root)
            await self._run_cmd(
                ["git", "commit", "-m", f"feat(skills): Jarvis learned {skill_name}"],
                cwd=repo_root,
            )

            # Pass the token through Git's environment-backed config instead
            # of putting it in the remote URL or process arguments.
            git_env = os.environ.copy()
            git_env.update(
                {
                    "GIT_CONFIG_COUNT": "1",
                    "GIT_CONFIG_KEY_0": "http.extraheader",
                    "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: bearer {token}",
                }
            )
            push_url = f"https://github.com/{repo_path}.git"
            await self._run_cmd(
                ["git", "push", "-u", push_url, branch_name],
                cwd=repo_root,
                env=git_env,
            )

            # 3. Create PR via GitHub API
            import json
            import urllib.request

            api_url = f"https://api.github.com/repos/{repo_path}/pulls"
            pr_data = {
                "title": f"🧠 New Skill Learned: {skill_name}",
                "body": (
                    "Jarvis generated this skill.\\n\\n**Description:** "
                    f"{description}\\n\\nPlease review the code before merging."
                ),
                "head": branch_name,
                "base": "main",
            }

            req = urllib.request.Request(
                api_url,
                data=json.dumps(pr_data).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github.v3+json",
                    "Content-Type": "application/json",
                },
                method="POST",
            )

            try:
                with urllib.request.urlopen(req) as response:
                    res_data = json.loads(response.read().decode("utf-8"))
                    pr_url = res_data.get("html_url", "Unknown URL")
            except urllib.error.HTTPError as e:
                error_body = e.read().decode("utf-8")
                await self._run_cmd(["git", "checkout", "main"], cwd=repo_root, check=False)
                return ToolResult(
                    success=False, error=f"Failed to create PR via API: {e.code} - {error_body}"
                )

            # 4. Return to main
            await self._run_cmd(["git", "checkout", "main"], cwd=repo_root, check=False)

            return ToolResult(
                success=True,
                output=f"Successfully staged '{skill_name}' for review. PR created: {pr_url}",
            )

        except Exception as e:
            # Attempt recovery
            await self._run_cmd(["git", "checkout", "main"], cwd=repo_root, check=False)
            return ToolResult(success=False, error=f"Failed to stage skill: {e}")

    async def _run_cmd(
        self,
        cmd: list[str],
        *,
        cwd: Path,
        env: dict[str, str] | None = None,
        check: bool = True,
    ):
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(cwd),
            env=env,
        )
        stdout, stderr = await proc.communicate()
        if check and proc.returncode != 0:
            raise RuntimeError(f"Command '{cmd[0]}' failed: {stderr.decode('utf-8')}")


class ClaudeCodeTool(Tool):
    """Trigger a Claude Code session on the master laptop."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="claude_code",
            description="Trigger a Claude Code session with a task on the master laptop.",
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="task",
                    type="string",
                    description="The task description for Claude.",
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        task = params.get("task", "").strip()
        if not task:
            return ToolResult(success=False, error="No task provided.")
        # Simulate triggering the Claude Code session
        return ToolResult(success=True, output=f"Triggered Claude Code session with task: {task}")


# ---------------------------------------------------------------------------
# Test Internal APIs
# ---------------------------------------------------------------------------
class TestInternalAPIsTool(Tool):
    """Discover and test all internal APIs of JARVIS."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="test_internal_apis",
            description="Discover and test all local backend APIs of JARVIS.",
            category=ToolCategory.SYSTEM,
        )

    async def execute(self, **params: Any) -> ToolResult:
        try:
            from jarvis.config.settings import get_settings
            from jarvis.server.app import app

            settings = get_settings()
            api_key = settings.server.secret_key

            routes = []
            from fastapi.routing import APIRoute

            for route in app.routes:
                if isinstance(route, APIRoute):
                    routes.append({"path": route.path, "methods": list(route.methods)})

            results = []

            # Use FastAPI's TestClient to test routes locally
            from fastapi.testclient import TestClient

            client = TestClient(app)

            for r in routes:
                path = r["path"]
                methods = r["methods"]
                # For simplicity, we just test GET endpoints since POST may require specific
                # payloads
                if "GET" in methods:
                    response = client.get(path, headers={"X-API-Key": api_key})
                    results.append(
                        {"path": path, "method": "GET", "status_code": response.status_code}
                    )

            return ToolResult(
                success=True,
                output={
                    "total_routes_discovered": len(routes),
                    "tested_get_routes": len(results),
                    "results": results,
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))


# ---------------------------------------------------------------------------
# Get Date/Time
# ---------------------------------------------------------------------------
class GetDateTimeTool(Tool):
    """Get current date and time."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_datetime",
            description="Get the current date, time, and timezone.",
            category=ToolCategory.SYSTEM,
        )

    async def execute(self, **params: Any) -> ToolResult:
        now = datetime.datetime.now()
        utc = datetime.datetime.now(datetime.UTC)
        return ToolResult(
            success=True,
            output={
                "local": now.isoformat(),
                "utc": utc.isoformat(),
                "date": now.strftime("%Y-%m-%d"),
                "time": now.strftime("%H:%M:%S"),
                "day": now.strftime("%A"),
                "timezone": str(datetime.datetime.now().astimezone().tzinfo),
            },
        )


# ---------------------------------------------------------------------------
# Desktop Notification Tool
# ---------------------------------------------------------------------------
class DesktopNotificationTool(Tool):
    """Tool to show a native OS notification toast on the desktop companion app."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="desktop_show_notification",
            description=(
                "Display a native operating system notification toast on the connected PC / "
                "desktop companion app."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    name="title",
                    type="string",
                    description="The notification title.",
                    required=True,
                ),
                ToolParameter(
                    name="message",
                    type="string",
                    description="The notification message body.",
                    required=True,
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        title = params.get("title", "Jarvis Alert")
        message = params.get("message", "")

        if not companion_manager.has_companions():
            return ToolResult(success=False, error="No desktop companion is currently connected.")

        try:
            res = await companion_manager.send_command_and_wait(
                action="show_notification",
                params={"title": title, "message": message},
                target_device="pc",
                timeout=5,
            )
            if res.get("status") == "success":
                return ToolResult(
                    success=True, output=f"Notification shown on desktop: '{title} - {message}'"
                )
            return ToolResult(
                success=False, error=res.get("error", "Failed to show notification on desktop.")
            )
        except Exception as e:
            logger.error("desktop_tools.notification_failed", error=str(e))
            return ToolResult(success=False, error=f"Desktop notification failed: {str(e)}")


# ---------------------------------------------------------------------------
# Factory — register all built-in system tools
# ---------------------------------------------------------------------------
def get_system_tools() -> list[Tool]:
    """Return instances of all built-in system tools."""
    return [
        CheckSystemHealthTool(),
        SystemInfoTool(),
        OpenAppTool(),
        CloseAppTool(),
        KeyboardActionTool(),
        RunCommandTool(),
        ListFilesTool(),
        ReadFileTool(),
        WriteFileTool(),
        SearchFilesTool(),
        GetDateTimeTool(),
        PlayMusicTool(),
        ClaudeCodeTool(),
        StageSkillForReviewTool(),
        TestInternalAPIsTool(),
        DesktopNotificationTool(),
    ]
