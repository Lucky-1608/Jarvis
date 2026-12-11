# JARVIS OS — NATIVE WINDOWS DESKTOP INTERACTION ENGINE

## 1. Architecture & Missing-Reference Resolution

The supplied `DesktopAgentTest` Win32 C source referenced in the specification was not present anywhere in the workspace or adjacent local folders during Phase 0 audit. In accordance with Phase 5 requirements, Jarvis OS now includes a dedicated compiled Win32 C++ DLL engineered directly for Visual Studio 2022 BuildTools and Windows SDK (`10.0.26100.0`).

Execution pipeline:
`JarvisOrchestrator` / `/api/desktop/*` -> `DesktopAgent` -> `PolicyEngine` (risk + approval + emergency stop hook) -> `Desktop Tool Registry` -> `NativeDesktopEngine` (`ctypes`) + `TypingScheduler` -> `jarvis_desktop.dll` (`Win32 SendInput` + `IUIAutomation` + GDI/DPI capture) -> Target Application -> Focus/Process Verification.

## 2. Source & Build Artifacts

- C++ source: `jarvis/automation/desktop/native/jarvis_desktop.cpp`
- CMake definition: `jarvis/automation/desktop/native/CMakeLists.txt`
- Windows build script: `jarvis/automation/desktop/native/build.bat` (auto-discovers Visual Studio 2022 `vcvars64.bat` and compiles x64 DLL linking `user32.lib`, `gdi32.lib`, `ole32.lib`, `oleaut32.lib`, `uuid.lib`, `shcore.lib`)
- Compiled x64 binary: `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`
- Python ctypes bridge: `jarvis/automation/desktop/native_engine.py` (`NativeDesktopEngine`, singleton `native_desktop_engine`)
- Async typing scheduler: `jarvis/automation/desktop/typing_scheduler.py` (`TypingScheduler`, singleton `typing_scheduler`)
- Desktop tools & wrappers: `jarvis/automation/desktop/{keyboard.py,mouse.py,window.py,tools.py}`
- REST/SSE API: `jarvis/server/routes/desktop.py` (`/api/desktop/*`)

## 3. Native C++ Exported Functions (`jarvis_desktop.dll`)

- `jarvis_set_emergency_stop(int stopped)` / `jarvis_get_emergency_stop()`: atomic process-level stop latch aborting active waits and rejecting input calls immediately.
- `jarvis_send_unicode_unit(uint16_t utf16_unit)` / `jarvis_send_vk(uint16_t vk, uint32_t flags)`: deterministic `SendInput` keyboard injection returning strict boolean failure whenever OS/UIPI rejects injection (`SendInput(...) == 0`).
- `jarvis_send_mouse(int action, int x, int y, int delta)`: Per-Monitor DPI-aware virtual-screen normalized mouse move, left/right/middle click, double click, and wheel scroll via `SendInput`.
- `jarvis_get_foreground_info(char* buf, int size)` / `jarvis_enumerate_windows(...)` / `jarvis_get_monitors(...)`: HWND, PID, process name, window title, class name, bounds, and UIPI elevation/access check (`OpenProcess` integrity probe).
- `jarvis_activate_window(HWND)`, `jarvis_position_window(...)`, `jarvis_close_window(HWND)`.
- `jarvis_get_focused_uia(char* buf, int size)` & `jarvis_inspect_uia_tree(HWND, int max_depth, char* buf, int size)`: Microsoft UI Automation (`CUIAutomation` COM) inspection reporting control type, name, automation ID, `is_password` (`IsPassword`), enabled state, and bounding rectangle.
- `jarvis_capture_screen_bgra(...)`: multi-monitor virtual desktop / region BitBlt capture converted to lossless PNG in Python without external image dependencies.

## 4. Character-by-Character Typing & Safety Guarantees

- **Zero silent clipboard fallback**: `TypingScheduler` streams individual Unicode code points through UTF-16LE encoding (preserving BMP characters and UTF-16 surrogate pairs) via `NativeDesktopEngine.send_character()`.
- **Typing profiles** (`TYPING_PROFILES`): `slow` (95 WPM), `natural` (220 WPM), `fast` (340 WPM), `turbo` (480 WPM), plus `custom` (10–600 WPM) and configurable sentence/paragraph pauses.
- **Bounded queue & LLM streaming**: `asyncio.Queue(maxsize=2048)` decouples `stream_prompt` LLM chunks from deterministic Win32 `SendInput` pacing so typing starts before completion while enforcing backpressure.
- **Control & concurrency**: mutually exclusive IO lock prevents concurrent keyboard/mouse ownership; supports `pause()`, `resume()`, `cancel()`, emergency stop (`POST /api/desktop/cancel`), and progress streaming (`GET /api/desktop/type/status`).
- **Pre-keystroke guards (`verify_target`)**: verifies `expected_hwnd`, `expected_pid`, `expected_process`, `expected_title`, UIPI accessibility (`is_window_elevated`), and UIA `is_password` refusal unless explicitly authorized.

## 5. Build Instructions (Windows x64)

```powershell
# Requires Visual Studio 2022 Build Tools + Windows 10/11 SDK
cd jarvis\automation\desktop\native
.\build.bat
```

Output lands in `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`. `NativeDesktopEngine` loads it automatically on Windows import (`desktop.native_dll_loaded`).
