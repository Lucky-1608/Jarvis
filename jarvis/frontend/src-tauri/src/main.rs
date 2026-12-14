// Prevents additional console window on Windows in release
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod consent;
mod desktop_native;
mod screen;

use desktop_native::desktop_native_action;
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
            desktop_native_action
        ])
        .setup(|app| {
            // System Tray Menu Setup
            let open_item = MenuItem::with_id(app, "open", "Open Jarvis", true, None::<&str>)?;
            let hide_item = MenuItem::with_id(app, "hide", "Minimize to Tray", true, None::<&str>)?;
            let shortcut_item = MenuItem::with_id(app, "shortcut", "Shortcut: Ctrl+Shift+J", false, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit Jarvis", true, None::<&str>)?;

            let tray_menu = Menu::with_items(
                app,
                &[
                    &open_item,
                    &hide_item,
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
                .on_menu_event(|app, event| match event.id.as_ref() {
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
