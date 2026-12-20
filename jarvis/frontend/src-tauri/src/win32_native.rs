//! Pure-Rust Win32 Native Desktop Engine (`windows-sys`, zero C++ DLL required).
//!
//! Provides native Windows automation directly inside the thin Rust client:
//! - Window enumeration, foreground inspection, process name & UIPI elevation checks
//! - Window activate / move / resize / close
//! - Unicode `SendInput` typing & virtual-key hotkeys tracked by `LifoInputStack`
//! - Mouse move, smooth move, click, drag, scroll & cursor position
//! - GDI screen capture -> RGBA with single-app `FrameGuard` masking & ROI change diffing
//! - Pure-Rust `EnumChildWindows` control listing fallback when UIA DLL is absent
//! - Local LIFO release of all held keys/buttons on disconnect, Esc x2, or abort

#[cfg(target_os = "windows")]
pub mod imp {
    use crate::authority::{global_held_inputs, HeldInput};
    use crate::frame_guard::{
        crop_rgba, encode_rgba_compact_png, global_roi_tracker, mask_outside_rect, PixelRect,
    };
    use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
    use serde_json::{json, Value};
    use std::ffi::c_void;
    use std::mem::{size_of, zeroed};
    use std::ptr::null_mut;
    use std::thread;
    use std::time::Duration;

