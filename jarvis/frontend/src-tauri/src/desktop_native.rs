//! Native Win32 Desktop Bridge for Jarvis Tauri Companion.
//!
//! Loads `jarvis_desktop.dll` directly inside the Windows desktop app so a remote
//! Jarvis backend (e.g. Linux on Azure) can execute verified Win32 desktop automation,
//! UIA inspection/clicking, Unicode typing, and GDI/DXGI/WGC screen capture through
//! the authenticated `/api/ws/companion` WebSocket without running a local Python server.

use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Manager};

#[derive(Clone, Debug)]
struct TypingState {
    session_id: String,
    state: String,
    profile: String,
    chars_typed: usize,
    total_chars: usize,
    progress_pct: f64,
    target_process: String,
    target_title: String,
    error: Option<String>,
}

impl Default for TypingState {
    fn default() -> Self {
        Self {
            session_id: String::new(),
            state: "idle".to_string(),
            profile: "natural".to_string(),
            chars_typed: 0,
            total_chars: 0,
            progress_pct: 0.0,
            target_process: String::new(),
            target_title: String::new(),
            error: None,
        }
    }
}

impl TypingState {
    fn to_json(&self) -> Value {
        json!({
            "session_id": self.session_id,
            "state": self.state,
            "profile": self.profile,
            "chars_typed": self.chars_typed,
            "total_chars": self.total_chars,
            "progress_pct": self.progress_pct,
            "target_process": self.target_process,
            "target_title": self.target_title,
            "error": self.error,
        })
    }
}

#[cfg(target_os = "windows")]
mod win_ffi {
    use super::*;
    use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
    use std::ffi::c_void;
    use std::os::windows::ffi::OsStrExt;

    #[link(name = "kernel32")]
    extern "system" {
        fn LoadLibraryW(lpLibFileName: *const u16) -> *mut c_void;
        fn GetProcAddress(hModule: *mut c_void, lpProcName: *const u8) -> *const c_void;
        fn FreeLibrary(hLibModule: *mut c_void) -> i32;
    }

    struct WinDll(*mut c_void);

    // Safety: HMODULE handles on Windows are process-global and thread-safe.
    unsafe impl Send for WinDll {}
    unsafe impl Sync for WinDll {}

    impl WinDll {
        fn open(path: &std::path::Path) -> Result<Self, String> {
            let wide: Vec<u16> = path
                .as_os_str()
                .encode_wide()
                .chain(std::iter::once(0))
                .collect();
            let handle = unsafe { LoadLibraryW(wide.as_ptr()) };
            if handle.is_null() {
                Err(format!("LoadLibraryW failed for {}", path.display()))
            } else {
                Ok(Self(handle))
            }
        }

        unsafe fn sym<T: Copy>(&self, name_nul: &[u8]) -> Result<T, String> {
            let ptr = GetProcAddress(self.0, name_nul.as_ptr());
            if ptr.is_null() {
                let label = String::from_utf8_lossy(name_nul)
                    .trim_end_matches('\0')
                    .to_string();
                Err(format!("Missing symbol in jarvis_desktop.dll: {}", label))
            } else {
                Ok(std::mem::transmute_copy(&ptr))
            }
        }
    }

