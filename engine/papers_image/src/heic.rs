//! HEIC pictures, through the system's libheif (LGPL-3.0, linked dynamically).
//!
//! libheif applies the rotation and mirroring stored in the file while decoding.

use std::path::Path;

use image::RgbImage;
use libheif_rs::{ColorSpace, HeifContext, LibHeif, RgbChroma};
use papers_core::{EngineError, RefusalCode, Result};

use crate::{MAX_PIXEL_BYTES, MAX_SIDE};

/// Reads the primary picture of a HEIC file as RGB.
///
/// # Errors
///
/// `too_large` above the limits, `unreadable` for a broken file, or an internal error for a path
/// that is not UTF-8.
pub fn load_heic(path: &Path) -> Result<RgbImage> {
    let unreadable = |_: libheif_rs::HeifError| EngineError::from(RefusalCode::Unreadable);
    let name = path
        .to_str()
        .ok_or_else(|| EngineError::Internal("a store path is not UTF-8".to_owned()))?;
    let context = HeifContext::read_from_file(name).map_err(unreadable)?;
    let handle = context.primary_image_handle().map_err(unreadable)?;
    let (width, height) = (handle.width(), handle.height());
    if width > MAX_SIDE
        || height > MAX_SIDE
        || u64::from(width) * u64::from(height) * 3 > MAX_PIXEL_BYTES
    {
        return Err(RefusalCode::TooLarge.into());
    }
    let decoded = LibHeif::new()
        .decode(&handle, ColorSpace::Rgb(RgbChroma::Rgb), None)
        .map_err(unreadable)?;
    let plane = decoded
        .planes()
        .interleaved
        .ok_or_else(|| EngineError::from(RefusalCode::Unreadable))?;
    let row = plane.width as usize * 3;
    if row == 0 || plane.stride < row {
        return Err(RefusalCode::Unreadable.into());
    }
    let mut pixels = Vec::with_capacity(row * plane.height as usize);
    for line in plane
        .data
        .chunks_exact(plane.stride)
        .take(plane.height as usize)
    {
        pixels.extend_from_slice(&line[..row]);
    }
    RgbImage::from_raw(plane.width, plane.height, pixels)
        .ok_or_else(|| RefusalCode::Unreadable.into())
}
