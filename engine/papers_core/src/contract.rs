//! Every JSON document the engine writes (`docs/design/00_plan.md` section 11.2). The schema of
//! [`EngineContract`] is `contracts/engine/engine.schema.json`; the Python models are generated
//! from it, so a change here changes three files in one commit.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::error::{LimitKind, RefusalCode};

/// What a blob is, as the database column `blob.kind` stores it: a PDF, a raster image, an office
/// document (also RTF and `OpenDocument`), an e-mail message, text (also Markdown and HTML) or
/// anything else.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
#[expect(
    missing_docs,
    reason = "variant comments would turn the schema's string enum into a oneOf"
)]
pub enum Kind {
    Pdf,
    Image,
    Office,
    Email,
    Text,
    Other,
}

/// `store`: the file is in the store.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct StoreOutput {
    /// SHA-256 of the content, lower-case hex.
    pub sha256: String,
    /// Size in bytes.
    pub size: u64,
    /// Media type, decided from the bytes.
    pub mime: String,
    /// Kind of content.
    pub kind: Kind,
    /// Whether the store already held this content.
    pub existed: bool,
}

/// One page in the answer of `analyze`.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct PageSummary {
    /// Page number, from 1.
    pub n: u32,
    /// Width of the page as displayed, in points (pixels for an image).
    pub w_pt: f32,
    /// Height of the page as displayed, in points (pixels for an image).
    pub h_pt: f32,
    /// Stored rotation in degrees clockwise: 0, 90, 180 or 270.
    pub rotation: u16,
    /// Whether the page has any text.
    pub has_text: bool,
    /// Number of characters other than white space.
    pub chars: u32,
}

/// `analyze`: the pages and the files written beside them.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct AnalyzeOutput {
    /// The pages; empty when the content has none of its own (office, e-mail, text).
    pub pages: Vec<PageSummary>,
    /// The files written, relative to the store.
    pub derived: Vec<String>,
    /// Perceptual hash of the first page, for near-duplicate scans.
    pub phash: Option<i64>,
    /// `MinHash` of the text's word 5-shingles, for finding newer versions; none without text. The
    /// share of equal slots of two signatures estimates how alike the texts are.
    // Described without the lower bound of u32: datamodel-codegen wraps each bounded item of a
    // list that may be null in a model of its own.
    #[schemars(with = "Option<Vec<i64>>", length(equal = 128))]
    pub minhash: Option<Vec<u32>>,
}

/// The header lines of an e-mail.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, JsonSchema)]
pub struct MailHeaders {
    /// The sender, as `Name <address>`.
    pub from: Option<String>,
    /// The recipients.
    pub to: Vec<String>,
    /// The copy recipients.
    pub cc: Vec<String>,
    /// The subject.
    pub subject: Option<String>,
    /// The date in RFC 3339.
    pub date: Option<String>,
    /// The `Message-ID` without angle brackets.
    pub message_id: Option<String>,
}

/// One attached file, already in the store.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct Attachment {
    /// SHA-256 of the content.
    pub sha256: String,
    /// The name the message gives it, without any folder.
    pub filename: String,
    /// Media type, decided from the bytes.
    pub mime: String,
}

/// `mail`: the message taken apart.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct MailOutput {
    /// Header lines.
    pub headers: MailHeaders,
    /// The body as HTML, relative to the store; inline images are data URLs.
    pub body_html_path: Option<String>,
    /// The attached files.
    pub attachments: Vec<Attachment>,
}

/// How a file of a library differs from the manifest: `new` is not in it, `modified` has another
/// size or modification time, `unchanged` has both as before, `removed` is no longer on disk.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
#[expect(
    missing_docs,
    reason = "variant comments would turn the schema's string enum into a oneOf"
)]
pub enum Change {
    New,
    Modified,
    Unchanged,
    Removed,
}

