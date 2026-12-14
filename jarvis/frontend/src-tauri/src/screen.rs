use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value};
use std::process::Command;

fn describe_png(bytes: &[u8]) -> Result<Value, String> {
    if bytes.len() > 32 * 1024 * 1024 {
        return Err("Screen capture exceeds the transfer limit".into());
    }
    let decoder = png::Decoder::new(std::io::Cursor::new(bytes));
    let mut reader = decoder.read_info().map_err(|_| "Invalid screenshot")?;
    let (width, height) = reader.info().size();
    if u64::from(width) * u64::from(height) > 34_000_000 {
        return Err("Unsupported screen size".into());
    }
    // Validate rows without allocating another full-size framebuffer.
    while reader.next_row().map_err(|_| "Invalid PNG data")?.is_some() {}
    reader.finish().map_err(|_| "Incomplete PNG")?;
    Ok(json!({
        "status": "success",
        "image_base64": STANDARD.encode(bytes),
        "width": width,
        "height": height
    }))
}

#[cfg(target_os = "windows")]
fn read_image() -> Result<Vec<u8>, String> {
    use std::os::windows::process::CommandExt;
    let script = r#"
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
try {
    $graphics = [System.Drawing.Graphics]::FromImage($bmp)
    try {
        $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    } finally { $graphics.Dispose() }
    $stream = [Console]::OpenStandardOutput()
    $bmp.Save($stream, [System.Drawing.Imaging.ImageFormat]::Png)
    $stream.Flush()
} finally { $bmp.Dispose() }
"#;
    let output = Command::new("powershell")
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .creation_flags(0x08000000)
        .output()
        .map_err(|_| "Unable to start screen capture")?;
    if !output.status.success() {
        return Err("Windows screen capture failed".into());
    }
    Ok(output.stdout)
}

#[cfg(target_os = "macos")]
fn read_image() -> Result<Vec<u8>, String> {
    let folder = tempfile::tempdir().map_err(|_| "No private capture directory")?;
    let path = folder.path().join("screen.png");
    let status = Command::new("/usr/sbin/screencapture")
        .args(["-x", "-C"])
        .arg(&path)
        .status()
        .map_err(|_| "Unable to start screencapture")?;
    if !status.success() {
        return Err("macOS screen capture failed".into());
    }
    std::fs::read(path).map_err(|_| "Unable to read captured image".into())
}

#[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
fn read_image() -> Result<Vec<u8>, String> {
    let output = Command::new("import")
        .args(["-window", "root", "png:-"])
        .output()
        .map_err(|_| "ImageMagick is unavailable")?;
    if !output.status.success() {
        return Err("X11 screen capture failed".into());
    }
    Ok(output.stdout)
}

pub fn capture() -> Result<Value, String> {
    super::consent::confirm(
        "Capture your screen and send the image to the connected server",
        &[],
    )?;
    describe_png(&read_image()?)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn actual_dimensions_and_failed_readback() {
        let mut png = Vec::new();
        {
            let encoder = png::Encoder::new(&mut png, 3, 2);
            encoder
                .write_header()
                .unwrap()
                .write_image_data(&[0; 6])
                .unwrap();
        }
        let answer = describe_png(&png).unwrap();
        assert_eq!(answer["width"], 3);
        assert_eq!(answer["height"], 2);
        assert_eq!(
            STANDARD
                .decode(answer["image_base64"].as_str().unwrap())
                .unwrap(),
            png
        );
        assert!(describe_png(b"no screenshot").is_err());
        assert!(describe_png(&png[..png.len() - 15]).is_err());
    }
}