    use windows_sys::core::BOOL;
    use windows_sys::Win32::Foundation::{CloseHandle, HWND, LPARAM, POINT, RECT};
    use windows_sys::Win32::Graphics::Gdi::{
        BitBlt, CreateCompatibleBitmap, CreateCompatibleDC, DeleteDC, DeleteObject, GetDC,
        GetDIBits, ReleaseDC, SelectObject, BITMAPINFO, BITMAPINFOHEADER, BI_RGB, DIB_RGB_COLORS,
        SRCCOPY,
    };
    use windows_sys::Win32::Security::{
        GetTokenInformation, TokenElevation, TOKEN_ELEVATION, TOKEN_QUERY,
    };
    use windows_sys::Win32::System::DataExchange::{
        CloseClipboard, GetClipboardData, OpenClipboard,
    };
    use windows_sys::Win32::System::Memory::{GlobalLock, GlobalUnlock};
    use windows_sys::Win32::System::Threading::{
        OpenProcess, OpenProcessToken, QueryFullProcessImageNameW,
        PROCESS_QUERY_LIMITED_INFORMATION,
    };
    use windows_sys::Win32::UI::HiDpi::{
        SetProcessDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
    };
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
        IsWindowEnabled, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, INPUT_MOUSE, KEYBDINPUT,
        KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP,
        MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP,
        MOUSEEVENTF_WHEEL, MOUSEINPUT,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumChildWindows, EnumWindows, GetClassNameW, GetCursorPos, GetForegroundWindow,
        GetGUIThreadInfo, GetSystemMetrics, GetWindowLongPtrW, GetWindowRect,
        GetWindowTextLengthW, GetWindowTextW, GetWindowThreadProcessId, IsIconic,
        IsWindowVisible, MoveWindow, PostMessageW, SetCursorPos, SetForegroundWindow, ShowWindow,
        GUITHREADINFO, GWL_STYLE, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN, SM_XVIRTUALSCREEN,
        SM_YVIRTUALSCREEN, SW_RESTORE, WM_CLOSE,
    };

    const CF_UNICODETEXT: u32 = 13;
    const ES_PASSWORD: isize = 0x0020;

    pub fn init_dpi() {
        unsafe {
            let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        }
    }

    fn read_window_text(hwnd: HWND) -> String {
        unsafe {
            let len = GetWindowTextLengthW(hwnd);
            if len <= 0 {
                return String::new();
            }
            let mut buf = vec![0u16; (len as usize) + 2];
            let copied = GetWindowTextW(hwnd, buf.as_mut_ptr(), buf.len() as i32);
            if copied <= 0 {
                return String::new();
            }
            String::from_utf16_lossy(&buf[..copied as usize])
        }
    }

    fn read_class_name(hwnd: HWND) -> String {
        unsafe {
            let mut buf = [0u16; 256];
            let copied = GetClassNameW(hwnd, buf.as_mut_ptr(), buf.len() as i32);
            if copied <= 0 {
                return String::new();
            }
            String::from_utf16_lossy(&buf[..copied as usize])
        }
    }

    fn query_process_info(pid: u32) -> (String, bool) {
        if pid == 0 {
            return (String::new(), false);
        }
        unsafe {
            let proc_handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if proc_handle.is_null() {
                // Access denied on limited info usually indicates higher integrity/elevated process
                return (String::new(), true);
            }
            let mut buf = [0u16; 512];
            let mut size = buf.len() as u32;
            let name = if QueryFullProcessImageNameW(proc_handle, 0, buf.as_mut_ptr(), &mut size) != 0
            {
                let full = String::from_utf16_lossy(&buf[..size as usize]);
                full.rsplit(['\\', '/']).next().unwrap_or(&full).to_string()
            } else {
                String::new()
            };

            let mut elevated = false;
            let mut token = null_mut();
            if OpenProcessToken(proc_handle, TOKEN_QUERY, &mut token) != 0 && !token.is_null() {
                let mut elev: TOKEN_ELEVATION = zeroed();
                let mut ret_len = 0u32;
                if GetTokenInformation(
                    token,
                    TokenElevation,
                    &mut elev as *mut _ as *mut c_void,
                    size_of::<TOKEN_ELEVATION>() as u32,
                    &mut ret_len,
                ) != 0
                {
                    elevated = elev.TokenIsElevated != 0;
                }
                CloseHandle(token);
            }
            CloseHandle(proc_handle);
            (name, elevated)
        }
    }

    fn window_rect(hwnd: HWND) -> (i32, i32, i32, i32) {
        unsafe {
            let mut r: RECT = zeroed();
            if GetWindowRect(hwnd, &mut r) != 0 {
                (r.left, r.top, (r.right - r.left).max(0), (r.bottom - r.top).max(0))
            } else {
                (0, 0, 0, 0)
            }
        }
    }

    pub fn window_json(hwnd: HWND) -> Value {
        let mut pid = 0u32;
        unsafe {
            GetWindowThreadProcessId(hwnd, &mut pid);
        }
        let title = read_window_text(hwnd);
        let class_name = read_class_name(hwnd);
        let (process, elevated) = query_process_info(pid);
        let (x, y, width, height) = window_rect(hwnd);
        let minimized = unsafe { IsIconic(hwnd) != 0 };
        json!({
            "hwnd": hwnd as usize as u64,
            "pid": pid as u64,
            "title": title,
            "class_name": class_name,
            "process": process,
            "elevated": elevated,
            "minimized": minimized,
            "rect": { "x": x, "y": y, "width": width, "height": height },
        })
    }

    pub fn foreground_window() -> Result<Value, String> {
        let hwnd = unsafe { GetForegroundWindow() };
        if hwnd.is_null() {
            return Err("No foreground window".into());
        }
        Ok(window_json(hwnd))
    }

    pub fn foreground_hwnd_u64() -> u64 {
        unsafe { GetForegroundWindow() as usize as u64 }
    }

    pub fn get_monitors_info() -> Value {
        let vx = unsafe { GetSystemMetrics(SM_XVIRTUALSCREEN) };
        let vy = unsafe { GetSystemMetrics(SM_YVIRTUALSCREEN) };
        let vw = unsafe { GetSystemMetrics(SM_CXVIRTUALSCREEN) }.max(1);
        let vh = unsafe { GetSystemMetrics(SM_CYVIRTUALSCREEN) }.max(1);
        json!([{
            "index": 0,
            "primary": true,
            "left": vx,
            "top": vy,
            "width": vw,
            "height": vh,
        }])
    }

    /// Pure-Rust focused element inspection via `GetGUIThreadInfo` + `ES_PASSWORD` check.
    pub fn focused_element_info() -> Value {
        unsafe {
            let fg = GetForegroundWindow();
            if fg.is_null() {
                return json!({
                    "available": false,
                    "enabled": false,
                    "is_password": false,
                    "focus_id": "",
                    "control_type": "",
                    "source": "rust_win32",
                });
            }
            let mut pid = 0u32;
            let tid = GetWindowThreadProcessId(fg, &mut pid);
            let mut info: GUITHREADINFO = zeroed();
            info.cbSize = size_of::<GUITHREADINFO>() as u32;
            let focus_hwnd = if GetGUIThreadInfo(tid, &mut info) != 0 && !info.hwndFocus.is_null() {
                info.hwndFocus
            } else {
                fg
            };
            let class_name = read_class_name(focus_hwnd);
            let name = read_window_text(focus_hwnd);
            let style = GetWindowLongPtrW(focus_hwnd, GWL_STYLE);
            let enabled = IsWindowEnabled(focus_hwnd) != 0;
            let lower_name = name.to_lowercase();
            let lower_class = class_name.to_lowercase();
            let is_password = (style & ES_PASSWORD) != 0
                || lower_name.contains("password")
                || lower_name.contains("passcode")
                || lower_class.contains("password");
            let focus_id = format!("{}:{}", focus_hwnd as usize as u64, class_name);
            let (x, y, width, height) = window_rect(focus_hwnd);
            json!({
                "available": true,
                "enabled": enabled,
                "is_password": is_password,
                "focus_id": focus_id,
                "hwnd": focus_hwnd as usize as u64,
                "name": name,
                "control_type": class_name,
                "rect": { "x": x, "y": y, "width": width, "height": height },
                "source": "rust_win32",
            })
        }
    }

    /// Click a child control matching `element_name` by computing its center coordinates.
    pub fn click_child_control(
        hwnd_val: u64,
        element_name: &str,
        button: u8,
        clicks: u32,
    ) -> Result<Value, String> {
        let needle = element_name.trim().to_lowercase();
        if needle.is_empty() {
            return Err("element_name is required".into());
        }
        let controls = enumerate_child_controls(hwnd_val);
        let list = controls.as_array().ok_or("No child controls available")?;
        let matched = list.iter().find(|c| {
            let n = c.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
            !n.is_empty() && (n == needle || n.contains(&needle))
        });
        let ctrl = matched.ok_or_else(|| format!("Control '{}' not found", element_name))?;
        if ctrl.get("is_password").and_then(|v| v.as_bool()) == Some(true) {
            return Err("Refused automated click on password field".into());
        }
        let rect = ctrl.get("rect").ok_or("Control has no bounding rect")?;
        let rx = rect.get("x").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let ry = rect.get("y").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let rw = rect.get("width").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let rh = rect.get("height").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        if rw <= 0 || rh <= 0 {
            return Err("Control has zero area".into());
        }
        let cx = rx + rw / 2;
        let cy = ry + rh / 2;
        mouse_click(cx, cy, button, clicks)?;
        Ok(json!({
            "action": "uia_click",
            "name": element_name,
            "x": cx,
            "y": cy,
            "clicks": clicks,
            "status": "success",
            "backend": "rust_win32",
        }))
    }

    pub fn enumerate_windows() -> Value {
        let mut windows: Vec<Value> = Vec::new();
        unsafe extern "system" fn enum_proc(hwnd: HWND, lparam: LPARAM) -> BOOL {
            if IsWindowVisible(hwnd) != 0 {
                let title = read_window_text(hwnd);
                if !title.trim().is_empty() {
                    let list = &mut *(lparam as *mut Vec<Value>);
                    list.push(window_json(hwnd));
                }
            }
            1
        }
        unsafe {
            EnumWindows(
                Some(enum_proc),
                &mut windows as *mut Vec<Value> as isize,
            );
        }
        Value::Array(windows)
    }

    /// Pure-Rust child control inspection fallback when UIA DLL is absent.
    pub fn enumerate_child_controls(hwnd_val: u64) -> Value {
        let target = if hwnd_val > 0 {
            hwnd_val as usize as HWND
        } else {
            unsafe { GetForegroundWindow() }
        };
        if target.is_null() {
            return Value::Array(Vec::new());
        }
        let mut controls: Vec<Value> = Vec::new();
        unsafe extern "system" fn child_proc(hwnd: HWND, lparam: LPARAM) -> BOOL {
            if IsWindowVisible(hwnd) != 0 {
                let list = &mut *(lparam as *mut Vec<Value>);
                if list.len() >= 120 {
                    return 0;
                }
                let name = read_window_text(hwnd);
                let class_name = read_class_name(hwnd);
                let style = GetWindowLongPtrW(hwnd, GWL_STYLE);
                let is_password = (style & ES_PASSWORD) != 0
                    || name.to_lowercase().contains("password");
                let (x, y, width, height) = window_rect(hwnd);
                if width > 0 && height > 0 && (!name.is_empty() || !class_name.is_empty()) {
                    list.push(json!({
                        "hwnd": hwnd as usize as u64,
                        "name": name,
                        "control_type": class_name,
                        "is_password": is_password,
                        "rect": { "x": x, "y": y, "width": width, "height": height },
                    }));
                }
            }
            1
        }
        unsafe {
            EnumChildWindows(
                target,
                Some(child_proc),
                &mut controls as *mut Vec<Value> as isize,
            );
        }
        Value::Array(controls)
    }

    pub fn activate_window(hwnd_val: u64) -> Result<(), String> {
        let hwnd = hwnd_val as usize as HWND;
        if hwnd.is_null() {
            return Err("Invalid hwnd".into());
        }
        unsafe {
            if IsIconic(hwnd) != 0 {
                ShowWindow(hwnd, SW_RESTORE);
            }
            SetForegroundWindow(hwnd);
        }
        Ok(())
    }

    pub fn position_window(hwnd_val: u64, x: i32, y: i32, w: i32, h: i32) -> Result<(), String> {
        let hwnd = hwnd_val as usize as HWND;
        if hwnd.is_null() {
            return Err("Invalid hwnd".into());
        }
        let ok = unsafe { MoveWindow(hwnd, x, y, w.max(64), h.max(64), 1) };
        if ok == 0 {
            Err("MoveWindow failed".into())
        } else {
            Ok(())
        }
    }

    pub fn close_window(hwnd_val: u64) -> Result<(), String> {
        let hwnd = hwnd_val as usize as HWND;
        if hwnd.is_null() {
            return Err("Invalid hwnd".into());
        }
        let ok = unsafe { PostMessageW(hwnd, WM_CLOSE, 0, 0) };
        if ok == 0 {
            Err("PostMessageW(WM_CLOSE) failed".into())
        } else {
            Ok(())
        }
    }

    pub fn get_cursor_pos() -> Result<(i32, i32), String> {
        let mut pt = POINT { x: 0, y: 0 };
        let ok = unsafe { GetCursorPos(&mut pt) };
        if ok == 0 {
            Err("GetCursorPos failed".into())
        } else {
            Ok((pt.x, pt.y))
        }
    }

    pub fn move_mouse(x: i32, y: i32) -> Result<(), String> {
        let ok = unsafe { SetCursorPos(x, y) };
        if ok == 0 {
            Err("SetCursorPos failed".into())
        } else {
            Ok(())
        }
    }

    pub fn smooth_move_mouse(x: i32, y: i32, duration_ms: u64) -> Result<(), String> {
        let (sx, sy) = get_cursor_pos().unwrap_or((x, y));
        let steps = ((duration_ms / 12).clamp(1, 30)) as i32;
        for step in 1..=steps {
            let t = step as f64 / steps as f64;
            let eased = t * t * (3.0 - 2.0 * t);
            let cx = sx + ((x - sx) as f64 * eased).round() as i32;
            let cy = sy + ((y - sy) as f64 * eased).round() as i32;
            move_mouse(cx, cy)?;
            if steps > 1 {
                thread::sleep(Duration::from_millis((duration_ms / steps as u64).max(1)));
            }
        }
        Ok(())
    }

    fn send_mouse_flags(flags: u32, mouse_data: u32) -> Result<(), String> {
        let input = INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx: 0,
                    dy: 0,
                    mouseData: mouse_data,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        };
        let sent = unsafe { SendInput(1, &input, size_of::<INPUT>() as i32) };
        if sent == 0 {
            Err("SendInput(mouse) failed".into())
        } else {
            Ok(())
        }
    }

    pub fn mouse_button(button: u8, down: bool) -> Result<(), String> {
        let flags = match (button, down) {
            (0, true) => MOUSEEVENTF_LEFTDOWN,
            (0, false) => MOUSEEVENTF_LEFTUP,
            (1, true) => MOUSEEVENTF_RIGHTDOWN,
            (1, false) => MOUSEEVENTF_RIGHTUP,
            (2, true) => MOUSEEVENTF_MIDDLEDOWN,
            (2, false) => MOUSEEVENTF_MIDDLEUP,
            _ => return Err("Unknown mouse button".into()),
        };
        if down {
            global_held_inputs().push(HeldInput::MouseButton(button));
        } else {
            global_held_inputs().remove_last(HeldInput::MouseButton(button));
        }
        send_mouse_flags(flags, 0)
    }

    pub fn mouse_click(x: i32, y: i32, button: u8, clicks: u32) -> Result<(), String> {
        move_mouse(x, y)?;
        for _ in 0..clicks.clamp(1, 3) {
            mouse_button(button, true)?;
            thread::sleep(Duration::from_millis(12));
            mouse_button(button, false)?;
            thread::sleep(Duration::from_millis(20));
        }
        Ok(())
    }

    pub fn mouse_scroll(clicks: i32) -> Result<(), String> {
        let delta = (clicks.clamp(-30, 30) * 120) as u32;
        send_mouse_flags(MOUSEEVENTF_WHEEL, delta)
    }

    pub fn send_vk(vk: u16, key_up: bool) -> Result<(), String> {
        let input = INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: vk,
                    wScan: 0,
                    dwFlags: if key_up { KEYEVENTF_KEYUP } else { 0 },
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        };
        if !key_up {
            global_held_inputs().push(HeldInput::Key(vk));
        } else {
            global_held_inputs().remove_last(HeldInput::Key(vk));
        }
        let sent = unsafe { SendInput(1, &input, size_of::<INPUT>() as i32) };
        if sent == 0 {
            Err(format!("SendInput(vk={}) failed", vk))
        } else {
            Ok(())
        }
    }

    pub fn send_unicode_char(ch: char) -> Result<(), String> {
        let mut units = [0u16; 2];
        let encoded = ch.encode_utf16(&mut units);
        let mut inputs: Vec<INPUT> = Vec::with_capacity(encoded.len() * 2);
        for &u in encoded.iter() {
            inputs.push(INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: 0,
                        wScan: u,
                        dwFlags: KEYEVENTF_UNICODE,
                        time: 0,
                        dwExtraInfo: 0,
                    },
                },
            });
            inputs.push(INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: 0,
                        wScan: u,
                        dwFlags: KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                        time: 0,
                        dwExtraInfo: 0,
                    },
                },
            });
        }
        let sent = unsafe {
            SendInput(
                inputs.len() as u32,
                inputs.as_ptr(),
                size_of::<INPUT>() as i32,
            )
        };
        if sent == 0 {
            Err("SendInput(unicode) failed".into())
        } else {
            Ok(())
        }
    }

    /// LIFO release of every currently held virtual key and mouse button.
    pub fn release_all_held_inputs() -> usize {
        let items = global_held_inputs().drain_lifo();
        let count = items.len();
        for item in items {
            match item {
                HeldInput::Key(vk) => {
                    let input = INPUT {
                        r#type: INPUT_KEYBOARD,
                        Anonymous: INPUT_0 {
                            ki: KEYBDINPUT {
                                wVk: vk,
                                wScan: 0,
                                dwFlags: KEYEVENTF_KEYUP,
                                time: 0,
                                dwExtraInfo: 0,
                            },
                        },
                    };
                    unsafe {
                        let _ = SendInput(1, &input, size_of::<INPUT>() as i32);
                    }
                }
                HeldInput::MouseButton(btn) => {
                    let flag = match btn {
                        0 => MOUSEEVENTF_LEFTUP,
                        1 => MOUSEEVENTF_RIGHTUP,
                        2 => MOUSEEVENTF_MIDDLEUP,
                        _ => continue,
                    };
                    let _ = send_mouse_flags(flag, 0);
                }
            }
        }
        count
    }

    pub fn read_clipboard_text() -> Result<String, String> {
        unsafe {
            if OpenClipboard(null_mut()) == 0 {
                return Err("OpenClipboard failed".into());
            }
            let result = (|| {
                let handle = GetClipboardData(CF_UNICODETEXT);
                if handle.is_null() {
                    return Ok(String::new());
                }
                let ptr = GlobalLock(handle) as *const u16;
                if ptr.is_null() {
                    return Err("GlobalLock failed".into());
                }
                let mut len = 0usize;
                while len < 1_048_576 && *ptr.add(len) != 0 {
                    len += 1;
                }
                let slice = std::slice::from_raw_parts(ptr, len);
                let text = String::from_utf16_lossy(slice);
                GlobalUnlock(handle);
                Ok(text)
            })();
            CloseClipboard();
            result
        }
    }

    /// Pure-Rust GDI screen capture -> RGBA buffer (no PowerShell, no C++ DLL).
    pub fn capture_region_rgba(x: i32, y: i32, width: i32, height: i32) -> Result<(Vec<u8>, u32, u32), String> {
        unsafe {
            let (vx, vy, vw, vh) = if width > 0 && height > 0 {
                (x, y, width, height)
            } else {
                (
                    GetSystemMetrics(SM_XVIRTUALSCREEN),
                    GetSystemMetrics(SM_YVIRTUALSCREEN),
                    GetSystemMetrics(SM_CXVIRTUALSCREEN),
                    GetSystemMetrics(SM_CYVIRTUALSCREEN),
                )
            };
            if vw <= 0 || vh <= 0 {
                return Err("Invalid capture dimensions".into());
            }
            let screen_dc = GetDC(null_mut());
            if screen_dc.is_null() {
                return Err("GetDC failed".into());
            }
            let mem_dc = CreateCompatibleDC(screen_dc);
            let bmp = CreateCompatibleBitmap(screen_dc, vw, vh);
            if mem_dc.is_null() || bmp.is_null() {
                if !bmp.is_null() {
                    DeleteObject(bmp as *mut c_void);
                }
                if !mem_dc.is_null() {
                    DeleteDC(mem_dc);
                }
                ReleaseDC(null_mut(), screen_dc);
                return Err("CreateCompatibleBitmap failed".into());
            }

            let old = SelectObject(mem_dc, bmp as *mut c_void);
            let blt_ok = BitBlt(mem_dc, 0, 0, vw, vh, screen_dc, vx, vy, SRCCOPY);
            SelectObject(mem_dc, old);

            let mut bmi: BITMAPINFO = zeroed();
            bmi.bmiHeader.biSize = size_of::<BITMAPINFOHEADER>() as u32;
            bmi.bmiHeader.biWidth = vw;
            bmi.bmiHeader.biHeight = -vh; // top-down DIB
            bmi.bmiHeader.biPlanes = 1;
            bmi.bmiHeader.biBitCount = 32;
            bmi.bmiHeader.biCompression = BI_RGB;

            let byte_len = (vw as usize) * (vh as usize) * 4;
            let mut bgra = vec![0u8; byte_len];
            let lines = if blt_ok != 0 {
                GetDIBits(
                    mem_dc,
                    bmp,
                    0,
                    vh as u32,
                    bgra.as_mut_ptr() as *mut c_void,
                    &mut bmi,
                    DIB_RGB_COLORS,
                )
            } else {
                0
            };

            DeleteObject(bmp as *mut c_void);
            DeleteDC(mem_dc);
            ReleaseDC(null_mut(), screen_dc);

            if blt_ok == 0 || lines == 0 {
                return Err("GDI BitBlt/GetDIBits failed".into());
            }

            // Convert BGRA -> RGBA in place
            for px in bgra.chunks_exact_mut(4) {
                px.swap(0, 2);
                px[3] = 255;
            }
            Ok((bgra, vw as u32, vh as u32))
        }
    }

    /// Capture screen in pure Rust with optional single-app FrameGuard masking and ROI change diffing.
    pub fn capture_guarded_png(params: &Value) -> Result<Value, String> {
        let mut x = params.get("x").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let mut y = params.get("y").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let mut w = params.get("width").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
        let mut h = params.get("height").and_then(|v| v.as_i64()).unwrap_or(0) as i32;

        // Honor monitor_index when no explicit region is provided
        if w <= 0 || h <= 0 {
            let monitor_idx = params
                .get("monitor_index")
                .and_then(|v| v.as_u64())
                .unwrap_or(0) as usize;
            let monitors = get_monitors_info();
            if let Some(m) = monitors
                .as_array()
                .and_then(|arr| arr.get(monitor_idx).or_else(|| arr.first()))
            {
                let mw = m.get("width").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                let mh = m.get("height").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                if mw > 0 && mh > 0 {
                    x = m.get("left").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                    y = m.get("top").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                    w = mw;
                    h = mh;
                }
            }
        }

        let mask_hwnd = params
            .get("mask_to_hwnd")
            .and_then(|v| v.as_u64())
            .unwrap_or(0);
        if mask_hwnd > 0 && (w <= 0 || h <= 0) {
            let (wx, wy, ww, wh) = window_rect(mask_hwnd as usize as HWND);
            if ww > 0 && wh > 0 {
                x = wx;
                y = wy;
                w = ww;
                h = wh;
            }
        }

        let (mut rgba, width, height) = capture_region_rgba(x, y, w, h)?;

        // Optional single-app FrameGuard blackout mask if capturing a larger desktop
        if mask_hwnd > 0 && w > 0 && h > 0 {
            let (wx, wy, ww, wh) = window_rect(mask_hwnd as usize as HWND);
            let rel_x = (wx - x).max(0) as u32;
            let rel_y = (wy - y).max(0) as u32;
            if ww > 0 && wh > 0 && (rel_x > 0 || rel_y > 0 || (ww as u32) < width || (wh as u32) < height) {
                mask_outside_rect(
                    &mut rgba,
                    width,
                    height,
                    PixelRect {
                        x: rel_x,
                        y: rel_y,
                        width: ww as u32,
                        height: wh as u32,
                    },
                );
            }
        }

        // Keep PNG compact (< 550 KB raw / < 740 KB base64) so it flies cleanly over Azure WSS/HTTP
        let max_width = params
            .get("max_width")
            .and_then(|v| v.as_u64())
            .map(|v| v.clamp(320, 2560) as u32)
            .unwrap_or(1280);
        let max_bytes = 550_000usize;

        let diff_gated = params
            .get("diff_gated")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        if diff_gated {
            let threshold = params
                .get("change_threshold")
                .and_then(|v| v.as_f64())
                .unwrap_or(0.005);
            let outcome = {
                let mut tracker = global_roi_tracker()
                    .lock()
                    .unwrap_or_else(|e| e.into_inner());
                tracker.diff_and_update(&rgba, width, height, threshold)
            };
            if !outcome.changed {
                return Ok(json!({
                    "status": "success",
                    "changed": false,
                    "skipped": true,
                    "change_ratio": outcome.change_ratio,
                    "width": width,
                    "height": height,
                    "bounds": { "x": x, "y": y, "width": width, "height": height },
                    "size_bytes": 0,
                    "backend": "rust_win32_gdi",
                }));
            }
            if let Some(roi) = outcome.roi {
                let cropped = crop_rgba(&rgba, width, height, roi);
                let (png, out_w, out_h) =
                    encode_rgba_compact_png(&cropped, roi.width, roi.height, max_width, max_bytes)?;
                let b64 = BASE64.encode(&png);
                return Ok(json!({
                    "status": "success",
                    "changed": true,
                    "skipped": false,
                    "change_ratio": outcome.change_ratio,
                    "roi": { "x": roi.x, "y": roi.y, "width": roi.width, "height": roi.height },
                    "width": out_w,
                    "height": out_h,
                    "bounds": { "x": x + roi.x as i32, "y": y + roi.y as i32, "width": out_w, "height": out_h },
                    "size_bytes": png.len(),
                    "image_b64": b64,
                    "image_base64": b64,
                    "backend": "rust_win32_gdi_roi",
                }));
            }
        }

        let (png, out_w, out_h) =
            encode_rgba_compact_png(&rgba, width, height, max_width, max_bytes)?;
        let b64 = BASE64.encode(&png);
        Ok(json!({
            "status": "success",
            "changed": true,
            "width": out_w,
            "height": out_h,
            "bounds": { "x": x, "y": y, "width": width, "height": height },
            "size_bytes": png.len(),
            "image_b64": b64,
            "image_base64": b64,
            "backend": "rust_win32_gdi",
        }))
    }
}
