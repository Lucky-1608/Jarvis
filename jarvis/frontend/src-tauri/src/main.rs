// Prevents additional console window on Windows in release
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod authority;
mod consent;
mod desktop_native;
mod frame_guard;
mod gate;
mod screen;
mod win32_native;

use desktop_native::{
    desktop_native_action, desktop_relay_status, desktop_set_relay_enabled,
};
use serde_json::json;
use std::process::Command;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager, WindowEvent,
};
use tauri_plugin_notification::NotificationExt;

#[tauri::command]
fn run_command(command: String, cwd: Option<String>) -> Result<serde_json::Value, String> {
    let gate_res = gate::check_command_text(&command);
    if !gate_res.allowed {
        return Err(gate_res.reason);
    }
    let folder = cwd.as_deref().filter(|v| !v.trim().is_empty()).unwrap_or("(app directory)");
    consent::confirm(
        "Run a shell command and return its output to the connected server",
        &[("Command", &command), ("Folder", folder)],
    )?;
    #[cfg(target_os = "windows")]
    let mut cmd = Command::new("cmd");
    #[cfg(target_os = "windows")]
    cmd.args(["/D", "/C", &command]);

    #[cfg(not(target_os = "windows"))]
    let mut cmd = Command::new("sh");
    #[cfg(not(target_os = "windows"))]
    cmd.args(["-c", &command]);

    if let Some(dir) = cwd {
        if !dir.trim().is_empty() {
            cmd.current_dir(dir);
        }
    }

    match cmd.output() {
        Ok(output) => {
            let stdout = String::from_utf8_lossy(&output.stdout).to_string();
            let stderr = String::from_utf8_lossy(&output.stderr).to_string();
            Ok(json!({
                "status": if output.status.success() { "success" } else { "error" },
                "exit_code": output.status.code(),
                "output": {
                    "stdout": stdout,
                    "stderr": stderr
                }
            }))
        }
        Err(e) => Ok(json!({
            "status": "error",
            "error": e.to_string()
        })),
    }
}

#[tauri::command]
fn open_app(app_name: String, url: Option<String>) -> Result<serde_json::Value, String> {
    let trimmed_app = app_name.trim();
    if trimmed_app.is_empty()
        || trimmed_app.contains('&')
        || trimmed_app.contains('|')
        || trimmed_app.contains(';')
        || trimmed_app.contains('`')
        || trimmed_app.contains('\n')
        || trimmed_app.contains('\r')
    {
        return Err("Invalid application name containing disallowed characters".to_string());
    }

    consent::confirm(
        "Open an application",
        &[("Application", trimmed_app), ("Target", url.as_deref().unwrap_or(""))],
    )?;
    let safe_arg = url.and_then(|u| {
        let t = u.trim().to_string();
        if t.is_empty()
            || t.contains('&')
            || t.contains('|')
            || t.contains(';')
            || t.contains('`')
            || t.contains('\n')
            || t.contains('\r')
        {
            None
        } else {
            Some(t)
        }
    });

    #[cfg(target_os = "windows")]
    {
        let lower = trimmed_app.to_lowercase();
        let (program, args): (&str, Vec<String>) = match lower.as_str() {
            "terminal" | "windows terminal" | "wt" | "wt.exe" => ("wt.exe", vec![]),
            "cmd" | "cmd.exe" | "command prompt" => ("cmd.exe", vec![]),
            "powershell" | "powershell.exe" => ("powershell.exe", vec![]),
            "code" | "vscode" | "vs code" => {
                let mut a = vec![];
                if let Some(arg) = safe_arg {
                    a.push(arg);
                }
                ("code.cmd", a)
            }
            "notepad" | "notepad.exe" => {
                let mut a = vec![];
                if let Some(arg) = safe_arg {
                    a.push(arg);
                }
                ("notepad.exe", a)
            }
            "calc" | "calculator" | "calc.exe" => ("calc.exe", vec![]),
            "chrome" | "google chrome" | "msedge" | "edge" | "firefox" => {
                let bin = if lower.contains("edge") {
                    "msedge.exe"
                } else if lower.contains("firefox") {
                    "firefox.exe"
                } else {
                    "chrome.exe"
                };
                let mut a = vec![];
                if let Some(arg) = safe_arg {
                    if arg.starts_with("https://") || arg.starts_with("http://") {
                        a.push(arg);
                    }
                }
                (bin, a)
            }
            _ => {
                return Err(format!(
                    "Application '{}' is not in the authorized desktop launch allowlist.",
                    trimmed_app
                ));
            }
        };

        let mut cmd = Command::new(program);
        if !args.is_empty() {
            cmd.args(&args);
        }
        cmd.spawn().map_err(|e| format!("Failed to launch {}: {}", program, e))?;
        Ok(json!({ "status": "success", "program": program }))
    }

    #[cfg(target_os = "macos")]
    {
        let mut cmd = Command::new("open");
        cmd.args(["-a", trimmed_app]);
        if let Some(target_url) = safe_arg {
            cmd.arg(&target_url);
        }
        let _ = cmd.spawn();
        Ok(json!({ "status": "success" }))
    }

    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        let mut cmd = Command::new(trimmed_app);
        if let Some(target_url) = safe_arg {
            cmd.arg(&target_url);
        }
        let _ = cmd.spawn();
        Ok(json!({ "status": "success" }))
    }
}

