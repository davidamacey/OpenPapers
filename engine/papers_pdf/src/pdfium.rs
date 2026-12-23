//! The `PDFium` backend. The library is loaded at run time (`scripts/fetch_pdfium.sh`).

use std::path::Path;
use std::sync::OnceLock;

use image::RgbImage;
use papers_core::contract::GeometryPage;
use papers_core::{EngineError, RefusalCode, Result};
use pdfium_render::prelude::{
    PdfDocument, PdfPage, PdfPageIndex, PdfPageRenderRotation, PdfPoints, PdfRenderConfig, Pdfium,
    PdfiumError, PdfiumInternalError,
};

use crate::transform::PageTransform;
use crate::words::{self, Axis, Glyph};
use crate::{PdfBackend, PdfFile};

/// The `PDFium` release the bindings are made for, the one `scripts/fetch_pdfium.sh` pins.
pub const PDFIUM_BUILD: &str = "chromium/8179";
/// Pixels across the virtual rendering that the page transform is read from.
const REFERENCE_WIDTH: i32 = 10_000;
/// Points between the reference points of the page transform.
const SPAN: f32 = 1_000.0;
/// A page is drawn at most this many times as high as it is wide.
const MAX_ASPECT: u32 = 4;

/// The library can be bound once in a process.
static PDFIUM: OnceLock<std::result::Result<Pdfium, String>> = OnceLock::new();

/// `PDFium`, loaded.
#[derive(Clone, Copy)]
pub struct PdfiumBackend {
    pdfium: &'static Pdfium,
}

impl PdfiumBackend {
    /// Loads the library from `folder`, or from the system's library path. Only the first call in a
    /// process loads anything.
    ///
    /// # Errors
    ///
    /// An internal error when the library cannot be loaded.
    pub fn load(folder: Option<&Path>) -> Result<Self> {
        let loaded = PDFIUM.get_or_init(|| {
            let bindings = match folder {
                Some(folder) => {
                    Pdfium::bind_to_library(Pdfium::pdfium_platform_library_name_at_path(folder))
                }
                None => Pdfium::bind_to_system_library(),
            };
            bindings.map(Pdfium::new).map_err(|error| error.to_string())
        });
        match loaded {
            Ok(pdfium) => Ok(Self { pdfium }),
            Err(error) => Err(EngineError::internal("load PDFium", error)),
        }
    }
}

impl PdfBackend for PdfiumBackend {
    fn open(&self, path: &Path) -> Result<Box<dyn PdfFile + '_>> {
        let document = self
            .pdfium
            .load_pdf_from_file(path, None)
            .map_err(load_error)?;
        let count = u32::try_from(document.pages().len()).map_err(|_| RefusalCode::Unreadable)?;
        Ok(Box::new(Opened { document, count }))
    }
}

struct Opened {
    document: PdfDocument<'static>,
    count: u32,
}

impl Opened {
    fn page(&self, index: u32) -> Result<PdfPage<'static>> {
        let index = PdfPageIndex::try_from(index).map_err(|_| RefusalCode::Unreadable)?;
        self.document.pages().get(index).map_err(load_error)
    }
}

impl PdfFile for Opened {
    fn page_count(&self) -> u32 {
        self.count
    }

    fn page_geometry(&self, index: u32) -> Result<GeometryPage> {
        let page = self.page(index)?;
        let (w_pt, h_pt) = (page.width().value, page.height().value);
        if w_pt <= 0.0 || h_pt <= 0.0 {
            return Err(RefusalCode::Unreadable.into());
        }
        let rotation = degrees(page.rotation().map_err(load_error)?);
        let glyphs = glyphs(&page, &transform(&page, w_pt)?, rotation)?;
        Ok(GeometryPage {
            n: index + 1,
            w_pt,
            h_pt,
            rotation,
            lines: words::lines(&glyphs, w_pt, h_pt),
        })
    }

    fn render(&self, index: u32, width: u32) -> Result<RgbImage> {
        let page = self.page(index)?;
        let pixels = |value: u32| i32::try_from(value).unwrap_or(i32::MAX);
        let config = PdfRenderConfig::new()
            .set_target_width(pixels(width))
            .set_maximum_height(pixels(width.saturating_mul(MAX_ASPECT)));
        let bitmap = page.render_with_config(&config).map_err(load_error)?;
        let picture = bitmap.as_image().map_err(load_error)?;
        Ok(picture.into_rgb8())
    }
}

fn degrees(rotation: PdfPageRenderRotation) -> u16 {
    match rotation {
        PdfPageRenderRotation::None => 0,
        PdfPageRenderRotation::Degrees90 => 90,
        PdfPageRenderRotation::Degrees180 => 180,
        PdfPageRenderRotation::Degrees270 => 270,
    }
}

/// Reads the page's own map from page space to display by asking where three points land.
fn transform(page: &PdfPage<'_>, width_pt: f32) -> Result<PageTransform> {
    let config = PdfRenderConfig::new().set_target_width(REFERENCE_WIDTH);
    let points_per_pixel = width_pt / REFERENCE_WIDTH as f32;
    let shown = |x: f32, y: f32| -> Result<(f32, f32)> {
        let (px, py) = page
            .points_to_pixels(PdfPoints::new(x), PdfPoints::new(y), &config)
            .map_err(load_error)?;
        Ok((px as f32 * points_per_pixel, py as f32 * points_per_pixel))
    };
    Ok(PageTransform::from_reference(
        shown(0.0, 0.0)?,
        shown(SPAN, 0.0)?,
        shown(0.0, SPAN)?,
        SPAN,
    ))
}

fn glyphs(page: &PdfPage<'_>, map: &PageTransform, rotation: u16) -> Result<Vec<Glyph>> {
    let text = page.text().map_err(load_error)?;
    let mut found = Vec::new();
    for character in text.chars().iter() {
        let Some(value) = character.unicode_char() else {
            continue;
        };
        // A character without a box cannot be highlighted.
        let Ok(bounds) = character.loose_bounds() else {
            continue;
        };
        let angle = character.angle_degrees().unwrap_or(0.0);
        found.push(Glyph {
            value,
            b: map.rect(
                bounds.left().value,
                bounds.bottom().value,
                bounds.right().value,
                bounds.top().value,
            ),
            axis: Axis::of(angle, rotation),
        });
    }
    Ok(found)
}

/// `PDFium` explains a failure only when loading; everything else is an unreadable file.
fn load_error(error: PdfiumError) -> EngineError {
    match error {
        PdfiumError::PdfiumLibraryInternalError(
            PdfiumInternalError::PasswordError | PdfiumInternalError::SecurityError,
        ) => RefusalCode::Encrypted.into(),
        PdfiumError::IoError(source) => EngineError::io("read the PDF")(source),
        _ => RefusalCode::Unreadable.into(),
    }
}
