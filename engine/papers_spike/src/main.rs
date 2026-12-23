//! Phase-0 prototype of PDF analysis with PDFium, measured against the same work in Python by
//! `scripts/spike/engine_vs_pypdfium.py`. Throwaway: `papers_pdf` replaces it.
//!
//! usage: `papers-spike <pdfium library folder> <pdf> <output folder> [--geometry-only]`
//!
//! Prints one JSON document: per page its size, rotation and words with boxes in PDF user space
//! (points, origin bottom left, unrotated), the seconds the work took and the peak memory.

#![forbid(unsafe_code)]

mod words;

use std::error::Error;
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::Instant;

use image::codecs::jpeg::JpegEncoder;
use pdfium_render::prelude::{PdfPage, PdfPageRenderRotation, PdfRenderConfig, Pdfium};
use serde::Serialize;

use crate::words::{Glyph, Word};

/// Widths of the page image and the thumbnail in pixels (the plan's sizes).
const PAGE_WIDTH: i32 = 1200;
const THUMB_WIDTH: i32 = 320;
const JPEG_QUALITY: u8 = 80;

#[derive(Serialize)]
struct Page {
    n: usize,
    w_pt: f32,
    h_pt: f32,
    rotation: u16,
    chars: usize,
    words: Vec<Word>,
}

#[derive(Serialize)]
struct Report {
    pages: Vec<Page>,
    elapsed_s: f64,
    peak_rss_kib: Option<u64>,
}

struct Arguments {
    library: PathBuf,
    pdf: PathBuf,
    out: PathBuf,
    images: bool,
}

fn arguments() -> Option<Arguments> {
    let given: Vec<String> = std::env::args().skip(1).collect();
    let (paths, images) = match given.as_slice() {
        [a, b, c] => ([a, b, c], true),
        [a, b, c, flag] if flag == "--geometry-only" => ([a, b, c], false),
        _ => return None,
    };
    let [library, pdf, out] = paths.map(PathBuf::from);
    Some(Arguments {
        library,
        pdf,
        out,
        images,
    })
}

fn degrees(rotation: PdfPageRenderRotation) -> u16 {
    match rotation {
        PdfPageRenderRotation::None => 0,
        PdfPageRenderRotation::Degrees90 => 90,
        PdfPageRenderRotation::Degrees180 => 180,
        PdfPageRenderRotation::Degrees270 => 270,
    }
}

fn glyphs(page: &PdfPage<'_>) -> Result<Vec<Glyph>, Box<dyn Error>> {
    let text = page.text()?;
    let mut found = Vec::new();
    for character in text.chars().iter() {
        let Some(value) = character.unicode_char() else {
            continue;
        };
        let bounds = character.loose_bounds()?;
        found.push(Glyph {
            value,
            bounds: [
                bounds.left().value,
                bounds.bottom().value,
                bounds.right().value,
                bounds.top().value,
            ],
        });
    }
    Ok(found)
}

fn write_jpeg(page: &PdfPage<'_>, width: i32, path: &Path) -> Result<(), Box<dyn Error>> {
    let config = PdfRenderConfig::new().set_target_width(width);
    let pixels = page.render_with_config(&config)?.as_image()?.into_rgb8();
    let mut file = BufWriter::new(File::create(path)?);
    JpegEncoder::new_with_quality(&mut file, JPEG_QUALITY).encode_image(&pixels)?;
    file.flush()?;
    Ok(())
}

/// The most memory this process has held (`VmHWM`, Linux). Unlike `ru_maxrss` it does not include
/// what the process that started this one held.
fn peak_rss_kib() -> Option<u64> {
    let status = std::fs::read_to_string("/proc/self/status").ok()?;
    let line = status
        .lines()
        .find_map(|line| line.strip_prefix("VmHWM:"))?;
    line.split_whitespace().next()?.parse().ok()
}

fn analyze(arguments: &Arguments) -> Result<Report, Box<dyn Error>> {
    let library = Pdfium::pdfium_platform_library_name_at_path(&arguments.library);
    let pdfium = Pdfium::new(Pdfium::bind_to_library(library)?);
    let started = Instant::now();
    let document = pdfium.load_pdf_from_file(&arguments.pdf, None)?;
    std::fs::create_dir_all(&arguments.out)?;
    let mut pages = Vec::new();
    for (index, page) in document.pages().iter().enumerate() {
        let n = index + 1;
        let glyphs = glyphs(&page)?;
        if arguments.images {
            write_jpeg(
                &page,
                PAGE_WIDTH,
                &arguments.out.join(format!("page-{n}.jpg")),
            )?;
            write_jpeg(
                &page,
                THUMB_WIDTH,
                &arguments.out.join(format!("thumb-{n}.jpg")),
            )?;
        }
        pages.push(Page {
            n,
            w_pt: page.width().value,
            h_pt: page.height().value,
            rotation: degrees(page.rotation()?),
            chars: glyphs.len(),
            words: words::group(&glyphs),
        });
    }
    let elapsed_s = started.elapsed().as_secs_f64();
    Ok(Report {
        pages,
        elapsed_s,
        peak_rss_kib: peak_rss_kib(),
    })
}

fn main() -> ExitCode {
    let Some(arguments) = arguments() else {
        eprintln!("usage: papers-spike <library folder> <pdf> <output folder> [--geometry-only]");
        return ExitCode::from(2);
    };
    let printed = analyze(&arguments).and_then(|report| {
        serde_json::to_writer(std::io::stdout().lock(), &report)?;
        Ok(())
    });
    match printed {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("papers-spike: {error}");
            ExitCode::from(5)
        }
    }
}
