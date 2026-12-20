//! FrameGuard: Single-App Capture Masking, ROI Change-Gated Diffing & `>BdI` Binary Frames.
//!
//! Minimizes bandwidth, latency, and privacy exposure before sending screen frames to Azure:
//! - Masks out all pixels outside a target window rectangle (`mask_outside_rect`) so
//!   background apps never leak into cloud captures.
//! - Tracks the previous RGBA frame and skips unchanged frames (`changed = false`) or
//!   crops tightly to the changed ROI bounding box (`compute_roi_diff`).
//! - Encodes compact 13-byte big-endian `>BdI` binary frames matching `wire_protocol.py`.

use std::sync::{Mutex, OnceLock};

pub const BINARY_HEADER_SIZE: usize = 13;

#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FrameKind {
    JpegScreen = 1,
    Pcm16AudioIn = 2,
    Pcm16AudioOut = 3,
    RoiJpegDiff = 4,
}

/// Pack a compact 13-byte `>BdI` binary frame header + payload.
pub fn encode_binary_frame(kind: FrameKind, timestamp_s: f64, seq: u32, payload: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(BINARY_HEADER_SIZE + payload.len());
    out.push(kind as u8);
    out.extend_from_slice(&timestamp_s.to_be_bytes());
    out.extend_from_slice(&seq.to_be_bytes());
    out.extend_from_slice(payload);
    out
}

