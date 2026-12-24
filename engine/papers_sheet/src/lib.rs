//! A workbook as a bounded grid of cell texts (`docs/design/00_plan.md` section 6), the shape the
//! web's `SheetView` draws. calamine reads it: <https://docs.rs/calamine/0.40.0/calamine/>.
//!
//! An xlsx is read cell by cell. calamine builds an xls or ods sheet in memory as a whole
//! rectangle; a hostile one that is mostly empty runs into the engine's memory limit.

#![forbid(unsafe_code)]

use std::fs::File;
use std::io::BufReader;
use std::path::Path;

use calamine::{
    Data, ExcelDateTime, Ods, OdsError, Reader, SheetType, Xls, XlsError, Xlsx, XlsxError,
    open_workbook,
};
use papers_core::contract::{Sheet, SheetGrid};
use papers_core::{EngineError, RefusalCode, Result};

/// What the viewer draws (`frontend/src/lib/viewer/sheet.ts`).
const MAX_SHEETS: usize = 100;
const MAX_ROWS: u32 = 10_000;
const MAX_COLUMNS: u32 = 200;
/// A longer cell is cut and ends with an ellipsis.
const MAX_CELL_CHARS: usize = 2_000;
/// What the whole grid may take, shared evenly by its sheets.
const MAX_GRID_BYTES: usize = 20 * 1024 * 1024;
/// What an empty cell or row costs in JSON.
const EMPTY_BYTES: usize = 3;

const XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const XLS: &str = "application/vnd.ms-excel";
const ODS: &str = "application/vnd.oasis.opendocument.spreadsheet";

/// The grid of the workbook at `path`, whose media type the sniffer found.
///
/// # Errors
///
/// `unreadable` for what is no workbook or cannot be parsed, `encrypted` for a password.
pub fn read(path: &Path, mime: &str) -> Result<SheetGrid> {
    match mime {
        XLSX => {
            let failed = |error: XlsxError| refusal(matches!(error, XlsxError::Password));
            let mut book: Xlsx<BufReader<File>> = open_workbook(path).map_err(failed)?;
            let names = worksheets(&book);
            grid(names, |name, cells| {
                let mut reader = book.worksheet_cells_reader(name).map_err(failed)?;
                while let Some(cell) = reader.next_cell().map_err(failed)? {
                    let (row, column) = cell.get_position();
                    cells.put(row, column, text(&Data::from(cell.get_value().clone())));
                }
                Ok(())
            })
        }
        XLS => {
            let failed = |error: XlsError| refusal(matches!(error, XlsError::Password));
            ranges(open_workbook::<Xls<_>, _>(path).map_err(failed)?, failed)
        }
        ODS => {
            let failed = |error: OdsError| refusal(matches!(error, OdsError::Password));
            ranges(open_workbook::<Ods<_>, _>(path).map_err(failed)?, failed)
        }
        _ => Err(RefusalCode::Unreadable.into()),
    }
}

fn refusal(password: bool) -> EngineError {
    if password {
        RefusalCode::Encrypted.into()
    } else {
        RefusalCode::Unreadable.into()
    }
}

/// The names of the sheets that hold cells: charts, dialogs and macros are left out.
fn worksheets<R: Reader<BufReader<File>>>(book: &R) -> Vec<String> {
    book.sheets_metadata()
        .iter()
        .filter(|sheet| sheet.typ == SheetType::WorkSheet)
        .take(MAX_SHEETS)
        .map(|sheet| sheet.name.clone())
        .collect()
}

/// The grid of a format calamine reads a sheet at a time.
fn ranges<R: Reader<BufReader<File>>>(
    mut book: R,
    failed: impl Fn(R::Error) -> EngineError,
) -> Result<SheetGrid> {
    grid(worksheets(&book), |name, cells| {
        let range = book.worksheet_range(name).map_err(&failed)?;
        // Used cells count from the range's first cell, not from A1.
        let (top, left) = range.start().unwrap_or_default();
        for (row, column, value) in range.used_cells() {
            let row = top.saturating_add(row as u32);
            cells.put(row, left.saturating_add(column as u32), text(value));
        }
        Ok(())
    })
}

