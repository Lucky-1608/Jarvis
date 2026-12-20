//! Pure-Rust Win32 Desktop Control Bridge for Jarvis Tauri Companion.
//!
//! Replaces the legacy C++ `jarvis_desktop.dll` completely with pure-Rust Win32 APIs
//! (`win32_native.rs`), monotonic stale-action fencing (`authority.rs`), local hard-deny
//! safety & zero-RTT instant commands (`gate.rs`), LIFO held-input release, and
//! FrameGuard single-app masking + ROI change-gated screen capture (`frame_guard.rs`).

use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::AppHandle;

static RELAY_ENABLED: OnceLock<AtomicBool> = OnceLock::new();

fn relay_flag() -> &'static AtomicBool {
    RELAY_ENABLED.get_or_init(|| {
        AtomicBool::new(std::env::var("JARVIS_DESKTOP_RELAY").as_deref() == Ok("1"))
    })
}

pub fn is_relay_enabled() -> bool {
    relay_flag().load(Ordering::SeqCst)
}

pub fn set_relay_enabled_from_tray(enabled: bool) -> bool {
    relay_flag().store(enabled, Ordering::SeqCst);
    if !enabled {
        let _ = crate::authority::global_authority().bump_generation();
        #[cfg(target_os = "windows")]
        let _ = crate::win32_native::imp::release_all_held_inputs();
    }
    enabled
}

pub fn set_relay_enabled_with_consent(enabled: bool) -> Result<bool, String> {
    if enabled && !is_relay_enabled() {
        crate::consent::confirm(
            "Enable Pure-Rust Desktop Relay on this Windows PC for your connected Jarvis server",
            &[("Scope", "Window telemetry + consent-gated input and screen capture")],
        )?;
    }
    Ok(set_relay_enabled_from_tray(enabled))
}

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
mod rust_desktop {
    use super::*;
    use crate::authority::global_authority;
    use crate::gate::{check_command_text, check_hotkey, check_password_blackout, match_instant_local, LocalInstantAction};
    use crate::win32_native::imp as win32;

    pub struct RustDesktopEngine {
        io_lock: Mutex<()>,
        emergency_stopped: AtomicBool,
        typing_paused: AtomicBool,
        typing_cancelled: AtomicBool,
        typing_active: AtomicBool,
        typing_state: Mutex<TypingState>,
        last_mouse_status: Mutex<Value>,
    }

