//! Image orientation, resizing and perceptual hashes.
//!
//! Decoding is bounded: a picture above the pixel or memory limit is refused before it is read.

#![forbid(unsafe_code)]

mod heic;

use std::io::Write;
use std::path::Path;

use fast_image_resize::images::{Image, ImageRef};
use fast_image_resize::{PixelType, ResizeOptions, Resizer};
use image::metadata::Orientation;
use image::{DynamicImage, ImageDecoder, ImageError, ImageReader, Limits, RgbImage};
use image_hasher::{HashAlg, HasherConfig};
use papers_core::{EngineError, RefusalCode, Result};

pub use heic::load_heic;

/// Longest side of a picture that is decoded.
pub const MAX_SIDE: u32 = 20_000;
/// Most memory the decoded pixels of one picture may use.
pub const MAX_PIXEL_BYTES: u64 = 512 * 1024 * 1024;
const JPEG_QUALITY: u8 = 80;

/// Reads a JPEG, PNG, GIF, TIFF, BMP or `WebP` picture as RGB, turned as its EXIF data says.
///
/// # Errors
///
/// `too_large` above the limits, `unreadable` for a broken picture, or an I/O error.
pub fn load(path: &Path) -> Result<RgbImage> {
    let mut reader = ImageReader::open(path)
        .and_then(ImageReader::with_guessed_format)
        .map_err(EngineError::io("open the picture"))?;
    let mut limits = Limits::default();
    limits.max_image_width = Some(MAX_SIDE);
    limits.max_image_height = Some(MAX_SIDE);
    limits.max_alloc = Some(MAX_PIXEL_BYTES);
    reader.limits(limits);
    let mut decoder = reader.into_decoder().map_err(image_error)?;
    if decoder.total_bytes() > MAX_PIXEL_BYTES {
        return Err(RefusalCode::TooLarge.into());
    }
    // A broken EXIF block is no reason to refuse the picture.
    let orientation = decoder.orientation().unwrap_or(Orientation::NoTransforms);
    let mut picture = DynamicImage::from_decoder(decoder).map_err(image_error)?;
    picture.apply_orientation(orientation);
    Ok(picture.into_rgb8())
}

fn image_error(error: ImageError) -> EngineError {
    match error {
        ImageError::Limits(_) => RefusalCode::TooLarge.into(),
        ImageError::IoError(source) => EngineError::io("read the picture")(source),
        _ => RefusalCode::Unreadable.into(),
    }
}

/// `picture` scaled down to `width`, keeping its shape. A narrower picture is returned unchanged.
///
/// # Errors
///
/// An internal error when the resizer rejects the buffers.
pub fn shrink_to_width(picture: &RgbImage, width: u32) -> Result<RgbImage> {
    let (from_width, from_height) = picture.dimensions();
    if from_width <= width {
        return Ok(picture.clone());
    }
    let scaled = u64::from(from_height) * u64::from(width) / u64::from(from_width);
    let height = u32::try_from(scaled.max(1)).unwrap_or(u32::MAX);
    let source = ImageRef::new(from_width, from_height, picture.as_raw(), PixelType::U8x3)
        .map_err(|error| EngineError::internal("resize source", error))?;
    let mut target = Image::new(width, height, PixelType::U8x3);
    Resizer::new()
        .resize(&source, &mut target, &ResizeOptions::default())
        .map_err(|error| EngineError::internal("resize", error))?;
    RgbImage::from_raw(width, height, target.into_vec())
        .ok_or_else(|| EngineError::Internal("resize gave a short buffer".to_owned()))
}

/// Writes `picture` as a JPEG with 4:2:0 colour, encoded by libjpeg-turbo.
///
/// # Errors
///
/// An internal error when encoding fails, or an I/O error when writing.
pub fn write_jpeg(picture: &RgbImage, out: &mut impl Write) -> Result<()> {
    let width = picture.width() as usize;
    let source = turbojpeg::Image {
        pixels: picture.as_raw().as_slice(),
        width,
        pitch: width * 3,
        height: picture.height() as usize,
        format: turbojpeg::PixelFormat::RGB,
    };
    let jpeg = turbojpeg::compress(source, i32::from(JPEG_QUALITY), turbojpeg::Subsamp::Sub2x2)
        .map_err(|error| EngineError::internal("write a JPEG", error))?;
    out.write_all(&jpeg)
        .map_err(EngineError::io("write a JPEG"))
}

/// The 64-bit DCT perceptual hash (pHash) of `picture`, as the signed number the database column
/// holds. The threshold is the median: a mean is dominated by the constant term of the transform, so
/// every picture would get the same hash.
#[must_use]
pub fn phash(picture: &RgbImage) -> i64 {
    let hasher = HasherConfig::new()
        .hash_size(8, 8)
        .hash_alg(HashAlg::Median)
        .preproc_dct()
        .to_hasher();
    let hash = hasher.hash_image(picture);
    let mut bytes = [0_u8; 8];
    for (to, from) in bytes.iter_mut().zip(hash.as_bytes()) {
        *to = *from;
    }
    i64::from_be_bytes(bytes)
}
