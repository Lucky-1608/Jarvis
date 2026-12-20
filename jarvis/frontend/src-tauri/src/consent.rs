//! The webview and the paired server cannot answer the local approval prompt.
use std::sync::Mutex;
use std::time::{Duration, Instant};

static PROMPT: Mutex<()> = Mutex::new(());

pub fn confirm(action: &str, details: &[(&str, &str)]) -> Result<(), String> {
    let _guard = PROMPT
        .try_lock()
        .map_err(|_| "Another approval is pending")?;
    let started = Instant::now();
    let message = describe(action, details)?;
    if !ask(&message) || started.elapsed() > Duration::from_secs(30) {
        return Err("Desktop request declined or expired".into());
    }
    Ok(())
}

fn describe(action: &str, fields: &[(&str, &str)]) -> Result<String, String> {
    let mut body = format!("Allow this request once?\n\n{action}");
    for (label, value) in fields {
        if value.chars().any(|c| {
            c.is_control() || matches!(c, '\u{2028}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
        }) || value.len() > 512
        {
            return Err("Cannot display request safely".into());
        }
        body.push_str(&format!("\n{label}  {value:?}"));
    }
    if body.len() > 900 {
        return Err("Request is too long to review".into());
    }
    Ok(body)
}

#[cfg(target_os = "windows")]
fn ask(message: &str) -> bool {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        MessageBoxW, IDYES, MB_DEFBUTTON2, MB_ICONWARNING, MB_SETFOREGROUND, MB_TOPMOST, MB_YESNO,
    };
    let title: Vec<u16> = "Jarvis desktop approval\0".encode_utf16().collect();
    let text: Vec<u16> = message.encode_utf16().chain([0]).collect();
    // Both immutable, NUL-terminated buffers outlive this synchronous call.
    // MB_TOPMOST | MB_SETFOREGROUND ensures the native prompt is never hidden behind Jarvis.
    unsafe {
        MessageBoxW(
            std::ptr::null_mut(),
            text.as_ptr(),
            title.as_ptr(),
            MB_YESNO | MB_DEFBUTTON2 | MB_ICONWARNING | MB_SETFOREGROUND | MB_TOPMOST,
        ) == IDYES
    }
}

#[cfg(not(target_os = "windows"))]
fn ask(message: &str) -> bool {
    use std::process::Command;
    #[cfg(target_os = "macos")]
    let status = Command::new("/usr/bin/osascript")
        .args([
            "-e", "on run argv",
            "-e", "display dialog (item 1 of argv) buttons {\"Cancel\", \"Allow\"} default button 1 cancel button 1 with title \"Jarvis desktop approval\"",
            "-e", "end run", "--", message,
        ])
        .status();
    #[cfg(not(target_os = "macos"))]
    let status = Command::new("/usr/bin/zenity")
        .args([
            "--question",
            "--no-markup",
            "--default-cancel",
            "--title=Jarvis desktop approval",
            "--text",
            message,
        ])
        .status();
    status.is_ok_and(|s| s.success())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reject_unreviewable_fields() {
        for bad in ["a\0b", "a\nb", "a\u{202e}b", &"a".repeat(513)] {
            assert!(describe("Launch", &[("Target", bad)]).is_err());
        }
    }

    #[test]
    fn review_includes_all_fields_and_no_queued_prompts() {
        let description = describe("Run once", &[("Command", "dir"), ("Folder", "work")]).unwrap();
        assert!(description.contains("dir") && description.contains("work"));
        let _guard = PROMPT.lock().unwrap();
        assert_eq!(
            confirm("Capture", &[]).unwrap_err(),
            "Another approval is pending"
        );
    }
}
