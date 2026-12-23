/**
 * The grid of a spreadsheet, as `SheetView` expects it from the engine's `sheet` command (plan §6,
 * calamine; the command and its route are not built yet).
 *
 * - `sheets`: in workbook order.
 * - `rows`: row by row, each cell as the text to show (formatted by the engine); rows may be of
 *   different lengths, and an empty cell is `""`.
 * - `total_rows`, `total_columns`: the size of the sheet in the file. The engine sends at most
 *   `MAX_ROWS` rows of `MAX_COLUMNS` cells; a larger total says that the rest was left out.
 */
export interface SheetGrid {
  sheets: Sheet[];
}

export interface Sheet {
  name: string;
  rows: string[][];
  total_rows: number;
  total_columns: number;
}

export const MAX_ROWS = 10_000;
export const MAX_COLUMNS = 200;
/** Rows drawn at first, and with each "Show more rows". */
export const ROW_STEP = 500;

export interface BoundedSheet {
  rows: string[][];
  columns: number;
  /** Part of the file's sheet is not here. */
  cut: boolean;
}

/** The sheet within the bounds, whatever the answer holds. */
export function boundSheet(sheet: Sheet): BoundedSheet {
  const rows = sheet.rows.slice(0, MAX_ROWS).map((row) => row.slice(0, MAX_COLUMNS));
  const columns = rows.reduce((widest, row) => Math.max(widest, row.length), 0);
  const cut =
    Math.max(sheet.total_rows, sheet.rows.length) > rows.length ||
    sheet.total_columns > MAX_COLUMNS ||
    sheet.rows.some((row) => row.length > MAX_COLUMNS);
  return { rows, columns, cut };
}

/** `A`, `B`, … `Z`, `AA`: the name of the column at `index`, from 0. */
export function columnName(index: number): string {
  const letter = String.fromCharCode(65 + (index % 26));
  return index < 26 ? letter : columnName(Math.floor(index / 26) - 1) + letter;
}