    impl Drop for WinDll {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe {
                    let _ = FreeLibrary(self.0);
                }
            }
        }
    }

    type FnInitDpi = unsafe extern "C" fn() -> i32;
    type FnJson0 = unsafe extern "C" fn(*mut u16, i32) -> i32;
    type FnInspectUia = unsafe extern "C" fn(u64, i32, *mut u16, i32) -> i32;
    type FnHwndOnly = unsafe extern "C" fn(u64) -> i32;
    type FnPositionWin = unsafe extern "C" fn(u64, i32, i32, i32, i32) -> i32;
    type FnUtf16Unit = unsafe extern "C" fn(u16) -> i32;
    type FnSurrogatePair = unsafe extern "C" fn(u16, u16) -> i32;
    type FnVirtualKey = unsafe extern "C" fn(u16, i32) -> i32;
    type FnMouseButton = unsafe extern "C" fn(i32, i32) -> i32;
    type FnMouseMove = unsafe extern "C" fn(i32, i32) -> i32;
    type FnMouseMoveSmooth = unsafe extern "C" fn(i32, i32, i32, i32) -> i32;
    type FnMouseClick = unsafe extern "C" fn(i32, i32, i32, i32) -> i32;
    type FnMouseScroll = unsafe extern "C" fn(i32) -> i32;
    type FnCursorPos = unsafe extern "C" fn(*mut i32, *mut i32) -> i32;
    type FnUiaClick = unsafe extern "C" fn(u64, *const u16, i32, i32) -> i32;
    type FnClipboard = unsafe extern "C" fn(*mut u16, i32) -> i32;
    type FnCaptureGdi = unsafe extern "C" fn(i32, i32, i32, i32, *mut u8, i32) -> i32;
    type FnCaptureMon = unsafe extern "C" fn(i32, i32, i32, i32, *mut u8, i32, i32) -> i32;

    pub struct NativeEngine {
        lib: Option<WinDll>,
        io_lock: Mutex<()>,
        emergency_stopped: AtomicBool,
        typing_paused: AtomicBool,
        typing_cancelled: AtomicBool,
        typing_active: AtomicBool,
        typing_state: Mutex<TypingState>,
        last_mouse_status: Mutex<Value>,
    }

    impl NativeEngine {
        pub fn new(candidates: Vec<PathBuf>) -> Self {
            let mut loaded_lib: Option<WinDll> = None;
            for path in candidates {
                if path.is_file() {
                    if let Ok(lib) = WinDll::open(&path) {
                        unsafe {
                            if let Ok(init) = lib.sym::<FnInitDpi>(b"jarvis_init_dpi_awareness\0") {
                                let _ = init();
                            }
                        }
                        loaded_lib = Some(lib);
                        break;
                    }
                }
            }
            Self {
                lib: loaded_lib,
                io_lock: Mutex::new(()),
                emergency_stopped: AtomicBool::new(false),
                typing_paused: AtomicBool::new(false),
                typing_cancelled: AtomicBool::new(false),
                typing_active: AtomicBool::new(false),
                typing_state: Mutex::new(TypingState::default()),
                last_mouse_status: Mutex::new(json!({
                    "action": "idle",
                    "x": 0,
                    "y": 0,
                    "status": "idle"
                })),
            }
        }

        pub fn is_available(&self) -> bool {
            self.lib.is_some()
        }

        pub fn is_emergency_stopped(&self) -> bool {
            self.emergency_stopped.load(Ordering::SeqCst)
        }

        fn require_lib(&self) -> Result<&WinDll, String> {
            self.lib
                .as_ref()
                .ok_or_else(|| "jarvis_desktop.dll is not loaded in the desktop companion".into())
        }

        fn call_json_dynamic<F>(&self, initial_len: usize, mut f: F) -> Result<Value, String>
        where
            F: FnMut(*mut u16, i32) -> i32,
        {
            let mut buf_len = initial_len.max(256);
            while buf_len <= 4_194_304 {
                let mut buf = vec![0u16; buf_len];
                let written = f(buf.as_mut_ptr(), buf_len as i32);
                if written > 0 && (written as usize) < buf_len {
                    let s = String::from_utf16_lossy(&buf[..written as usize]);
                    return serde_json::from_str(&s)
                        .map_err(|e| format!("Invalid native JSON: {}", e));
                }
                if written >= 0 || (-written as usize) <= buf_len {
                    return Err("Native JSON call failed".into());
                }
                buf_len = (-written) as usize;
            }
            Err("Native JSON response exceeded memory limit".into())
        }

        pub fn get_monitors(&self) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnJson0 = unsafe { lib.sym(b"jarvis_get_monitors\0")? };
            self.call_json_dynamic(16384, |ptr, len| unsafe { func(ptr, len) })
        }

        pub fn get_foreground_info(&self) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnJson0 = unsafe { lib.sym(b"jarvis_get_foreground_info\0")? };
            self.call_json_dynamic(16384, |ptr, len| unsafe { func(ptr, len) })
        }

        pub fn enumerate_windows(&self) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnJson0 = unsafe { lib.sym(b"jarvis_enumerate_windows\0")? };
            self.call_json_dynamic(131072, |ptr, len| unsafe { func(ptr, len) })
        }

        pub fn get_focused_element(&self) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnJson0 = unsafe { lib.sym(b"jarvis_get_focused_element_info\0")? };
            self.call_json_dynamic(16384, |ptr, len| unsafe { func(ptr, len) })
        }

        pub fn inspect_uia_tree(&self, hwnd: u64, max_depth: i32) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnInspectUia = unsafe { lib.sym(b"jarvis_inspect_uia_tree\0")? };
            let clamped = max_depth.clamp(1, 6);
            self.call_json_dynamic(131072, |ptr, len| unsafe { func(hwnd, clamped, ptr, len) })
        }

        pub fn get_cursor_pos(&self) -> Result<(i32, i32), String> {
            let lib = self.require_lib()?;
            let func: FnCursorPos = unsafe { lib.sym(b"jarvis_get_cursor_pos\0")? };
            let mut x: i32 = 0;
            let mut y: i32 = 0;
            if unsafe { func(&mut x, &mut y) } != 0 {
                Ok((x, y))
            } else {
                Ok((0, 0))
            }
        }

        pub fn status(&self) -> Value {
            let available = self.is_available();
            let mut foreground = json!({});
            let mut focused = json!({});
            let mut monitors = json!([]);
            let mut cursor = json!({"x": 0, "y": 0});
            if available {
                if let Ok(fg) = self.get_foreground_info() {
                    foreground = fg;
                }
                if let Ok(fc) = self.get_focused_element() {
                    focused = fc;
                }
                if let Ok(ms) = self.get_monitors() {
                    monitors = ms;
                }
                if let Ok((cx, cy)) = self.get_cursor_pos() {
                    cursor = json!({"x": cx, "y": cy});
                }
            }
            let mouse_status = self
                .last_mouse_status
                .lock()
                .map(|g| g.clone())
                .unwrap_or_else(|_| json!({"action": "idle", "status": "idle"}));
            let typing = self
                .typing_state
                .lock()
                .map(|g| g.to_json())
                .unwrap_or_else(|_| TypingState::default().to_json());
            json!({
                "status": "success",
                "native_engine_available": available,
                "platform": "win32",
                "transport": "pc_companion",
                "emergency_stopped": self.is_emergency_stopped(),
                "foreground_window": foreground,
                "focused_element": focused,
                "cursor": cursor,
                "mouse_status": mouse_status,
                "monitors": monitors,
                "typing": typing,
            })
        }

        pub fn verify_target(
            &self,
            expected_hwnd: Option<u64>,
            expected_pid: Option<u64>,
            expected_process: Option<&str>,
            expected_title_substr: Option<&str>,
        ) -> (bool, String, Value) {
            if self.is_emergency_stopped() {
                return (false, "Emergency stop is active".into(), json!({}));
            }
            let mut fg = match self.get_foreground_info() {
                Ok(v) => v,
                Err(e) => return (false, e, json!({})),
            };
            let hwnd = fg.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
            if hwnd == 0 {
                return (false, "No foreground window is active".into(), fg);
            }
            let elevated = fg.get("elevated").and_then(|v| v.as_bool()).unwrap_or(true);
            let process = fg.get("process").and_then(|v| v.as_str()).unwrap_or("");
            let pid = fg.get("pid").and_then(|v| v.as_u64()).unwrap_or(0);
            if elevated || process.is_empty() || pid == 0 {
                return (
                    false,
                    "Target window is protected by Windows UIPI / higher privilege level".into(),
                    fg,
                );
            }
            if let Some(exp_hwnd) = expected_hwnd {
                if exp_hwnd > 0 && hwnd != exp_hwnd {
                    return (
                        false,
                        format!(
                            "Unexpected focus change: expected HWND {}, got {}",
                            exp_hwnd, hwnd
                        ),
                        fg,
                    );
                }
            }
            if let Some(exp_pid) = expected_pid {
                if exp_pid > 0 && pid != exp_pid {
                    return (
                        false,
                        format!("Target PID mismatch: expected {}, got {}", exp_pid, pid),
                        fg,
                    );
                }
            }
            if let Some(exp_proc) = expected_process {
                if !exp_proc.is_empty() && !process.eq_ignore_ascii_case(exp_proc) {
                    return (
                        false,
                        format!(
                            "Target process mismatch: expected '{}', got '{}'",
                            exp_proc, process
                        ),
                        fg,
                    );
                }
            }
            if let Some(exp_title) = expected_title_substr {
                if !exp_title.is_empty() {
                    let title = fg.get("title").and_then(|v| v.as_str()).unwrap_or("");
                    if !title.to_lowercase().contains(&exp_title.to_lowercase()) {
                        return (
                            false,
                            format!(
                                "Target window title mismatch: expected '{}', got '{}'",
                                exp_title, title
                            ),
                            fg,
                        );
                    }
                }
            }
            let focused = match self.get_focused_element() {
                Ok(v) => v,
                Err(e) => return (false, e, fg),
            };
            let avail = focused
                .get("available")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            let enabled = focused
                .get("is_enabled")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            let focus_id = focused
                .get("focus_id")
                .and_then(|v| v.as_str())
                .unwrap_or("");
            let is_password = focused.get("is_password").and_then(|v| v.as_bool());
            if !avail || !enabled || focus_id.is_empty() {
                return (
                    false,
                    "Cannot verify focused UI Automation element".into(),
                    fg,
                );
            }
            if is_password != Some(false) {
                return (
                    false,
                    "Password fields cannot receive automated input".into(),
                    fg,
                );
            }
            if let Some(obj) = fg.as_object_mut() {
                obj.insert("focus_id".into(), Value::String(focus_id.to_string()));
                if let Some(ct) = focused.get("control_type") {
                    obj.insert("control_type".into(), ct.clone());
                }
            }
            if let Ok(fg2) = self.get_foreground_info() {
                if fg2["hwnd"] != hwnd || fg2["pid"] != pid {
                    return (
                        false,
                        "Foreground changed during target verification".into(),
                        fg,
                    );
                }
            } else {
                return (false, "Foreground unavailable".into(), fg);
            }
            (true, "verified".into(), fg)
        }

        pub fn activate_window(&self, hwnd: u64) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let lib = self.require_lib()?;
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            let func: FnHwndOnly = unsafe { lib.sym(b"jarvis_activate_window\0")? };
            let ok = unsafe { func(hwnd) } != 0;
            Ok(json!({
                "status": if ok { "success" } else { "failed" },
                "action": "activate",
                "hwnd": hwnd
            }))
        }

        pub fn position_window(
            &self,
            hwnd: u64,
            x: i32,
            y: i32,
            width: i32,
            height: i32,
        ) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            if !(width > 0 && width <= 32768 && height > 0 && height <= 32768) {
                return Err("Invalid window dimensions".into());
            }
            let lib = self.require_lib()?;
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            let func: FnPositionWin = unsafe { lib.sym(b"jarvis_position_window\0")? };
            let ok = unsafe { func(hwnd, x, y, width, height) } != 0;
            Ok(json!({
                "status": if ok { "success" } else { "failed" },
                "action": "position",
                "hwnd": hwnd
            }))
        }

        pub fn close_window(&self, hwnd: u64) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let lib = self.require_lib()?;
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            let func: FnHwndOnly = unsafe { lib.sym(b"jarvis_close_window\0")? };
            let ok = unsafe { func(hwnd) } != 0;
            Ok(json!({
                "status": if ok { "success" } else { "failed" },
                "action": "close",
                "hwnd": hwnd
            }))
        }

        fn set_mouse_status(&self, val: Value) {
            if let Ok(mut g) = self.last_mouse_status.lock() {
                *g = val;
            }
        }

        pub fn mouse_action(&self, params: &Value) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let action = params
                .get("action")
                .and_then(|v| v.as_str())
                .ok_or("Missing mouse action")?;
            let button_str = params
                .get("button")
                .and_then(|v| v.as_str())
                .unwrap_or("left")
                .to_lowercase();
            let btn_code: i32 = match button_str.as_str() {
                "left" => 0,
                "right" => 1,
                "middle" => 2,
                _ => return Err(format!("Invalid mouse button: {}", button_str)),
            };
            let lib = self.require_lib()?;
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;

            match action {
                "move" => {
                    let x = params
                        .get("x")
                        .and_then(|v| v.as_i64())
                        .ok_or("x required")? as i32;
                    let y = params
                        .get("y")
                        .and_then(|v| v.as_i64())
                        .ok_or("y required")? as i32;
                    if x.abs() > 131072 || y.abs() > 131072 {
                        return Err("Coordinates out of range".into());
                    }
                    let f: FnMouseMove = unsafe { lib.sym(b"jarvis_send_mouse_move\0")? };
                    let ok = unsafe { f(x, y) } != 0;
                    self.set_mouse_status(
                        json!({"action": "move", "x": x, "y": y, "status": if ok { "ok" } else { "failed" }}),
                    );
                    if !ok {
                        return Err("Native mouse move failed".into());
                    }
                    Ok(json!({"action": "move", "x": x, "y": y, "status": "success"}))
                }
                "smooth_move" => {
                    let x = params
                        .get("x")
                        .and_then(|v| v.as_i64())
                        .ok_or("x required")? as i32;
                    let y = params
                        .get("y")
                        .and_then(|v| v.as_i64())
                        .ok_or("y required")? as i32;
                    if x.abs() > 131072 || y.abs() > 131072 {
                        return Err("Coordinates out of range".into());
                    }
                    let duration = params
                        .get("duration")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.25);
                    let steps = if duration > 0.0 {
                        ((duration * 60.0) as i32).clamp(8, 90)
                    } else {
                        20
                    };
                    let delay_ms = if duration > 0.0 {
                        (((duration * 1000.0) / steps as f64) as i32).clamp(2, 20)
                    } else {
                        6
                    };
                    let f: FnMouseMoveSmooth =
                        unsafe { lib.sym(b"jarvis_send_mouse_move_smooth\0")? };
                    let ok = unsafe { f(x, y, steps, delay_ms) } != 0;
                    self.set_mouse_status(
                        json!({"action": "smooth_move", "x": x, "y": y, "status": if ok { "ok" } else { "failed" }}),
                    );
                    if !ok {
                        return Err("Native smooth move failed".into());
                    }
                    Ok(json!({"action": "smooth_move", "x": x, "y": y, "status": "success"}))
                }
                "click" => {
                    let x_opt = params.get("x").and_then(|v| v.as_i64()).map(|v| v as i32);
                    let y_opt = params.get("y").and_then(|v| v.as_i64()).map(|v| v as i32);
                    let clicks = (params.get("clicks").and_then(|v| v.as_i64()).unwrap_or(1)
                        as i32)
                        .clamp(1, 3);
                    let cx = x_opt.unwrap_or(i32::MIN);
                    let cy = y_opt.unwrap_or(i32::MIN);
                    let f: FnMouseClick = unsafe { lib.sym(b"jarvis_send_mouse_click\0")? };
                    let ok = unsafe { f(cx, cy, btn_code, clicks) } != 0;
                    self.set_mouse_status(json!({
                        "action": "click", "x": x_opt, "y": y_opt,
                        "button": button_str, "clicks": clicks,
                        "status": if ok { "ok" } else { "failed" }
                    }));
                    if !ok {
                        return Err("Native mouse click failed".into());
                    }
                    Ok(json!({
                        "action": "click", "x": x_opt, "y": y_opt,
                        "button": button_str, "clicks": clicks, "status": "success"
                    }))
                }
                "scroll" => {
                    let clicks = (params.get("clicks").and_then(|v| v.as_i64()).unwrap_or(-3)
                        as i32)
                        .clamp(-100, 100);
                    let f: FnMouseScroll = unsafe { lib.sym(b"jarvis_send_mouse_scroll\0")? };
                    let ok = unsafe { f(clicks * 120) } != 0;
                    self.set_mouse_status(json!({
                        "action": "scroll", "clicks": clicks,
                        "status": if ok { "ok" } else { "failed" }
                    }));
                    if !ok {
                        return Err("Native mouse scroll failed".into());
                    }
                    Ok(json!({"action": "scroll", "clicks": clicks, "status": "success"}))
                }
                "drag_select" | "drag" => {
                    let end_x = params
                        .get("end_x")
                        .or_else(|| params.get("x"))
                        .and_then(|v| v.as_i64())
                        .ok_or("end_x required")? as i32;
                    let end_y = params
                        .get("end_y")
                        .or_else(|| params.get("y"))
                        .and_then(|v| v.as_i64())
                        .ok_or("end_y required")? as i32;
                    let (cur_x, cur_y) = self.get_cursor_pos()?;
                    let start_x = params
                        .get("start_x")
                        .and_then(|v| v.as_i64())
                        .map(|v| v as i32)
                        .unwrap_or(cur_x);
                    let start_y = params
                        .get("start_y")
                        .and_then(|v| v.as_i64())
                        .map(|v| v as i32)
                        .unwrap_or(cur_y);
                    let duration = params
                        .get("duration")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.25)
                        .clamp(0.05, 5.0);
                    if start_x.abs() > 131072
                        || start_y.abs() > 131072
                        || end_x.abs() > 131072
                        || end_y.abs() > 131072
                    {
                        return Err("Drag coordinates out of range".into());
                    }
                    let f_move: FnMouseMove = unsafe { lib.sym(b"jarvis_send_mouse_move\0")? };
                    let f_btn: FnMouseButton = unsafe { lib.sym(b"jarvis_mouse_button\0")? };
                    if unsafe { f_move(start_x, start_y) } == 0 {
                        return Err("Failed to move cursor to drag start".into());
                    }
                    std::thread::sleep(Duration::from_millis(12));
                    if unsafe { f_btn(btn_code, 0) } == 0 {
                        return Err("Failed to press mouse button".into());
                    }
                    let steps = ((duration * 60.0).round() as i32).clamp(4, 120);
                    let step_sleep = Duration::from_secs_f64(duration / steps as f64);
                    let mut ok = true;
                    for i in 1..=steps {
                        if self.is_emergency_stopped() {
                            ok = false;
                            break;
                        }
                        let t = i as f64 / steps as f64;
                        let eased = t * t * (3.0 - 2.0 * t);
                        let nx = (start_x as f64 + (end_x - start_x) as f64 * eased).round() as i32;
                        let ny = (start_y as f64 + (end_y - start_y) as f64 * eased).round() as i32;
                        if unsafe { f_move(nx, ny) } == 0 {
                            ok = false;
                            break;
                        }
                        std::thread::sleep(step_sleep);
                    }
                    let released = unsafe { f_btn(btn_code, 1) } != 0;
                    let success = ok && released;
                    self.set_mouse_status(json!({
                        "action": "drag_select",
                        "start_x": start_x, "start_y": start_y,
                        "x": end_x, "y": end_y,
                        "button": button_str,
                        "status": if success { "ok" } else { "failed" }
                    }));
                    if !success {
                        return Err("Native drag failed or was interrupted".into());
                    }
                    Ok(json!({
                        "action": "drag_select",
                        "start_x": start_x, "start_y": start_y,
                        "x": end_x, "y": end_y,
                        "button": button_str,
                        "status": "success"
                    }))
                }
                "uia_click" => {
                    let name = params
                        .get("element_name")
                        .or_else(|| params.get("name"))
                        .and_then(|v| v.as_str())
                        .map(|s| s.trim())
                        .filter(|s| !s.is_empty())
                        .ok_or("element_name is required for uia_click")?;
                    let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                    let clicks = (params.get("clicks").and_then(|v| v.as_i64()).unwrap_or(1)
                        as i32)
                        .clamp(1, 3);
                    let wide: Vec<u16> = name.encode_utf16().chain(std::iter::once(0)).collect();
                    let f: FnUiaClick = unsafe { lib.sym(b"jarvis_click_uia_element\0")? };
                    let ok = unsafe { f(hwnd, wide.as_ptr(), btn_code, clicks) } != 0;
                    self.set_mouse_status(json!({
                        "action": "uia_click",
                        "target": name,
                        "status": if ok { "ok" } else { "not_found" }
                    }));
                    if !ok {
                        return Err(format!("UIA element '{}' not found or click blocked", name));
                    }
                    Ok(json!({
                        "action": "uia_click",
                        "name": name,
                        "hwnd": hwnd,
                        "button": button_str,
                        "clicks": clicks,
                        "status": "success"
                    }))
                }
                _ => Err(format!("Unsupported mouse action: {}", action)),
            }
        }

        pub fn send_hotkey(&self, keys: &[String]) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            if keys.is_empty() || keys.len() > 8 {
                return Err("Provide between 1 and 8 keys".into());
            }
            let mut vks = Vec::with_capacity(keys.len());
            for k in keys {
                let vk = resolve_vk(k).ok_or_else(|| format!("Unknown key: {}", k))?;
                vks.push(vk);
            }
            let lib = self.require_lib()?;
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            let f: FnVirtualKey = unsafe { lib.sym(b"jarvis_send_virtual_key\0")? };
            let mut pressed = Vec::new();
            let mut ok = true;
            for vk in &vks {
                if self.is_emergency_stopped() || unsafe { f(*vk, 0) } == 0 {
                    ok = false;
                    break;
                }
                pressed.push(*vk);
            }
            for vk in pressed.into_iter().rev() {
                if unsafe { f(vk, 1) } == 0 {
                    ok = false;
                }
            }
            if !ok {
                return Err("Native hotkey dispatch failed".into());
            }
            Ok(json!({"action": "hotkey", "keys": keys, "status": "success"}))
        }

        pub fn read_clipboard(&self) -> Result<Value, String> {
            let lib = self.require_lib()?;
            let func: FnClipboard = unsafe { lib.sym(b"jarvis_get_clipboard_text\0")? };
            let mut buf_len: usize = 32768;
            while buf_len <= 1_048_576 {
                let mut buf = vec![0u16; buf_len];
                let n = unsafe { func(buf.as_mut_ptr(), buf_len as i32) };
                if n >= 0 {
                    let text = if n > 0 {
                        String::from_utf16_lossy(&buf[..n as usize])
                    } else {
                        String::new()
                    };
                    let length = text.chars().count();
                    return Ok(json!({"status": "success", "text": text, "length": length}));
                }
                if (-n as usize) <= buf_len {
                    break;
                }
                buf_len = (-n) as usize;
            }
            Ok(json!({"status": "success", "text": "", "length": 0}))
        }

        pub fn capture_screen(&self, params: &Value) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let backend = params
                .get("backend")
                .and_then(|v| v.as_str())
                .unwrap_or("gdi");
            if !matches!(backend, "gdi" | "wgc" | "dxgi") {
                return Err(format!("Unsupported capture backend: {}", backend));
            }
            let region = params
                .get("region")
                .and_then(|v| v.as_array())
                .and_then(|a| {
                    if a.len() == 4 {
                        Some((
                            a[0].as_i64()? as i32,
                            a[1].as_i64()? as i32,
                            a[2].as_i64()? as i32,
                            a[3].as_i64()? as i32,
                        ))
                    } else {
                        None
                    }
                });
            if region.is_some() && backend != "gdi" {
                return Err("A region requires the GDI backend".into());
            }

            let (x, y, w, h) = if let Some(r) = region {
                r
            } else {
                let monitors = self.get_monitors()?;
                let list = monitors.as_array().ok_or("No monitors returned")?;
                if list.is_empty() {
                    return Err("No monitors available".into());
                }
                let mon = if let Some(idx) = params.get("monitor_index").and_then(|v| v.as_u64()) {
                    list.get(idx as usize).ok_or("Unknown monitor index")?
                } else {
                    list.iter()
                        .find(|m| m.get("primary").and_then(|v| v.as_bool()) == Some(true))
                        .unwrap_or(&list[0])
                };
                (
                    mon.get("left").and_then(|v| v.as_i64()).unwrap_or(0) as i32,
                    mon.get("top").and_then(|v| v.as_i64()).unwrap_or(0) as i32,
                    mon.get("width").and_then(|v| v.as_i64()).unwrap_or(1920) as i32,
                    mon.get("height").and_then(|v| v.as_i64()).unwrap_or(1080) as i32,
                )
            };

            if w <= 0
                || h <= 0
                || w > 16384
                || h > 16384
                || (w as i64) * (h as i64) > 33_554_432
                || x.abs() > 131072
                || y.abs() > 131072
            {
                return Err("Invalid capture bounds".into());
            }

            let lib = self.require_lib()?;
            let buf_bytes = (w as usize) * (h as usize) * 4;
            let mut bgra = vec![0u8; buf_bytes];
            let copied = if backend == "gdi" {
                let f: FnCaptureGdi = unsafe { lib.sym(b"jarvis_capture_screen_bgra\0")? };
                unsafe { f(x, y, w, h, bgra.as_mut_ptr(), buf_bytes as i32) }
            } else {
                let f: FnCaptureMon = unsafe { lib.sym(b"jarvis_capture_monitor\0")? };
                let code = if backend == "dxgi" { 1 } else { 2 };
                unsafe { f(x, y, w, h, bgra.as_mut_ptr(), buf_bytes as i32, code) }
            };
            if copied != buf_bytes as i32 {
                return Err(format!("Native screen capture failed (code {})", copied));
            }

            // Convert BGRA -> RGB and encode PNG
            let mut rgb = Vec::with_capacity((w as usize) * (h as usize) * 3);
            for px in bgra.chunks_exact(4) {
                rgb.push(px[2]);
                rgb.push(px[1]);
                rgb.push(px[0]);
            }
            let mut png_bytes: Vec<u8> = Vec::new();
            {
                let mut encoder = png::Encoder::new(&mut png_bytes, w as u32, h as u32);
                encoder.set_color(png::ColorType::Rgb);
                encoder.set_depth(png::BitDepth::Eight);
                let mut writer = encoder
                    .write_header()
                    .map_err(|e| format!("PNG header error: {}", e))?;
                writer
                    .write_image_data(&rgb)
                    .map_err(|e| format!("PNG encode error: {}", e))?;
            }
            let size_bytes = png_bytes.len();
            let b64 = BASE64.encode(&png_bytes);
            Ok(json!({
                "status": "success",
                "bounds": {"x": x, "y": y, "width": w, "height": h},
                "size_bytes": size_bytes,
                "image_b64": b64,
                "image_base64": b64,
                "width": w,
                "height": h,
            }))
        }

        pub fn type_text(&self, params: &Value) -> Result<Value, String> {
            let text = params
                .get("text")
                .and_then(|v| v.as_str())
                .ok_or("text is required")?;
            if text.is_empty() {
                return Err("text cannot be empty".into());
            }
            if self
                .typing_active
                .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
                .is_err()
            {
                return Err("Typing session is already active".into());
            }
            self.typing_paused.store(false, Ordering::SeqCst);
            self.typing_cancelled.store(false, Ordering::SeqCst);

            let res = self.run_typing_session(text, params);
            self.typing_active.store(false, Ordering::SeqCst);
            res
        }

        fn run_typing_session(&self, text: &str, params: &Value) -> Result<Value, String> {
            let profile = params
                .get("profile")
                .and_then(|v| v.as_str())
                .unwrap_or("natural")
                .to_string();
            let wpm = params
                .get("wpm")
                .and_then(|v| v.as_f64())
                .unwrap_or_else(|| match profile.as_str() {
                    "slow" => 35.0,
                    "fast" => 110.0,
                    "turbo" => 300.0,
                    _ => 65.0,
                })
                .clamp(10.0, 600.0);
            let char_delay_ms = (60_000.0 / (wpm * 5.0)).clamp(1.0, 1200.0);
            let sentence_pause_ms = params
                .get("sentence_pause_ms")
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0)
                .clamp(0.0, 3000.0);
            let paragraph_pause_ms = params
                .get("paragraph_pause_ms")
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0)
                .clamp(0.0, 5000.0);

            let exp_hwnd = params.get("expected_hwnd").and_then(|v| v.as_u64());
            let exp_pid = params.get("expected_pid").and_then(|v| v.as_u64());
            let exp_proc = params.get("expected_process").and_then(|v| v.as_str());
            let exp_title = params.get("expected_title").and_then(|v| v.as_str());
            let exp_focus = params.get("expected_focus_id").and_then(|v| v.as_str());

            let (valid, reason, fg) = self.verify_target(exp_hwnd, exp_pid, exp_proc, exp_title);
            if !valid {
                let mut st = TypingState {
                    session_id: new_session_id(),
                    state: "error".into(),
                    profile,
                    error: Some(reason.clone()),
                    ..Default::default()
                };
                if let Ok(mut g) = self.typing_state.lock() {
                    *g = st.clone();
                }
                st.error = Some(reason);
                return Ok(st.to_json());
            }
            let pinned_hwnd = fg.get("hwnd").and_then(|v| v.as_u64());
            let pinned_pid = fg.get("pid").and_then(|v| v.as_u64());
            let pinned_focus = exp_focus
                .map(|s| s.to_string())
                .or_else(|| {
                    fg.get("focus_id")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string())
                })
                .unwrap_or_default();
            if let Some(req_focus) = exp_focus {
                let cur_focus = fg.get("focus_id").and_then(|v| v.as_str()).unwrap_or("");
                if !req_focus.is_empty() && cur_focus != req_focus {
                    return Ok(json!({
                        "state": "error",
                        "error": "Focused UI element changed before typing started"
                    }));
                }
            }

            let process = fg["process"]
                .as_str()
                .unwrap_or_default()
                .to_ascii_lowercase();
            if matches!(
                process.as_str(),
                "cmd.exe"
                    | "powershell.exe"
                    | "pwsh.exe"
                    | "windowsterminal.exe"
                    | "conhost.exe"
                    | "wsl.exe"
                    | "mintty.exe"
                    | "bash.exe"
                    | "code.exe"
            ) || text.chars().any(|c| {
                c.is_control() && !(process == "notepad.exe" && matches!(c, '\t' | '\n' | '\r'))
            }) {
                return Err(
                    "Use a supported editor. Remote multiline typing requires Notepad.".into(),
                );
            }
            let chars: Vec<char> = text.replace("\r\n", "\n").chars().collect();
            let total = chars.len();
            let session_id = new_session_id();
            let target_process = fg
                .get("process")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let target_title = fg
                .get("title")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();

            if let Ok(mut g) = self.typing_state.lock() {
                *g = TypingState {
                    session_id: session_id.clone(),
                    state: "typing".into(),
                    profile: profile.clone(),
                    chars_typed: 0,
                    total_chars: total,
                    progress_pct: 0.0,
                    target_process: target_process.clone(),
                    target_title: target_title.clone(),
                    error: None,
                };
            }

            let lib = self.require_lib()?;
            let f_unit: FnUtf16Unit = unsafe { lib.sym(b"jarvis_send_utf16_unit\0")? };
            let f_pair: FnSurrogatePair =
                unsafe { lib.sym(b"jarvis_send_utf16_surrogate_pair\0")? };
            let f_vk: FnVirtualKey = unsafe { lib.sym(b"jarvis_send_virtual_key\0")? };

            let mut typed: usize = 0;
            let mut final_state = "completed".to_string();
            let mut final_error: Option<String> = None;

            for ch in &chars {
                while self.typing_paused.load(Ordering::SeqCst) {
                    if self.is_emergency_stopped() || self.typing_cancelled.load(Ordering::SeqCst) {
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(25));
                }
                if self.is_emergency_stopped() {
                    final_state = "emergency_stopped".into();
                    final_error = Some("Emergency stop triggered".into());
                    break;
                }
                if self.typing_cancelled.load(Ordering::SeqCst) {
                    final_state = "cancelled".into();
                    break;
                }

                // Re-verify the approved UIA target before every Unicode scalar.
                {
                    let (ok, err, cur_fg) =
                        self.verify_target(pinned_hwnd, pinned_pid, exp_proc, exp_title);
                    if !ok {
                        final_state = "error".into();
                        final_error = Some(err);
                        break;
                    }
                    if !pinned_focus.is_empty() {
                        let cur_fid = cur_fg
                            .get("focus_id")
                            .and_then(|v| v.as_str())
                            .unwrap_or("");
                        if cur_fid != pinned_focus {
                            final_state = "error".into();
                            final_error = Some("Focused UI control changed mid-typing".into());
                            break;
                        }
                    }
                }

                let sent = {
                    let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
                    if self.is_emergency_stopped() || self.typing_cancelled.load(Ordering::SeqCst) {
                        final_state = "cancelled".into();
                        break;
                    }
                    match *ch {
                        '\n' => unsafe { f_vk(0x0D, 0) != 0 && f_vk(0x0D, 1) != 0 },
                        '\t' => unsafe { f_vk(0x09, 0) != 0 && f_vk(0x09, 1) != 0 },
                        '\r' => true,
                        other => {
                            let mut enc = [0u16; 2];
                            let slice = other.encode_utf16(&mut enc);
                            if slice.len() == 1 {
                                unsafe { f_unit(slice[0]) != 0 }
                            } else {
                                unsafe { f_pair(slice[0], slice[1]) != 0 }
                            }
                        }
                    }
                };
                if !sent {
                    final_state = "error".into();
                    final_error = Some("Win32 SendInput failed while typing".into());
                    break;
                }

                typed += 1;
                if let Ok(mut g) = self.typing_state.lock() {
                    g.chars_typed = typed;
                    g.progress_pct = if total > 0 {
                        ((typed as f64 / total as f64) * 100.0 * 10.0).round() / 10.0
                    } else {
                        100.0
                    };
                }

                let extra = if *ch == '\n' {
                    paragraph_pause_ms
                } else if matches!(*ch, '.' | '!' | '?') {
                    sentence_pause_ms
                } else {
                    0.0
                };
                let sleep_ms = char_delay_ms + extra;
                if sleep_ms > 0.5 {
                    std::thread::sleep(Duration::from_millis(sleep_ms as u64));
                }
            }

            let snapshot = {
                let mut g = self
                    .typing_state
                    .lock()
                    .map_err(|_| "Typing lock poisoned")?;
                g.state = final_state;
                g.chars_typed = typed;
                g.progress_pct = if total > 0 {
                    ((typed as f64 / total as f64) * 100.0 * 10.0).round() / 10.0
                } else {
                    100.0
                };
                g.error = final_error;
                g.to_json()
            };
            Ok(snapshot)
        }

        pub fn pause_typing(&self) -> Value {
            self.typing_paused.store(true, Ordering::SeqCst);
            if let Ok(mut g) = self.typing_state.lock() {
                if g.state == "typing" {
                    g.state = "paused".into();
                }
                return g.to_json();
            }
            TypingState::default().to_json()
        }

        pub fn resume_typing(&self) -> Value {
            self.typing_paused.store(false, Ordering::SeqCst);
            if let Ok(mut g) = self.typing_state.lock() {
                if g.state == "paused" {
                    g.state = "typing".into();
                }
                return g.to_json();
            }
            TypingState::default().to_json()
        }

        pub fn cancel_typing(&self) -> Value {
            self.typing_cancelled.store(true, Ordering::SeqCst);
            self.typing_paused.store(false, Ordering::SeqCst);
            if let Ok(mut g) = self.typing_state.lock() {
                if g.state == "typing" || g.state == "paused" {
                    g.state = "cancelled".into();
                }
                return g.to_json();
            }
            TypingState::default().to_json()
        }

        pub fn emergency_stop(&self) -> Value {
            self.emergency_stopped.store(true, Ordering::SeqCst);
            self.typing_cancelled.store(true, Ordering::SeqCst);
            self.typing_paused.store(false, Ordering::SeqCst);
            let typing = self
                .typing_state
                .lock()
                .map(|mut g| {
                    if g.state == "typing" || g.state == "paused" {
                        g.state = "emergency_stopped".into();
                    }
                    g.to_json()
                })
                .unwrap_or_else(|_| TypingState::default().to_json());
            json!({
                "status": "success",
                "emergency_stopped": true,
                "typing": typing
            })
        }

        pub fn emergency_reset(&self) -> Value {
            self.emergency_stopped.store(false, Ordering::SeqCst);
            json!({
                "status": "success",
                "emergency_stopped": false
            })
        }
    }

    fn new_session_id() -> String {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        format!("pc-{:x}", nanos)
    }

    fn resolve_vk(key: &str) -> Option<u16> {
        let k = key.trim().to_lowercase();
        let vk = match k.as_str() {
            "enter" | "return" => 0x0D,
            "tab" => 0x09,
            "backspace" => 0x08,
            "escape" | "esc" => 0x1B,
            "space" => 0x20,
            "left" => 0x25,
            "up" => 0x26,
            "right" => 0x27,
            "down" => 0x28,
            "delete" | "del" => 0x2E,
            "home" => 0x24,
            "end" => 0x23,
            "pageup" => 0x21,
            "pagedown" => 0x22,
            "ctrl" | "control" => 0x11,
            "alt" => 0x12,
            "shift" => 0x10,
            "win" => 0x5B,
            "f1" => 0x70,
            "f2" => 0x71,
            "f3" => 0x72,
            "f4" => 0x73,
            "f5" => 0x74,
            "f6" => 0x75,
            "f7" => 0x76,
            "f8" => 0x77,
            "f9" => 0x78,
            "f10" => 0x79,
            "f11" => 0x7A,
            "f12" => 0x7B,
            _ => {
                if k.len() == 1 {
                    let b = k.as_bytes()[0];
                    if b.is_ascii_lowercase() {
                        return Some((b - b'a' + b'A') as u16);
                    }
                    if b.is_ascii_digit() {
                        return Some(b as u16);
                    }
                }
                return None;
            }
        };
        Some(vk)
    }

    static ENGINE: OnceLock<NativeEngine> = OnceLock::new();

    pub fn engine(app: &AppHandle) -> &'static NativeEngine {
        ENGINE.get_or_init(|| {
            let mut candidates: Vec<PathBuf> = Vec::new();
            if let Ok(res_dir) = app.path().resource_dir() {
                candidates.push(res_dir.join("resources").join("jarvis_desktop.dll"));
            }
            NativeEngine::new(candidates)
        })
    }

    fn verify_binding(eng: &NativeEngine, action: &str, params: &Value) -> Result<(), String> {
        let hwnd = params["expected_hwnd"]
            .as_u64()
            .filter(|v| *v > 0)
            .ok_or("Missing approved window")?;
        let pid = params["expected_pid"]
            .as_u64()
            .filter(|v| *v > 0)
            .ok_or("Missing approved process")?;
        let process = params["expected_process"]
            .as_str()
            .filter(|v| !v.is_empty())
            .ok_or("Missing process name")?;
        if eng.is_emergency_stopped() {
            return Err("Emergency stop is active".into());
        }
        if action.starts_with("desktop_window_") {
            let windows = eng.enumerate_windows()?;
            if params["hwnd"] != hwnd
                || !windows.as_array().is_some_and(|list| {
                    list.iter().any(|win| {
                        win["hwnd"] == hwnd
                            && win["pid"] == pid
                            && win["process"] == process
                            && win["elevated"] == false
                    })
                })
            {
                return Err("Approved window changed".into());
            }
            return Ok(());
        }
        let focus = params["expected_focus_id"]
            .as_str()
            .filter(|v| !v.is_empty())
            .ok_or("Missing approved focus")?;
        let (ok, _, current) = eng.verify_target(
            Some(hwnd),
            Some(pid),
            Some(process),
            params["expected_title"].as_str(),
        );
        if !ok || current["focus_id"] != focus {
            return Err("Approved input target changed".into());
        }
        if action == "desktop_mouse" {
            use windows_sys::Win32::Foundation::POINT;
            use windows_sys::Win32::UI::WindowsAndMessaging::{
                GetAncestor, WindowFromPoint, GA_ROOT,
            };
            let check = |x: i32, y: i32| -> Result<(), String> {
                if x.unsigned_abs() > 131072 || y.unsigned_abs() > 131072 {
                    return Err("Pointer out of range".into());
                }
                // Only target the approved top-level window, even on multi-monitor desktops.
                let root = unsafe { GetAncestor(WindowFromPoint(POINT { x, y }), GA_ROOT) };
                if root as usize as u64 != hwnd {
                    return Err("Pointer outside approved window".into());
                }
                Ok(())
            };
            let pair = |x: &str, y: &str| -> Result<(i32, i32), String> {
                let coord = |k: &str| {
                    params[k]
                        .as_i64()
                        .and_then(|v| i32::try_from(v).ok())
                        .ok_or_else(|| "Invalid coordinate".to_string())
                };
                Ok((coord(x)?, coord(y)?))
            };
            match params["action"].as_str() {
                Some("uia_click") if params["hwnd"] != hwnd => {
                    return Err("UIA target differs".into())
                }
                Some("uia_click") => (),
                Some("drag" | "drag_select") => {
                    let (sx, sy) = if params["start_x"].is_null() && params["start_y"].is_null() {
                        eng.get_cursor_pos()?
                    } else {
                        pair("start_x", "start_y")?
                    };
                    let (ex, ey) = pair("end_x", "end_y")?;
                    check(sx, sy)?;
                    check(ex, ey)?;
                }
                _ => {
                    let (x, y) = if params["x"].is_null() && params["y"].is_null() {
                        eng.get_cursor_pos()?
                    } else {
                        pair("x", "y")?
                    };
                    check(x, y)?;
                }
            }
        }
        Ok(())
    }

    pub fn dispatch(app: &AppHandle, action: &str, params: &Value) -> Result<Value, String> {
        if std::env::var("JARVIS_DESKTOP_RELAY").as_deref() != Ok("1") {
            return Err("Desktop relay is disabled on this PC".into());
        }
        let eng = engine(app);
        // Hold exclusive ownership across local consent and the entire input operation.
        // Pause, cancellation and emergency stop must remain reachable while typing.
        static OWNER: Mutex<()> = Mutex::new(());
        let input = matches!(
            action,
            "desktop_type"
                | "desktop_hotkey"
                | "desktop_mouse"
                | "desktop_window_activate"
                | "desktop_window_position"
                | "desktop_window_close"
        );
        let _owner = if input {
            Some(OWNER.try_lock().map_err(|_| "Desktop input busy")?)
        } else {
            None
        };
        if input
            || matches!(
                action,
                "desktop_screenshot"
                    | "desktop_clipboard"
                    | "desktop_uia"
                    | "desktop_emergency_reset"
            )
        {
            crate::consent::confirm(action, &[("Request", &params.to_string())])?;
        }
        if input {
            verify_binding(eng, action, params)?;
        }
        let result: Result<Value, String> = match action {
            "desktop_status" => Ok(eng.status()),
            "desktop_windows" => eng.enumerate_windows().map(|windows| {
                let count = windows.as_array().map(|a| a.len()).unwrap_or(0);
                json!({"status": "success", "available": true, "count": count, "windows": windows})
            }),
            "desktop_uia" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                let depth = params
                    .get("max_depth")
                    .and_then(|v| v.as_i64())
                    .unwrap_or(3) as i32;
                let focused = eng.get_focused_element().unwrap_or_else(|_| json!({}));
                eng.inspect_uia_tree(hwnd, depth).map(|elements| {
                    let count = elements.as_array().map(|a| a.len()).unwrap_or(0);
                    json!({
                        "status": "success",
                        "available": true,
                        "focused": focused,
                        "elements": elements,
                        "count": count
                    })
                })
            }
            "desktop_verify_target" => {
                let exp_hwnd = params.get("expected_hwnd").and_then(|v| v.as_u64());
                let exp_pid = params.get("expected_pid").and_then(|v| v.as_u64());
                let exp_proc = params.get("expected_process").and_then(|v| v.as_str());
                let exp_title = params.get("expected_title").and_then(|v| v.as_str());
                let (valid, reason, target) =
                    eng.verify_target(exp_hwnd, exp_pid, exp_proc, exp_title);
                Ok(json!({
                    "status": "success",
                    "valid": valid,
                    "reason": reason,
                    "target": target
                }))
            }
            "desktop_type" => eng.type_text(params),
            "desktop_pause" => Ok(eng.pause_typing()),
            "desktop_resume" => Ok(eng.resume_typing()),
            "desktop_cancel" => Ok(eng.cancel_typing()),
            "desktop_emergency_stop" => Ok(eng.emergency_stop()),
            "desktop_emergency_reset" => Ok(eng.emergency_reset()),
            "desktop_window_activate" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                if hwnd == 0 {
                    Err("hwnd is required".into())
                } else {
                    eng.activate_window(hwnd)
                }
            }
            "desktop_window_position" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                let x = params.get("x").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                let y = params.get("y").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                let w = params.get("width").and_then(|v| v.as_i64()).unwrap_or(1024) as i32;
                let h = params.get("height").and_then(|v| v.as_i64()).unwrap_or(768) as i32;
                eng.position_window(hwnd, x, y, w, h)
            }
            "desktop_window_close" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                eng.close_window(hwnd)
            }
            "desktop_screenshot" => eng.capture_screen(params),
            "desktop_mouse" => eng.mouse_action(params),
            "desktop_hotkey" => {
                let keys: Vec<String> = params
                    .get("keys")
                    .and_then(|v| v.as_array())
                    .map(|arr| {
                        arr.iter()
                            .filter_map(|x| x.as_str().map(|s| s.to_string()))
                            .collect()
                    })
                    .unwrap_or_default();
                eng.send_hotkey(&keys)
            }
            "desktop_cursor" => eng
                .get_cursor_pos()
                .map(|(x, y)| json!({"status": "success", "x": x, "y": y})),
            "desktop_clipboard" => eng.read_clipboard(),
            _ => Err(format!("Unsupported desktop companion action: {}", action)),
        };

        result
    }
}

#[tauri::command]
pub async fn desktop_native_action(
    app: AppHandle,
    action: String,
    params: Value,
) -> Result<Value, String> {
    #[cfg(target_os = "windows")]
    {
        let app_clone = app.clone();
        tokio::task::spawn_blocking(move || win_ffi::dispatch(&app_clone, &action, &params))
            .await
            .map_err(|_| "Desktop native worker stopped".to_string())?
    }

    #[cfg(not(target_os = "windows"))]
    {
        let _ = (app, action, params);
        Ok(json!({
            "status": "error",
            "error": "Native Win32 desktop companion is only supported on Windows."
        }))
    }
}