/// One sheet for each name, filled by `fill`.
fn grid(
    names: Vec<String>,
    mut fill: impl FnMut(&str, &mut Cells) -> Result<()>,
) -> Result<SheetGrid> {
    let share = MAX_GRID_BYTES / names.len().max(1);
    let sheets = names
        .into_iter()
        .map(|name| {
            let mut cells = Cells::new(share);
            fill(&name, &mut cells)?;
            Ok(Sheet {
                name,
                rows: cells.rows,
                total_rows: cells.total_rows,
                total_columns: cells.total_columns,
            })
        })
        .collect::<Result<_>>()?;
    Ok(SheetGrid { sheets })
}

/// The cells kept of one sheet. A row or column ends at its last cell with text.
struct Cells {
    rows: Vec<Vec<String>>,
    total_rows: u32,
    total_columns: u32,
    /// Rows from this one on are not kept.
    end: u32,
    bytes_left: usize,
}

impl Cells {
    fn new(bytes: usize) -> Self {
        Self {
            rows: Vec::new(),
            total_rows: 0,
            total_columns: 0,
            end: MAX_ROWS,
            bytes_left: bytes,
        }
    }

    fn put(&mut self, row: u32, column: u32, value: String) {
        if value.is_empty() {
            return;
        }
        self.total_rows = self.total_rows.max(row.saturating_add(1));
        self.total_columns = self.total_columns.max(column.saturating_add(1));
        if row >= self.end || column >= MAX_COLUMNS {
            return;
        }
        let (row_at, column_at) = (row as usize, column as usize);
        let new_rows = (row_at + 1).saturating_sub(self.rows.len());
        let width = self.rows.get(row_at).map_or(0, Vec::len);
        let new_cells = (column_at + 1).saturating_sub(width);
        let value = clipped(value);
        let cost = value.len() + EMPTY_BYTES * (new_rows + new_cells);
        let Some(left) = self.bytes_left.checked_sub(cost) else {
            // The grid is full: it ends before this row.
            self.end = row;
            self.rows.truncate(row_at);
            return;
        };
        self.bytes_left = left;
        if new_rows > 0 {
            self.rows.resize_with(row_at + 1, Vec::new);
        }
        let line = &mut self.rows[row_at];
        if new_cells > 0 {
            line.resize_with(column_at + 1, String::new);
        }
        line[column_at] = value;
    }
}

fn clipped(mut value: String) -> String {
    if value.chars().nth(MAX_CELL_CHARS).is_some() {
        let end = value
            .char_indices()
            .nth(MAX_CELL_CHARS - 1)
            .map_or(value.len(), |(at, _)| at);
        value.truncate(end);
        value.push('…');
    }
    value
}

/// A cell as a spreadsheet shows it without its number format.
fn text(value: &Data) -> String {
    match value {
        Data::Empty => String::new(),
        Data::String(text) | Data::DurationIso(text) => text.clone(),
        Data::DateTimeIso(text) => text.replacen('T', " ", 1),
        Data::Int(number) => number.to_string(),
        Data::Float(number) => decimal(*number),
        Data::Bool(true) => "TRUE".to_owned(),
        Data::Bool(false) => "FALSE".to_owned(),
        Data::Error(error) => error.to_string(),
        Data::DateTime(moment) => date_time(moment),
    }
}

/// Rounded to the 15 significant digits a spreadsheet shows.
fn decimal(number: f64) -> String {
    let shown = format!("{number:.14e}").parse().unwrap_or(number);
    if shown == 0.0 {
        "0".to_owned()
    } else {
        shown.to_string()
    }
}

fn date_time(moment: &ExcelDateTime) -> String {
    if moment.is_duration() {
        let seconds = (moment.as_f64() * 86_400.0).round() as i64;
        let sign = if seconds < 0 { "-" } else { "" };
        let seconds = seconds.unsigned_abs();
        let (hours, minutes) = (seconds / 3600, seconds / 60 % 60);
        return format!("{sign}{hours}:{minutes:02}:{:02}", seconds % 60);
    }
    let (year, month, day, hour, minute, second, _) = moment.to_ymd_hms_milli();
    let time = format!("{hour:02}:{minute:02}:{second:02}");
    if (0.0..1.0).contains(&moment.as_f64()) {
        time
    } else if (hour, minute, second) == (0, 0, 0) {
        format!("{year:04}-{month:02}-{day:02}")
    } else {
        format!("{year:04}-{month:02}-{day:02} {time}")
    }
}
