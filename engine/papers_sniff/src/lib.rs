//! Deciding a file's type from its bytes, never from its name, and refusing what must not be opened.
//!
//! `infer` names images and PDF from their magic numbers, `file-format` tells the office formats
//! inside ZIP containers apart, and `cfb` reads the streams of the older compound-file formats.

#![forbid(unsafe_code)]

mod container;
mod email;
mod html;

use std::fs::File;
use std::io::{BufReader, Read, Seek, SeekFrom};
use std::path::Path;

use file_format::FileFormat;
use papers_core::contract::Kind;
use papers_core::{EngineError, RefusalCode, Result};

const HEAD: u64 = 64 * 1024;
/// Where a complete PDF has its `%%EOF`: the end, with room for what some tools append.
const PDF_TAIL: u64 = 64 * 1024;
const ZIP_MAGIC: [&[u8]; 2] = [b"PK\x03\x04", b"PK\x05\x06"];
const CFB_MAGIC: &[u8] = &[0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1];

/// The formats the engine treats differently.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Format {
    /// PDF.
    Pdf,
    /// A raster image the `image` crate reads.
    Image,
    /// HEIC or HEIF.
    Heic,
    /// Office documents, including RTF and `OpenDocument`.
    Office,
    /// An RFC 5322 message.
    Eml,
    /// An Outlook `.msg` message.
    Msg,
    /// Text, Markdown or HTML.
    Text,
    /// Anything else.
    Other,
}

/// How the bytes are wrapped, which decides the checks before anything opens them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Container {
    /// Not a container.
    None,
    /// A ZIP archive.
    Zip,
    /// A compound file (OLE2).
    Cfb,
}

/// What a file is.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Sniffed {
    /// The format.
    pub format: Format,
    /// The media type.
    pub mime: String,
    /// The kind the database stores.
    pub kind: Kind,
    /// The wrapping.
    pub container: Container,
}

impl Sniffed {
    fn new(format: Format, mime: &str, container: Container) -> Self {
        let kind = match format {
            Format::Pdf => Kind::Pdf,
            Format::Image | Format::Heic => Kind::Image,
            Format::Office => Kind::Office,
            Format::Eml | Format::Msg => Kind::Email,
            Format::Text => Kind::Text,
            Format::Other => Kind::Other,
        };
        Self {
            format,
            mime: mime.to_owned(),
            kind,
            container,
        }
    }
}

/// What the file at `path` is. The name is not looked at.
///
/// # Errors
///
/// An I/O error, or `unreadable` for a compound file that cannot be parsed.
pub fn sniff(path: &Path) -> Result<Sniffed> {
    let head = read_head(path)?;
    if ZIP_MAGIC.iter().any(|magic| head.starts_with(magic)) {
        return by_file_format(path, Container::Zip);
    }
    if head.starts_with(CFB_MAGIC) {
        return container::sniff_cfb(path);
    }
    if let Some(found) = infer::get(&head).and_then(|t| by_magic(t.mime_type())) {
        return Ok(found);
    }
    if email::looks_like_email(&head) {
        return Ok(Sniffed::new(Format::Eml, "message/rfc822", Container::None));
    }
    if html::looks_like_html(&head) {
        return Ok(Sniffed::new(Format::Text, "text/html", Container::None));
    }
    by_file_format(path, Container::None)
}

/// Refuses what must not be parsed further: a ZIP bomb, an encrypted office file and a PDF that
/// stops before its end.
///
/// # Errors
///
/// `bomb`, `encrypted`, `truncated` or `unreadable`, or an I/O error.
pub fn check(path: &Path, sniffed: &Sniffed) -> Result<()> {
    match sniffed.container {
        Container::Zip => container::check_zip(path),
        Container::Cfb => container::check_cfb(path),
        Container::None if sniffed.format == Format::Pdf => check_pdf_end(path),
        Container::None => Ok(()),
    }
}

fn read_head(path: &Path) -> Result<Vec<u8>> {
    let mut head = Vec::new();
    File::open(path)
        .and_then(|file| file.take(HEAD).read_to_end(&mut head))
        .map_err(EngineError::io("read the file"))?;
    Ok(head)
}

/// The formats a magic number at the start settles.
fn by_magic(mime: &str) -> Option<Sniffed> {
    let format = match mime {
        "application/pdf" => Format::Pdf,
        "image/jpeg" | "image/png" | "image/gif" | "image/tiff" | "image/bmp" | "image/webp" => {
            Format::Image
        }
        "image/heif" | "image/heic" => Format::Heic,
        _ => return None,
    };
    Some(Sniffed::new(format, mime, Container::None))
}

fn by_file_format(path: &Path, container: Container) -> Result<Sniffed> {
    let file = File::open(path).map_err(EngineError::io("open the file"))?;
    let found = match FileFormat::from_reader(BufReader::new(file)) {
        Ok(found) => found,
        Err(_) if container == Container::Zip => return Err(RefusalCode::Unreadable.into()),
        Err(error) => return Err(EngineError::io("read the file")(error)),
    };
    let format = match found {
        FileFormat::PortableDocumentFormat => Format::Pdf,
        FileFormat::OfficeOpenXmlDocument
        | FileFormat::OfficeOpenXmlSpreadsheet
        | FileFormat::OfficeOpenXmlPresentation
        | FileFormat::OpendocumentText
        | FileFormat::OpendocumentSpreadsheet
        | FileFormat::OpendocumentPresentation
        | FileFormat::MicrosoftWordDocument
        | FileFormat::MicrosoftExcelSpreadsheet
        | FileFormat::MicrosoftPowerpointPresentation
        | FileFormat::RichTextFormat => Format::Office,
        FileFormat::HypertextMarkupLanguage | FileFormat::PlainText => Format::Text,
        _ => Format::Other,
    };
    Ok(Sniffed::new(format, found.media_type(), container))
}

fn check_pdf_end(path: &Path) -> Result<()> {
    let mut file = File::open(path).map_err(EngineError::io("open the file"))?;
    let size = file
        .metadata()
        .map_err(EngineError::io("stat the file"))?
        .len();
    let mut tail = Vec::new();
    file.seek(SeekFrom::Start(size.saturating_sub(PDF_TAIL)))
        .and_then(|_| file.read_to_end(&mut tail))
        .map_err(EngineError::io("read the file"))?;
    if tail.windows(5).any(|window| window == b"%%EOF") {
        Ok(())
    } else {
        Err(RefusalCode::Truncated.into())
    }
}