#[tauri::command]
fn close_app(app_name: String) -> Result<serde_json::Value, String> {
    if app_name.is_empty() || app_name.starts_with(['-', '/'])
        || !app_name.chars().all(|c| c.is_alphanumeric() || " ._-".contains(c))
    {
        return Err("Expected a single application name".into());
    }
    consent::confirm(
        "Close matching application processes. Unsaved work could be lost.",
        &[("Application", &app_name)],
    )?;
    #[cfg(target_os = "windows")]
    {
        let exe = if app_name.to_lowercase().ends_with(".exe") {
            app_name
        } else {
            format!("{}.exe", app_name)
        };
        let result = Command::new("taskkill").args(["/IM", &exe]).output()
            .map_err(|error| error.to_string())?;
        if !result.status.success() {
            return Err("Windows declined the close request".into());
        }
        Ok(json!({ "status": "success" }))
    }

    #[cfg(target_os = "macos")]
    {
        let _ = Command::new("killall").arg(&app_name).output();
        Ok(json!({ "status": "success" }))
    }

    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        let _ = Command::new("pkill").args(["-f", &app_name]).output();
        Ok(json!({ "status": "success" }))
    }
}

#[tauri::command]
fn show_notification(
    app: tauri::AppHandle,
    title: String,
    message: String,
) -> Result<serde_json::Value, String> {
    app
        .notification()
        .builder()
        .title(title)
        .body(message)
        .show()
        .map_err(|_| "Notification delivery failed".to_string())?;
    Ok(json!({ "status": "success" }))
}

#[tauri::command]
fn capture_screen() -> Result<serde_json::Value, String> {
    screen::capture()
}

#[tauri::command]
fn show_window(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
    Ok(json!({ "status": "success" }))
}

#[tauri::command]
fn get_app_version(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    let version = app.package_info().version.to_string();
    Ok(json!({
        "status": "success",
        "version": version
    }))
}

#[tauri::command]
fn desktop_release_inputs() -> Result<serde_json::Value, String> {
    let epoch = authority::global_authority().bump_generation();
    #[cfg(target_os = "windows")]
    let released = win32_native::imp::release_all_held_inputs();
    #[cfg(not(target_os = "windows"))]
    let released = authority::global_held_inputs().drain_lifo().len();
    Ok(json!({
        "status": "success",
        "released_inputs": released,
        "epoch": epoch.to_json(),
    }))
}

#[tauri::command]
fn desktop_sync_session(session_id: String) -> Result<serde_json::Value, String> {
    let epoch = authority::global_authority().sync_session(&session_id);
    Ok(json!({
        "status": "success",
        "epoch": epoch.to_json(),
    }))
}