    impl RustDesktopEngine {
        pub fn new() -> Self {
            win32::init_dpi();
            Self {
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

        pub fn is_emergency_stopped(&self) -> bool {
            self.emergency_stopped.load(Ordering::SeqCst)
        }

        fn set_mouse_status(&self, val: Value) {
            if let Ok(mut g) = self.last_mouse_status.lock() {
                *g = val;
            }
        }

        pub fn status(&self) -> Value {
            let foreground = win32::foreground_window().unwrap_or_else(|_| json!({}));
            let focused = win32::focused_element_info();
            let monitors = win32::get_monitors_info();
            let cursor = win32::get_cursor_pos()
                .map(|(x, y)| json!({"x": x, "y": y}))
                .unwrap_or_else(|_| json!({"x": 0, "y": 0}));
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
            let fg_hwnd = foreground
                .get("hwnd")
                .and_then(|v| v.as_u64())
                .unwrap_or_else(win32::foreground_hwnd_u64);
            let focus_id = focused
                .get("focus_id")
                .and_then(|v| v.as_str())
                .unwrap_or("");
            let epoch = global_authority().observe_scene(fg_hwnd, focus_id);

            json!({
                "status": "success",
                "native_engine_available": true,
                "backend_mode": "pure_rust_win32",
                "platform": "win32",
                "transport": "pc_companion",
                "emergency_stopped": self.is_emergency_stopped(),
                "epoch": epoch.to_json(),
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
            let mut fg = match win32::foreground_window() {
                Ok(v) => v,
                Err(e) => return (false, format!("Foreground unavailable: {}", e), json!({})),
            };
            let hwnd = fg.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
            let pid = fg.get("pid").and_then(|v| v.as_u64()).unwrap_or(0);
            let process = fg.get("process").and_then(|v| v.as_str()).unwrap_or("");
            let title = fg.get("title").and_then(|v| v.as_str()).unwrap_or("");
            let elevated = fg.get("elevated").and_then(|v| v.as_bool()).unwrap_or(true);

            if elevated {
                return (
                    false,
                    format!("Target window '{}' is elevated (UIPI blocked)", process),
                    fg,
                );
            }
            if let Some(exp) = expected_hwnd {
                if hwnd != exp {
                    return (
                        false,
                        format!("Foreground HWND changed (expected {}, got {})", exp, hwnd),
                        fg,
                    );
                }
            }
            if let Some(exp) = expected_pid {
                if pid != exp {
                    return (
                        false,
                        format!("Foreground PID changed (expected {}, got {})", exp, pid),
                        fg,
                    );
                }
            }
            if let Some(exp) = expected_process {
                if !exp.is_empty() && !process.eq_ignore_ascii_case(exp) {
                    return (
                        false,
                        format!("Foreground process mismatch (expected {}, got {})", exp, process),
                        fg,
                    );
                }
            }
            if let Some(sub) = expected_title_substr {
                if !sub.is_empty() && !title.to_lowercase().contains(&sub.to_lowercase()) {
                    return (
                        false,
                        format!("Foreground title does not contain '{}'", sub),
                        fg,
                    );
                }
            }

            let focused = win32::focused_element_info();
            let avail = focused.get("available").and_then(|v| v.as_bool()).unwrap_or(false);
            let enabled = focused.get("enabled").and_then(|v| v.as_bool()).unwrap_or(false);
            let is_password = focused.get("is_password").and_then(|v| v.as_bool());
            let focus_id = focused.get("focus_id").and_then(|v| v.as_str()).unwrap_or("");

            if !avail || !enabled || focus_id.is_empty() {
                return (false, "Cannot verify focused control".into(), fg);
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
            if let Ok(fg2) = win32::foreground_window() {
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
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            win32::activate_window(hwnd)?;
            Ok(json!({"status": "success", "action": "activate", "hwnd": hwnd, "backend": "rust_win32"}))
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
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            win32::position_window(hwnd, x, y, width, height)?;
            Ok(json!({"status": "success", "action": "position", "hwnd": hwnd, "backend": "rust_win32"}))
        }

        pub fn close_window(&self, hwnd: u64) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            win32::close_window(hwnd)?;
            Ok(json!({"status": "success", "action": "close", "hwnd": hwnd, "backend": "rust_win32"}))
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
            let btn_code: u8 = match button_str.as_str() {
                "left" => 0,
                "right" => 1,
                "middle" => 2,
                _ => return Err(format!("Invalid mouse button: {}", button_str)),
            };
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;

            match action {
                "move" => {
                    let x = params.get("x").and_then(|v| v.as_i64()).ok_or("x required")? as i32;
                    let y = params.get("y").and_then(|v| v.as_i64()).ok_or("y required")? as i32;
                    if x.abs() > 131072 || y.abs() > 131072 {
                        return Err("Coordinates out of range".into());
                    }
                    win32::move_mouse(x, y)?;
                    self.set_mouse_status(json!({"action": "move", "x": x, "y": y, "status": "ok"}));
                    Ok(json!({"action": "move", "x": x, "y": y, "status": "success", "backend": "rust_win32"}))
                }
                "smooth_move" => {
                    let x = params.get("x").and_then(|v| v.as_i64()).ok_or("x required")? as i32;
                    let y = params.get("y").and_then(|v| v.as_i64()).ok_or("y required")? as i32;
                    if x.abs() > 131072 || y.abs() > 131072 {
                        return Err("Coordinates out of range".into());
                    }
                    let dur_ms = (params
                        .get("duration")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.25)
                        .clamp(0.0, 5.0)
                        * 1000.0) as u64;
                    win32::smooth_move_mouse(x, y, dur_ms)?;
                    self.set_mouse_status(json!({"action": "smooth_move", "x": x, "y": y, "status": "ok"}));
                    Ok(json!({"action": "smooth_move", "x": x, "y": y, "status": "success", "backend": "rust_win32"}))
                }
                "click" => {
                    let (cx, cy) = win32::get_cursor_pos()?;
                    let x = params.get("x").and_then(|v| v.as_i64()).map(|v| v as i32).unwrap_or(cx);
                    let y = params.get("y").and_then(|v| v.as_i64()).map(|v| v as i32).unwrap_or(cy);
                    let clicks = params.get("clicks").and_then(|v| v.as_u64()).unwrap_or(1).clamp(1, 3) as u32;
                    win32::mouse_click(x, y, btn_code, clicks)?;
                    self.set_mouse_status(json!({
                        "action": "click", "x": x, "y": y, "button": button_str, "clicks": clicks, "status": "ok"
                    }));
                    Ok(json!({
                        "action": "click", "x": x, "y": y, "button": button_str, "clicks": clicks, "status": "success", "backend": "rust_win32"
                    }))
                }
                "scroll" => {
                    let clicks = (params.get("clicks").and_then(|v| v.as_i64()).unwrap_or(-3) as i32).clamp(-100, 100);
                    win32::mouse_scroll(clicks)?;
                    self.set_mouse_status(json!({"action": "scroll", "clicks": clicks, "status": "ok"}));
                    Ok(json!({"action": "scroll", "clicks": clicks, "status": "success", "backend": "rust_win32"}))
                }
                "drag" | "drag_select" => {
                    let (cur_x, cur_y) = win32::get_cursor_pos()?;
                    let sx = params.get("start_x").and_then(|v| v.as_i64()).map(|v| v as i32).unwrap_or(cur_x);
                    let sy = params.get("start_y").and_then(|v| v.as_i64()).map(|v| v as i32).unwrap_or(cur_y);
                    let ex = params.get("end_x").or_else(|| params.get("x")).and_then(|v| v.as_i64()).ok_or("end_x required")? as i32;
                    let ey = params.get("end_y").or_else(|| params.get("y")).and_then(|v| v.as_i64()).ok_or("end_y required")? as i32;
                    let dur_ms = (params
                        .get("duration")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.25)
                        .clamp(0.05, 5.0)
                        * 1000.0) as u64;
                    win32::move_mouse(sx, sy)?;
                    std::thread::sleep(Duration::from_millis(10));
                    win32::mouse_button(btn_code, true)?;
                    let mv = win32::smooth_move_mouse(ex, ey, dur_ms);
                    let _ = win32::release_all_held_inputs();
                    mv?;
                    self.set_mouse_status(json!({
                        "action": "drag_select", "start_x": sx, "start_y": sy, "x": ex, "y": ey, "button": button_str, "status": "ok"
                    }));
                    Ok(json!({
                        "action": "drag_select", "start_x": sx, "start_y": sy, "x": ex, "y": ey, "button": button_str, "status": "success", "backend": "rust_win32"
                    }))
                }
                "uia_click" => {
                    let name = params
                        .get("element_name")
                        .or_else(|| params.get("name"))
                        .and_then(|v| v.as_str())
                        .ok_or("element_name is required for uia_click")?;
                    let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                    let clicks = params.get("clicks").and_then(|v| v.as_u64()).unwrap_or(1).clamp(1, 3) as u32;
                    let res = win32::click_child_control(hwnd, name, btn_code, clicks)?;
                    self.set_mouse_status(json!({"action": "uia_click", "target": name, "status": "ok"}));
                    Ok(res)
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
            let gate = check_hotkey(keys);
            if !gate.allowed {
                return Err(gate.reason);
            }
            let mut vks = Vec::with_capacity(keys.len());
            for k in keys {
                let vk = resolve_vk(k).ok_or_else(|| format!("Unknown key: {}", k))?;
                vks.push(vk);
            }
            let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
            let mut ok = true;
            for vk in &vks {
                if self.is_emergency_stopped() || win32::send_vk(*vk, false).is_err() {
                    ok = false;
                    break;
                }
            }
            let _ = win32::release_all_held_inputs();
            if !ok {
                return Err("Pure-Rust hotkey dispatch failed".into());
            }
            Ok(json!({"action": "hotkey", "keys": keys, "status": "success", "backend": "rust_win32"}))
        }

        pub fn read_clipboard(&self) -> Result<Value, String> {
            let focused = win32::focused_element_info();
            let is_pw = focused.get("is_password").and_then(|v| v.as_bool()).unwrap_or(false);
            let pw_gate = check_password_blackout(is_pw, "desktop_clipboard");
            if !pw_gate.allowed {
                return Err(pw_gate.reason);
            }
            let text = win32::read_clipboard_text()?;
            let length = text.chars().count();
            Ok(json!({"status": "success", "text": text, "length": length, "backend": "rust_win32"}))
        }

        pub fn capture_screen(&self, params: &Value) -> Result<Value, String> {
            if self.is_emergency_stopped() {
                return Err("Emergency stop is active".into());
            }
            let focused = win32::focused_element_info();
            let is_pw = focused.get("is_password").and_then(|v| v.as_bool()).unwrap_or(false);
            let pw_gate = check_password_blackout(is_pw, "desktop_screenshot");
            if !pw_gate.allowed {
                return Err(pw_gate.reason);
            }
            // Translate optional [x, y, w, h] region array into flat x/y/width/height params
            let mut normalized = params.clone();
            if let Some(arr) = params.get("region").and_then(|v| v.as_array()) {
                if arr.len() == 4 {
                    if let Some(obj) = normalized.as_object_mut() {
                        obj.insert("x".into(), arr[0].clone());
                        obj.insert("y".into(), arr[1].clone());
                        obj.insert("width".into(), arr[2].clone());
                        obj.insert("height".into(), arr[3].clone());
                    }
                }
            }
            win32::capture_guarded_png(&normalized)
        }

        pub fn type_text(&self, params: &Value) -> Result<Value, String> {
            let text = params.get("text").and_then(|v| v.as_str()).ok_or("text is required")?;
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
            let profile = params.get("profile").and_then(|v| v.as_str()).unwrap_or("natural").to_string();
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
            let sentence_pause_ms = params.get("sentence_pause_ms").and_then(|v| v.as_f64()).unwrap_or(0.0).clamp(0.0, 3000.0);
            let paragraph_pause_ms = params.get("paragraph_pause_ms").and_then(|v| v.as_f64()).unwrap_or(0.0).clamp(0.0, 5000.0);

            let exp_hwnd = params.get("expected_hwnd").and_then(|v| v.as_u64());
            let exp_pid = params.get("expected_pid").and_then(|v| v.as_u64());
            let exp_proc = params.get("expected_process").and_then(|v| v.as_str());
            let exp_title = params.get("expected_title").and_then(|v| v.as_str());

            let (ok, err, fg) = self.verify_target(exp_hwnd, exp_pid, exp_proc, exp_title);
            if !ok {
                return Ok(json!({"state": "error", "error": err}));
            }
            let pinned_hwnd = fg.get("hwnd").and_then(|v| v.as_u64());
            let pinned_pid = fg.get("pid").and_then(|v| v.as_u64());
            let pinned_focus = fg.get("focus_id").and_then(|v| v.as_str()).unwrap_or("").to_string();

            let process = fg["process"].as_str().unwrap_or_default().to_ascii_lowercase();
            if matches!(
                process.as_str(),
                "cmd.exe" | "powershell.exe" | "pwsh.exe" | "windowsterminal.exe" | "conhost.exe" | "wsl.exe" | "mintty.exe" | "bash.exe" | "code.exe"
            ) || text.chars().any(|c| c.is_control() && !(process == "notepad.exe" && matches!(c, '\t' | '\n' | '\r')))
            {
                return Err("Use a supported editor. Remote multiline typing requires Notepad.".into());
            }

            let chars: Vec<char> = text.replace("\r\n", "\n").chars().collect();
            let total = chars.len();
            let session_id = new_session_id();
            let target_process = fg.get("process").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let target_title = fg.get("title").and_then(|v| v.as_str()).unwrap_or("").to_string();

            if let Ok(mut g) = self.typing_state.lock() {
                *g = TypingState {
                    session_id,
                    state: "typing".into(),
                    profile,
                    chars_typed: 0,
                    total_chars: total,
                    progress_pct: 0.0,
                    target_process,
                    target_title,
                    error: None,
                };
            }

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

                // Re-verify target window and focus before every character
                let (vok, verr, cur_fg) = self.verify_target(pinned_hwnd, pinned_pid, exp_proc, exp_title);
                if !vok {
                    final_state = "error".into();
                    final_error = Some(verr);
                    break;
                }
                if !pinned_focus.is_empty() {
                    let cur_fid = cur_fg.get("focus_id").and_then(|v| v.as_str()).unwrap_or("");
                    if cur_fid != pinned_focus {
                        final_state = "error".into();
                        final_error = Some("Focused UI control changed mid-typing".into());
                        break;
                    }
                }

                let sent = {
                    let _guard = self.io_lock.lock().map_err(|_| "IO lock poisoned")?;
                    if self.is_emergency_stopped() || self.typing_cancelled.load(Ordering::SeqCst) {
                        final_state = "cancelled".into();
                        break;
                    }
                    match *ch {
                        '\n' => win32::send_vk(0x0D, false).is_ok() && win32::send_vk(0x0D, true).is_ok(),
                        '\t' => win32::send_vk(0x09, false).is_ok() && win32::send_vk(0x09, true).is_ok(),
                        '\r' => true,
                        other => win32::send_unicode_char(other).is_ok(),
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
                        ((typed as f64 / total as f64) * 1000.0).round() / 10.0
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
                let mut g = self.typing_state.lock().map_err(|_| "Typing lock poisoned")?;
                g.state = final_state;
                g.chars_typed = typed;
                g.progress_pct = if total > 0 {
                    ((typed as f64 / total as f64) * 1000.0).round() / 10.0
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
            let _ = win32::release_all_held_inputs();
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
            let released = win32::release_all_held_inputs();
            let epoch = global_authority().bump_generation();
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
                "released_inputs": released,
                "epoch": epoch.to_json(),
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

    static ENGINE: OnceLock<RustDesktopEngine> = OnceLock::new();

    pub fn engine() -> &'static RustDesktopEngine {
        ENGINE.get_or_init(RustDesktopEngine::new)
    }

    fn verify_binding(eng: &RustDesktopEngine, action: &str, params: &Value) -> Result<(), String> {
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
            let windows = win32::enumerate_windows();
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
                    return Err("Control target differs".into())
                }
                Some("uia_click") => (),
                Some("drag" | "drag_select") => {
                    let (sx, sy) = if params["start_x"].is_null() && params["start_y"].is_null() {
                        win32::get_cursor_pos()?
                    } else {
                        pair("start_x", "start_y")?
                    };
                    let (ex, ey) = pair("end_x", "end_y")?;
                    check(sx, sy)?;
                    check(ex, ey)?;
                }
                _ => {
                    let (x, y) = if params["x"].is_null() && params["y"].is_null() {
                        win32::get_cursor_pos()?
                    } else {
                        pair("x", "y")?
                    };
                    check(x, y)?;
                }
            }
        }
        Ok(())
    }

    pub fn dispatch(_app: &AppHandle, action: &str, params: &Value) -> Result<Value, String> {
        if !super::is_relay_enabled() {
            return Err(
                "Desktop relay is paused on this PC. Enable it from the Jarvis Desktop Control page or Windows system tray."
                    .into(),
            );
        }
        let eng = engine();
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
            if action == "desktop_type" {
                if let Some(txt) = params.get("text").and_then(|v| v.as_str()) {
                    let g = check_command_text(txt);
                    if !g.allowed {
                        return Err(g.reason);
                    }
                }
            }
            if action == "desktop_hotkey" {
                let keys: Vec<String> = params
                    .get("keys")
                    .and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
                    .unwrap_or_default();
                let g = check_hotkey(&keys);
                if !g.allowed {
                    return Err(g.reason);
                }
            }
            let live_hwnd = win32::foreground_hwnd_u64();
            if let Err(stale_msg) = global_authority().verify_fence(params, Some(live_hwnd)) {
                return Ok(json!({
                    "status": "error",
                    "stale_action": true,
                    "error": stale_msg,
                    "epoch": global_authority().snapshot().to_json(),
                }));
            }
            verify_binding(eng, action, params)?;
        }

        match action {
            "desktop_epoch" => {
                if let Some(sid) = params.get("session_id").and_then(|v| v.as_str()) {
                    let ep = global_authority().sync_session(sid);
                    Ok(json!({"status": "success", "epoch": ep.to_json()}))
                } else {
                    let live_hwnd = win32::foreground_hwnd_u64();
                    let ep = global_authority().observe_scene(live_hwnd, "");
                    Ok(json!({"status": "success", "epoch": ep.to_json()}))
                }
            }
            "desktop_release_inputs" => {
                let released = win32::release_all_held_inputs();
                let ep = global_authority().bump_generation();
                Ok(json!({"status": "success", "released_inputs": released, "epoch": ep.to_json()}))
            }
            "desktop_instant" => {
                let cmd = params.get("command").and_then(|v| v.as_str()).unwrap_or("");
                match match_instant_local(cmd) {
                    Some(LocalInstantAction::Scroll { clicks }) => {
                        win32::mouse_scroll(clicks)?;
                        Ok(json!({"status": "success", "instant": true, "action": "scroll", "clicks": clicks}))
                    }
                    Some(LocalInstantAction::Hotkey { keys }) => {
                        let owned: Vec<String> = keys.into_iter().map(String::from).collect();
                        eng.send_hotkey(&owned)
                    }
                    Some(LocalInstantAction::MediaKey { vk, label }) => {
                        win32::send_vk(vk, false)?;
                        win32::send_vk(vk, true)?;
                        Ok(json!({"status": "success", "instant": true, "action": "media_key", "label": label}))
                    }
                    None => Ok(json!({"status": "unmatched", "instant": false})),
                }
            }
            "desktop_status" => Ok(eng.status()),
            "desktop_windows" => {
                let windows = win32::enumerate_windows();
                let count = windows.as_array().map(|a| a.len()).unwrap_or(0);
                Ok(json!({"status": "success", "available": true, "count": count, "windows": windows}))
            }
            "desktop_uia" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                let focused = win32::focused_element_info();
                let elements = win32::enumerate_child_controls(hwnd);
                let count = elements.as_array().map(|a| a.len()).unwrap_or(0);
                Ok(json!({
                    "status": "success",
                    "available": true,
                    "focused": focused,
                    "elements": elements,
                    "count": count
                }))
            }
            "desktop_verify_target" => {
                let exp_hwnd = params.get("expected_hwnd").and_then(|v| v.as_u64());
                let exp_pid = params.get("expected_pid").and_then(|v| v.as_u64());
                let exp_proc = params.get("expected_process").and_then(|v| v.as_str());
                let exp_title = params.get("expected_title").and_then(|v| v.as_str());
                let (valid, reason, target) = eng.verify_target(exp_hwnd, exp_pid, exp_proc, exp_title);
                Ok(json!({"status": "success", "valid": valid, "reason": reason, "target": target}))
            }
            "desktop_type" => eng.type_text(params),
            "desktop_pause" => Ok(eng.pause_typing()),
            "desktop_resume" => Ok(eng.resume_typing()),
            "desktop_cancel" => Ok(eng.cancel_typing()),
            "desktop_emergency_stop" => Ok(eng.emergency_stop()),
            "desktop_emergency_reset" => Ok(eng.emergency_reset()),
            "desktop_window_activate" => {
                let hwnd = params.get("hwnd").and_then(|v| v.as_u64()).unwrap_or(0);
                if hwnd == 0 { Err("hwnd is required".into()) } else { eng.activate_window(hwnd) }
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
                    .map(|arr| arr.iter().filter_map(|x| x.as_str().map(String::from)).collect())
                    .unwrap_or_default();
                eng.send_hotkey(&keys)
            }
            "desktop_cursor" => win32::get_cursor_pos().map(|(x, y)| json!({"status": "success", "x": x, "y": y})),
            "desktop_clipboard" => eng.read_clipboard(),
            _ => Err(format!("Unsupported desktop companion action: {}", action)),
        }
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
        tokio::task::spawn_blocking(move || rust_desktop::dispatch(&app_clone, &action, &params))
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

#[tauri::command]
pub fn desktop_relay_status() -> Result<Value, String> {
    Ok(json!({
        "status": "success",
        "is_windows": cfg!(target_os = "windows"),
        "relay_enabled": is_relay_enabled(),
        "env_enabled": std::env::var("JARVIS_DESKTOP_RELAY").as_deref() == Ok("1"),
        "backend_mode": "pure_rust_win32",
    }))
}

#[tauri::command]
pub async fn desktop_set_relay_enabled(enabled: bool) -> Result<Value, String> {
    let next = tokio::task::spawn_blocking(move || set_relay_enabled_with_consent(enabled))
        .await
        .map_err(|_| "Desktop relay worker stopped".to_string())??;
    Ok(json!({
        "status": "success",
        "relay_enabled": next,
        "backend_mode": "pure_rust_win32",
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn relay_toggle_updates_runtime_state() {
        let prev = is_relay_enabled();
        assert_eq!(set_relay_enabled_from_tray(true), true);
        assert!(is_relay_enabled());
        assert_eq!(set_relay_enabled_from_tray(false), false);
        assert!(!is_relay_enabled());
        // Disabling via consent helper requires no prompt
        assert_eq!(set_relay_enabled_with_consent(false).unwrap(), false);
        set_relay_enabled_from_tray(prev);
    }
}