/// Decode a compact 13-byte `>BdI` binary frame.
pub fn decode_binary_frame(raw: &[u8]) -> Result<(u8, f64, u32, &[u8]), String> {
    if raw.len() < BINARY_HEADER_SIZE {
        return Err(format!("Binary frame too short: {} bytes", raw.len()));
    }
    let kind = raw[0];
    let mut ts_bytes = [0u8; 8];
    ts_bytes.copy_from_slice(&raw[1..9]);
    let mut seq_bytes = [0u8; 4];
    seq_bytes.copy_from_slice(&raw[9..13]);
    Ok((
        kind,
        f64::from_be_bytes(ts_bytes),
        u32::from_be_bytes(seq_bytes),
        &raw[BINARY_HEADER_SIZE..],
    ))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PixelRect {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
}

/// Zero-out (blackout) all pixels outside `keep` in an RGBA buffer so only the
/// active target window is visible before encoding and uploading to Azure.
pub fn mask_outside_rect(rgba: &mut [u8], width: u32, height: u32, keep: PixelRect) {
    let w = width as usize;
    let h = height as usize;
    if rgba.len() < w * h * 4 {
        return;
    }
    let x0 = (keep.x as usize).min(w);
    let y0 = (keep.y as usize).min(h);
    let x1 = keep.x.saturating_add(keep.width).min(width) as usize;
    let y1 = keep.y.saturating_add(keep.height).min(height) as usize;

    for y in 0..h {
        let row_start = y * w * 4;
        if y < y0 || y >= y1 {
            for px in rgba[row_start..row_start + w * 4].chunks_exact_mut(4) {
                px[0] = 0;
                px[1] = 0;
                px[2] = 0;
                px[3] = 255;
            }
            continue;
        }
        for x in 0..x0 {
            let idx = row_start + x * 4;
            rgba[idx] = 0;
            rgba[idx + 1] = 0;
            rgba[idx + 2] = 0;
            rgba[idx + 3] = 255;
        }
        for x in x1..w {
            let idx = row_start + x * 4;
            rgba[idx] = 0;
            rgba[idx + 1] = 0;
            rgba[idx + 2] = 0;
            rgba[idx + 3] = 255;
        }
    }
}

/// Crop a sub-rectangle out of an RGBA image.
pub fn crop_rgba(rgba: &[u8], width: u32, height: u32, rect: PixelRect) -> Vec<u8> {
    let w = width as usize;
    let x0 = (rect.x as usize).min(w);
    let y0 = (rect.y as usize).min(height as usize);
    let cw = (rect.width as usize).min(w.saturating_sub(x0));
    let ch = (rect.height as usize).min((height as usize).saturating_sub(y0));
    let mut out = Vec::with_capacity(cw * ch * 4);
    for row in 0..ch {
        let start = ((y0 + row) * w + x0) * 4;
        let end = start + cw * 4;
        out.extend_from_slice(&rgba[start..end]);
    }
    out
}

/// Downscale an RGBA image with fast box-area / nearest-neighbor sampling.
pub fn downscale_rgba(rgba: &[u8], width: u32, height: u32, dst_w: u32, dst_h: u32) -> Vec<u8> {
    if dst_w == 0 || dst_h == 0 || width == 0 || height == 0 {
        return Vec::new();
    }
    let sw = width as usize;
    let sh = height as usize;
    let dw = dst_w as usize;
    let dh = dst_h as usize;
    let mut out = vec![0u8; dw * dh * 4];
    for y in 0..dh {
        let sy = (y * sh) / dh;
        let src_row = sy * sw;
        let dst_row = y * dw;
        for x in 0..dw {
            let sx = (x * sw) / dw;
            let si = (src_row + sx) * 4;
            let di = (dst_row + x) * 4;
            out[di] = rgba[si];
            out[di + 1] = rgba[si + 1];
            out[di + 2] = rgba[si + 2];
            out[di + 3] = 255;
        }
    }
    out
}

/// Encode an RGBA buffer as a compact 24-bit RGB PNG using fast compression.
pub fn encode_rgba_png(rgba: &[u8], width: u32, height: u32) -> Result<Vec<u8>, String> {
    if width == 0 || height == 0 {
        return Err("Cannot encode empty image".into());
    }
    let pixel_count = (width as usize) * (height as usize);
    if rgba.len() < pixel_count * 4 {
        return Err("RGBA buffer smaller than dimensions".into());
    }
    // Strip unused alpha channel (25% smaller raw payload and faster zlib)
    let mut rgb = Vec::with_capacity(pixel_count * 3);
    for px in rgba[..pixel_count * 4].chunks_exact(4) {
        rgb.push(px[0]);
        rgb.push(px[1]);
        rgb.push(px[2]);
    }
    let mut buf = Vec::new();
    {
        let mut encoder = png::Encoder::new(&mut buf, width, height);
        encoder.set_color(png::ColorType::Rgb);
        encoder.set_depth(png::BitDepth::Eight);
        encoder.set_compression(png::Compression::Fast);
        let mut writer = encoder
            .write_header()
            .map_err(|e| format!("PNG header failed: {}", e))?;
        writer
            .write_image_data(&rgb)
            .map_err(|e| format!("PNG write failed: {}", e))?;
    }
    Ok(buf)
}

/// Encode an RGBA screen capture cleanly under `max_bytes` for low-latency cloud WS transport.
/// Downscales proportionally when wider than `max_width` or if the PNG exceeds `max_bytes`.
pub fn encode_rgba_compact_png(
    rgba: &[u8],
    width: u32,
    height: u32,
    max_width: u32,
    max_bytes: usize,
) -> Result<(Vec<u8>, u32, u32), String> {
    if width == 0 || height == 0 {
        return Err("Cannot encode empty image".into());
    }
    let mut target_w = if max_width > 0 && width > max_width {
        max_width
    } else {
        width
    };
    let mut target_h = ((height as u64 * target_w as u64) / width as u64).max(1) as u32;

    for _attempt in 0..4 {
        let png = if target_w == width && target_h == height {
            encode_rgba_png(rgba, width, height)?
        } else {
            let scaled = downscale_rgba(rgba, width, height, target_w, target_h);
            encode_rgba_png(&scaled, target_w, target_h)?
        };
        if max_bytes == 0 || png.len() <= max_bytes || target_w <= 640 {
            return Ok((png, target_w, target_h));
        }
        target_w = ((target_w as f64) * 0.75).round().max(640.0) as u32;
        target_h = ((height as u64 * target_w as u64) / width as u64).max(1) as u32;
    }

    let scaled = downscale_rgba(rgba, width, height, target_w, target_h);
    let png = encode_rgba_png(&scaled, target_w, target_h)?;
    Ok((png, target_w, target_h))
}

#[derive(Clone, Debug, PartialEq)]
pub struct RoiDiffOutcome {
    pub changed: bool,
    pub change_ratio: f64,
    pub roi: Option<PixelRect>,
}

/// Tracks the last captured frame per stream key and computes change-gated ROI diffs.
pub struct RoiDiffTracker {
    prev_width: u32,
    prev_height: u32,
    prev_rgba: Vec<u8>,
}

impl RoiDiffTracker {
    pub fn new() -> Self {
        Self {
            prev_width: 0,
            prev_height: 0,
            prev_rgba: Vec::new(),
        }
    }

    pub fn reset(&mut self) {
        self.prev_width = 0;
        self.prev_height = 0;
        self.prev_rgba.clear();
    }

    /// Compare `curr_rgba` against the previous frame.
    /// Returns `changed = false` if pixel diff ratio < `min_change_ratio`.
    pub fn diff_and_update(
        &mut self,
        curr_rgba: &[u8],
        width: u32,
        height: u32,
        min_change_ratio: f64,
    ) -> RoiDiffOutcome {
        let total_pixels = (width as usize).saturating_mul(height as usize);
        if total_pixels == 0 || curr_rgba.len() < total_pixels * 4 {
            return RoiDiffOutcome {
                changed: false,
                change_ratio: 0.0,
                roi: None,
            };
        }

        // First frame or resolution change -> send full frame
        if self.prev_width != width
            || self.prev_height != height
            || self.prev_rgba.len() != curr_rgba.len()
        {
            self.prev_width = width;
            self.prev_height = height;
            self.prev_rgba = curr_rgba.to_vec();
            return RoiDiffOutcome {
                changed: true,
                change_ratio: 1.0,
                roi: Some(PixelRect {
                    x: 0,
                    y: 0,
                    width,
                    height,
                }),
            };
        }

        let mut min_x = width;
        let mut min_y = height;
        let mut max_x = 0u32;
        let mut max_y = 0u32;
        let mut changed_pixels = 0usize;

        for y in 0..height {
            let row = (y as usize) * (width as usize) * 4;
            for x in 0..width {
                let i = row + (x as usize) * 4;
                let dr = curr_rgba[i].abs_diff(self.prev_rgba[i]);
                let dg = curr_rgba[i + 1].abs_diff(self.prev_rgba[i + 1]);
                let db = curr_rgba[i + 2].abs_diff(self.prev_rgba[i + 2]);
                if dr > 8 || dg > 8 || db > 8 {
                    changed_pixels += 1;
                    if x < min_x {
                        min_x = x;
                    }
                    if y < min_y {
                        min_y = y;
                    }
                    if x > max_x {
                        max_x = x;
                    }
                    if y > max_y {
                        max_y = y;
                    }
                }
            }
        }

        let ratio = changed_pixels as f64 / total_pixels as f64;
        if changed_pixels == 0 || ratio < min_change_ratio {
            return RoiDiffOutcome {
                changed: false,
                change_ratio: ratio,
                roi: None,
            };
        }

        self.prev_rgba.copy_from_slice(curr_rgba);
        // Add a small 8px pad around the ROI so edge context is preserved
        let pad = 8u32;
        let rx = min_x.saturating_sub(pad);
        let ry = min_y.saturating_sub(pad);
        let rx2 = max_x.saturating_add(1 + pad).min(width);
        let ry2 = max_y.saturating_add(1 + pad).min(height);
        RoiDiffOutcome {
            changed: true,
            change_ratio: ratio,
            roi: Some(PixelRect {
                x: rx,
                y: ry,
                width: rx2.saturating_sub(rx),
                height: ry2.saturating_sub(ry),
            }),
        }
    }
}

static ROI_TRACKER: OnceLock<Mutex<RoiDiffTracker>> = OnceLock::new();

pub fn global_roi_tracker() -> &'static Mutex<RoiDiffTracker> {
    ROI_TRACKER.get_or_init(|| Mutex::new(RoiDiffTracker::new()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn binary_frame_roundtrip() {
        let payload = b"jpeg-bytes-123";
        let encoded = encode_binary_frame(FrameKind::RoiJpegDiff, 1734700000.5, 42, payload);
        assert_eq!(encoded.len(), BINARY_HEADER_SIZE + payload.len());
        let (kind, ts, seq, body) = decode_binary_frame(&encoded).unwrap();
        assert_eq!(kind, FrameKind::RoiJpegDiff as u8);
        assert!((ts - 1734700000.5).abs() < 1e-6);
        assert_eq!(seq, 42);
        assert_eq!(body, payload);
    }

    #[test]
    fn single_app_mask_blacks_out_background() {
        let mut img = vec![200u8; 4 * 4 * 4];
        mask_outside_rect(
            &mut img,
            4,
            4,
            PixelRect {
                x: 1,
                y: 1,
                width: 2,
                height: 2,
            },
        );
        // Corner (0,0) must be blacked out
        assert_eq!(&img[0..4], &[0, 0, 0, 255]);
        // Inside (1,1) stays untouched
        let inside = (1 * 4 + 1) * 4;
        assert_eq!(&img[inside..inside + 3], &[200, 200, 200]);
    }

    #[test]
    fn roi_diff_skips_identical_and_crops_changes() {
        let mut tracker = RoiDiffTracker::new();
        let frame1 = vec![10u8; 20 * 20 * 4];
        let first = tracker.diff_and_update(&frame1, 20, 20, 0.005);
        assert!(first.changed);

        // Identical frame must be skipped (0 bandwidth)
        let second = tracker.diff_and_update(&frame1, 20, 20, 0.005);
        assert!(!second.changed);
        assert!(second.roi.is_none());

        // Modify a small patch around (10, 10)
        let mut frame3 = frame1.clone();
        for y in 10..13 {
            for x in 10..13 {
                let idx = (y * 20 + x) * 4;
                frame3[idx] = 250;
            }
        }
        let third = tracker.diff_and_update(&frame3, 20, 20, 0.005);
        assert!(third.changed);
        let roi = third.roi.unwrap();
        assert!(roi.x <= 10 && roi.y <= 10);
        assert!(roi.width > 0 && roi.height > 0);
    }

    #[test]
    fn compact_png_scales_full_hd_under_limit() {
        let w = 1920u32;
        let h = 1200u32;
        let mut rgba = vec![0u8; (w * h * 4) as usize];
        for y in 0..h {
            for x in 0..w {
                let idx = ((y * w + x) * 4) as usize;
                rgba[idx] = (x % 256) as u8;
                rgba[idx + 1] = (y % 256) as u8;
                rgba[idx + 2] = ((x ^ y) % 256) as u8;
                rgba[idx + 3] = 255;
            }
        }
        let (png, out_w, out_h) = encode_rgba_compact_png(&rgba, w, h, 1280, 550_000).unwrap();
        assert_eq!(&png[..8], b"\x89PNG\r\n\x1a\n");
        assert!(out_w <= 1280 && out_h <= 800);
        assert!(png.len() <= 550_000, "PNG too large: {} bytes", png.len());
    }
}