#[tauri::command]
fn exit_app(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    app.exit(0);
    Ok(json!({ "status": "success" }))
}

// Keep privileged webviews on the bundled client. Never execute a downloaded
// installer or navigate this IPC-enabled window to a remote application.
#[tauri::command]
fn open_release_page(app: tauri::AppHandle) -> Result<(), String> {
    use tauri_plugin_shell::ShellExt;
    app.shell()
        .open("https://github.com/Lucky-1608/Jarvis/releases/latest", None)
        .map_err(|error| error.to_string())
}

#[tauri::command]
fn open_mic_settings() -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        Command::new("cmd")
            .args(["/C", "start", "", "ms-settings:privacy-microphone"])
            .spawn()
            .map_err(|e| format!("Failed to open Windows microphone settings: {e}"))?;
        Ok(())
    }
    #[cfg(not(target_os = "windows"))]
    {
        Err("System microphone settings shortcut is only supported on Windows.".into())
    }
}

#[cfg(target_os = "windows")]
fn is_trusted_local_origin(uri: &str) -> bool {
    let lower = uri.to_ascii_lowercase();
    lower.starts_with("http://tauri.localhost")
        || lower.starts_with("https://tauri.localhost")
        || lower.starts_with("tauri://localhost")
        || lower.starts_with("http://localhost:")
        || lower.starts_with("http://127.0.0.1:")
}

