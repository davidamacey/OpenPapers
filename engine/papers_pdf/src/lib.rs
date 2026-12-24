//! PDF pages, text geometry and page images behind a backend trait (`PDFium`).
//!
//! Rotation and the PDF's bottom-left origin are handled here and nowhere else: everything this
//! crate hands out is in the page as it is displayed, origin top left.

#![forbid(unsafe_code)]

mod pdfium;
mod transform;
mod words;
mod writer;

use std::path::Path;

use image::RgbImage;
use papers_core::Result;
use papers_core::contract::GeometryPage;

pub use pdfium::{PDFIUM_BUILD, PdfiumBackend};
pub use writer::GeometryWriter;

/// A library that opens PDF files.
pub trait PdfBackend {
    /// Opens the file at `path`.
    ///
    /// # Errors
    ///
    /// `encrypted` or `unreadable`, or an I/O error.
    fn open(&self, path: &Path) -> Result<Box<dyn PdfFile + '_>>;
}

/// An open PDF. Pages are counted from 0.
pub trait PdfFile {
    /// Number of pages.
    fn page_count(&self) -> u32;

    /// Size, rotation and lines of one page.
    ///
    /// # Errors
    ///
    /// `unreadable` when the page cannot be parsed.
    fn page_geometry(&self, index: u32) -> Result<GeometryPage>;

    /// The page as a picture `width` pixels wide (a very tall page is narrower).
    ///
    /// # Errors
    ///
    /// `unreadable` when the page cannot be drawn.
    fn render(&self, index: u32, width: u32) -> Result<RgbImage>;
}