/// `scan`: one line of NDJSON. With `--include <ext,ext,...>` only files with those extensions are
/// read and listed, and only such files of the manifest can be reported as removed.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct ScanEntry {
    /// Path below the scanned folder, `/` separated.
    pub rel_path: String,
    /// Size in bytes (for a removed file, the manifest's).
    pub size: u64,
    /// Modification time in whole seconds since 1970 (for a removed file, the manifest's).
    pub mtime: i64,
    /// SHA-256: computed for new and modified files, the manifest's for unchanged ones, none for
    /// removed ones and for files that could not be read.
    pub sha256: Option<String>,
    /// What changed.
    pub change: Change,
}

/// `verify`: whether a blob still has the content its name says.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct VerifyOutput {
    /// The blob asked about.
    pub sha256: String,
    /// Whether the store holds it.
    pub present: bool,
    /// Whether its content matches its name.
    pub ok: bool,
}

/// `version`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct VersionOutput {
    /// The program.
    pub name: String,
    /// Its version.
    pub version: String,
    /// The `PDFium` build it is made for.
    pub pdfium: String,
}

/// Exit code 3.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, JsonSchema)]
pub struct Refusal {
    /// Why.
    pub refused: RefusalCode,
}

/// Exit code 4.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, JsonSchema)]
pub struct LimitHit {
    /// Which limit.
    pub limit: LimitKind,
}

/// A box as `[x0, y0, x1, y1]` in fractions of the displayed page, origin top left.
pub type NormalBox = [f32; 4];

/// One word of `geometry.json.zst`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
pub struct Word {
    /// The text.
    pub t: String,
    /// The box.
    pub b: NormalBox,
}

/// One line of `geometry.json.zst`, in reading order.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
pub struct Line {
    /// The words joined by single spaces.
    pub t: String,
    /// The box around the words.
    pub b: NormalBox,
    /// The words.
    pub words: Vec<Word>,
}

/// One page of `geometry.json.zst`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
pub struct GeometryPage {
    /// Page number, from 1.
    pub n: u32,
    /// Width as displayed, in points.
    pub w_pt: f32,
    /// Height as displayed, in points.
    pub h_pt: f32,
    /// Stored rotation in degrees clockwise.
    pub rotation: u16,
    /// The lines.
    pub lines: Vec<Line>,
}

/// The content of `geometry.json.zst`: zstd-compressed JSON.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
pub struct Geometry {
    /// The pages in order.
    pub pages: Vec<GeometryPage>,
}

/// One sheet of a workbook, cut to what the viewer draws.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct Sheet {
    /// Its name.
    pub name: String,
    /// The cells' texts, row by row from the first; a row ends at its last cell with text.
    pub rows: Vec<Vec<String>>,
    /// Rows the file's sheet has, up to its last cell with text.
    pub total_rows: u32,
    /// Columns the file's sheet has, likewise.
    pub total_columns: u32,
}

/// The content of `sheet.json`: a workbook's sheets in order.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct SheetGrid {
    /// The sheets that hold cells.
    pub sheets: Vec<Sheet>,
}

/// `sheet`: the grid is written.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct SheetOutput {
    /// The files written, relative to the store.
    pub derived: Vec<String>,
}

/// One property per document, so that one schema file holds every type.
#[derive(Debug, Serialize, JsonSchema)]
pub struct EngineContract {
    /// `store`.
    pub store: StoreOutput,
    /// `analyze`.
    pub analyze: AnalyzeOutput,
    /// `mail`.
    pub mail: MailOutput,
    /// `sheet`.
    pub sheet: SheetOutput,
    /// `sheet.json`.
    pub sheet_grid: SheetGrid,
    /// One line of `scan`.
    pub scan: ScanEntry,
    /// `verify`.
    pub verify: VerifyOutput,
    /// `version`.
    pub version: VersionOutput,
    /// Exit code 3.
    pub refusal: Refusal,
    /// Exit code 4.
    pub limit_hit: LimitHit,
    /// `geometry.json.zst`.
    pub geometry: Geometry,
}
