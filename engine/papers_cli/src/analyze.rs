//! `analyze`: page sizes, text geometry, page images and thumbnails, the perceptual hash and the
//! text signature.

use std::io::Write;
use std::path::{Path, PathBuf};

use image::RgbImage;
use papers_core::contract::{AnalyzeOutput, GeometryPage, PageSummary};
use papers_core::{EngineError, Limits, RefusalCode, Result, Sha256Hex};
use papers_pdf::{GeometryWriter, PdfBackend, PdfiumBackend};
use papers_sniff::Format;
use papers_store::{AtomicFile, Store, sync_written};

use crate::args::Source;
use crate::signature::Signature;

/// Widths of the page image and the thumbnail in pixels (plan section 11.2).
const PAGE_WIDTH: u32 = 1200;
const THUMB_WIDTH: u32 = 320;

/// What to analyze.
pub(crate) struct Request<'a> {
    pub(crate) sha256: &'a Sha256Hex,
    pub(crate) recipe: u16,
    pub(crate) source: Source,
}

/// The files written so far, in the folder of one recipe. They are synced to disk together, once,
/// before the answer names them: one sync after each file takes longer than rendering it.
struct Derived<'a> {
    store: &'a Store,
    folder: PathBuf,
    written: Vec<PathBuf>,
}

impl Derived<'_> {
    fn create(&self, name: &str) -> Result<AtomicFile> {
        AtomicFile::create(self.folder.join(name))
    }

    fn commit(&mut self, name: &str, file: AtomicFile) -> Result<()> {
        file.publish()?;
        self.written.push(self.folder.join(name));
        Ok(())
    }

    /// Makes the files durable and names them as the answer does.
    fn finish(self) -> Result<Vec<String>> {
        sync_written(&self.written)?;
        Ok(self
            .written
            .iter()
            .map(|path| self.store.relative(path))
            .collect())
    }

    fn jpeg(&mut self, name: &str, picture: &RgbImage) -> Result<()> {
        let mut file = self.create(name)?;
        papers_image::write_jpeg(picture, &mut file)?;
        file.flush()
            .map_err(EngineError::io("write a page image"))?;
        self.commit(name, file)
    }

    /// The page image of page `n` and its thumbnail.
    fn page_images(&mut self, n: u32, picture: &RgbImage) -> Result<()> {
        self.jpeg(&format!("pages/{n}.jpg"), picture)?;
        let thumb = papers_image::shrink_to_width(picture, THUMB_WIDTH)?;
        self.jpeg(&format!("thumbs/{n}.jpg"), &thumb)
    }
}

pub(crate) fn run(store: &Store, request: &Request<'_>, limits: &Limits) -> Result<AnalyzeOutput> {
    let folder = store.derived_dir(request.sha256, request.recipe);
    let path = match request.source {
        Source::Original => store.blob_path(request.sha256),
        Source::View => folder.join("view.pdf"),
    };
    if !path.is_file() {
        return Err(EngineError::BadArguments(
            "the store has no such file".to_owned(),
        ));
    }
    let sniffed = papers_sniff::sniff(&path)?;
    papers_sniff::check(&path, &sniffed)?;
    let mut derived = Derived {
        store,
        folder,
        written: Vec::new(),
    };
    match (request.source, sniffed.format) {
        (_, Format::Pdf) => pdf(derived, &path, limits),
        (Source::View, _) => Err(RefusalCode::Unreadable.into()),
        (Source::Original, Format::Image) => {
            let picture = papers_image::load(&path)?;
            picture_page(derived, &picture)
        }
        (Source::Original, Format::Heic) => {
            let picture = papers_image::load_heic(&path)?;
            // OCR cannot read HEIC, so it gets this copy at full size.
            derived.jpeg("image.jpg", &picture)?;
            picture_page(derived, &picture)
        }
        // Office, e-mail and text have pages only once they are a view PDF.
        _ => Ok(AnalyzeOutput {
            pages: Vec::new(),
            derived: Vec::new(),
            phash: None,
            minhash: None,
        }),
    }
}

fn summary(page: &GeometryPage) -> PageSummary {
    let chars: usize = page
        .lines
        .iter()
        .flat_map(|line| &line.words)
        .map(|word| word.t.chars().count())
        .sum();
    PageSummary {
        n: page.n,
        w_pt: page.w_pt,
        h_pt: page.h_pt,
        rotation: page.rotation,
        has_text: chars > 0,
        chars: u32::try_from(chars).unwrap_or(u32::MAX),
    }
}

fn pdf(mut derived: Derived<'_>, path: &Path, limits: &Limits) -> Result<AnalyzeOutput> {
    let library = std::env::var_os("PAPERS_PDFIUM_DIR").map(PathBuf::from);
    let backend = PdfiumBackend::load(library.as_deref())?;
    let file = backend.open(path)?;
    if file.page_count() > limits.max_pages {
        return Err(RefusalCode::TooManyPages.into());
    }
    let geometry = "geometry.json.zst";
    let mut writer = GeometryWriter::new(derived.create(geometry)?)?;
    let mut pages = Vec::new();
    let mut phash = None;
    let mut signature = Signature::default();
    for index in 0..file.page_count() {
        let page = file.page_geometry(index)?;
        let picture = file.render(index, PAGE_WIDTH)?;
        derived.page_images(page.n, &picture)?;
        phash.get_or_insert_with(|| papers_image::phash(&picture));
        writer.page(&page)?;
        for line in &page.lines {
            signature.add(&line.t);
        }
        pages.push(summary(&page));
    }
    let finished = writer.finish()?;
    derived.commit(geometry, finished)?;
    Ok(AnalyzeOutput {
        pages,
        derived: derived.finish()?,
        phash,
        minhash: signature.finish(),
    })
}

/// A picture is one page of its own size in pixels.
fn picture_page(mut derived: Derived<'_>, picture: &RgbImage) -> Result<AnalyzeOutput> {
    let (width, height) = picture.dimensions();
    let shown = papers_image::shrink_to_width(picture, PAGE_WIDTH)?;
    derived.page_images(1, &shown)?;
    let phash = Some(papers_image::phash(&shown));
    Ok(AnalyzeOutput {
        pages: vec![PageSummary {
            n: 1,
            w_pt: width as f32,
            h_pt: height as f32,
            rotation: 0,
            has_text: false,
            chars: 0,
        }],
        derived: derived.finish()?,
        phash,
        minhash: None,
    })
}