#[cfg(target_os = "windows")]
fn configure_webview_media_permissions(app: &tauri::App) {
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        ICoreWebView2PermissionRequestedEventArgs2, ICoreWebView2Profile4, ICoreWebView2_13,
        COREWEBVIEW2_PERMISSION_KIND, COREWEBVIEW2_PERMISSION_KIND_CAMERA,
        COREWEBVIEW2_PERMISSION_KIND_MICROPHONE, COREWEBVIEW2_PERMISSION_STATE_ALLOW,
    };
    use webview2_com::{take_pwstr, PermissionRequestedEventHandler};
    use windows_core::{w, Interface, PWSTR};

    if let Some(window) = app.get_webview_window("main") {
        let _ = window.with_webview(|platform_webview| unsafe {
            let Ok(core) = platform_webview.controller().CoreWebView2() else {
                return;
            };

            // Override any previously cached Deny state for the bundled local app origin.
            if let Ok(core13) = core.cast::<ICoreWebView2_13>() {
                if let Ok(profile) = core13.Profile() {
                    if let Ok(profile4) = profile.cast::<ICoreWebView2Profile4>() {
                        for origin in [w!("http://tauri.localhost"), w!("https://tauri.localhost")] {
                            let _ = profile4.SetPermissionState(
                                COREWEBVIEW2_PERMISSION_KIND_MICROPHONE,
                                origin,
                                COREWEBVIEW2_PERMISSION_STATE_ALLOW,
                                None,
                            );
                            let _ = profile4.SetPermissionState(
                                COREWEBVIEW2_PERMISSION_KIND_CAMERA,
                                origin,
                                COREWEBVIEW2_PERMISSION_STATE_ALLOW,
                                None,
                            );
                        }
                    }
                }
            }

            let mut token = 0i64;
            let handler = PermissionRequestedEventHandler::create(Box::new(|_sender, args| {
                if let Some(args) = args {
                    let mut kind = COREWEBVIEW2_PERMISSION_KIND::default();
                    let _ = args.PermissionKind(&mut kind);
                    if kind == COREWEBVIEW2_PERMISSION_KIND_MICROPHONE
                        || kind == COREWEBVIEW2_PERMISSION_KIND_CAMERA
                    {
                        let mut uri_raw = PWSTR::null();
                        let _ = args.Uri(&mut uri_raw);
                        let uri = take_pwstr(uri_raw);
                        if is_trusted_local_origin(&uri) {
                            let _ = args.SetState(COREWEBVIEW2_PERMISSION_STATE_ALLOW);
                            if let Ok(args2) = args.cast::<ICoreWebView2PermissionRequestedEventArgs2>() {
                                let _ = args2.SetHandled(true);
                            }
                        }
                    }
                }
                Ok(())
            }));
            let _ = core.add_PermissionRequested(&handler, &mut token);
        });
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .invoke_handler(tauri::generate_handler![
            run_command,
            open_app,
            close_app,
            show_notification,
            capture_screen,
            show_window,
            get_app_version,
            exit_app,
            open_release_page,
            open_mic_settings,
            desktop_native_action,
            desktop_relay_status,
            desktop_set_relay_enabled,
            desktop_release_inputs,
            desktop_sync_session
        ])
        .setup(|app| {
            #[cfg(target_os = "windows")]
            configure_webview_media_permissions(app);

            // System Tray Menu Setup
            let open_item = MenuItem::with_id(app, "open", "Open Jarvis", true, None::<&str>)?;
            let hide_item = MenuItem::with_id(app, "hide", "Minimize to Tray", true, None::<&str>)?;
            let relay_label = if desktop_native::is_relay_enabled() {
                "Desktop Relay: ON (Click to Pause)"
            } else {
                "Desktop Relay: OFF (Click to Enable)"
            };
            let relay_item = MenuItem::with_id(app, "toggle_relay", relay_label, true, None::<&str>)?;
            let relay_item_for_menu = relay_item.clone();
            let shortcut_item = MenuItem::with_id(app, "shortcut", "Shortcut: Ctrl+Shift+J", false, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit Jarvis", true, None::<&str>)?;

            let tray_menu = Menu::with_items(
                app,
                &[
                    &open_item,
                    &hide_item,
                    &relay_item,
                    &shortcut_item,
                    &quit_item,
                ],
            )?;

            let icon = app
                .default_window_icon()
                .cloned()
                .unwrap_or_else(|| tauri::include_image!("icons/icon.png"));

            let tray = TrayIconBuilder::new()
                .icon(icon)
                .menu(&tray_menu)
                .show_menu_on_left_click(false)
                .tooltip("Jarvis Companion OS")
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                    }
                    "hide" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.hide();
                        }
                    }
                    "toggle_relay" => {
                        let next = !desktop_native::is_relay_enabled();
                        let active = desktop_native::set_relay_enabled_from_tray(next);
                        let label = if active {
                            "Desktop Relay: ON (Click to Pause)"
                        } else {
                            "Desktop Relay: OFF (Click to Enable)"
                        };
                        let _ = relay_item_for_menu.set_text(label);
                        let _ = app
                            .notification()
                            .builder()
                            .title("Jarvis Desktop Relay")
                            .body(if active {
                                "Pure-Rust Win32 Desktop Relay enabled for this session."
                            } else {
                                "Desktop Relay paused and held inputs released."
                            })
                            .show();
                    }
                    "quit" => {
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let app = tray.app_handle();
                        if let Some(window) = app.get_webview_window("main") {
                            if window.is_visible().unwrap_or(false) {
                                let _ = window.hide();
                            } else {
                                let _ = window.show();
                                let _ = window.set_focus();
                            }
                        }
                    }
                })
                .build(app)?;

            let _ = tray;

            // Global shortcut plugin (Ctrl+Shift+J)
            let app_handle = app.handle().clone();
            let _ = app.handle().plugin(
                tauri_plugin_global_shortcut::Builder::new()
                    .with_handler(move |_app, shortcut, event| {
                        if event.state() == tauri_plugin_global_shortcut::ShortcutState::Pressed {
                            if shortcut.to_string().to_lowercase().contains("shift")
                                && shortcut.to_string().to_lowercase().contains("j")
                            {
                                if let Some(window) = app_handle.get_webview_window("main") {
                                    if window.is_visible().unwrap_or(false) {
                                        let _ = window.hide();
                                    } else {
                                        let _ = window.show();
                                        let _ = window.set_focus();
                                    }
                                }
                            }
                        }
                    })
                    .build(),
            );

            Ok(())
        })
        .on_window_event(|window, event| {
            // Minimize to system tray on window close
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running Jarvis Tauri application");
}
