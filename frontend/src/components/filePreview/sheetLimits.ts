export const MAX_SHEET_ROWS = 1000;
export const MAX_SHEET_COLUMNS = 100;
export const MAX_DELIMITED_BYTES = 8 * 1024 * 1024;
export const MAX_SHEET_TEXT_BYTES = 8 * 1024 * 1024;
export const MAX_WORKBOOK_SHEETS = 64;
export const MAX_ARCHIVE_ENTRIES = 4096;
export const MAX_EXPANDED_BYTES = 64 * 1024 * 1024;
export const SHEET_TIMEOUT_MS = 10_000;

export interface PreviewSheet {
  name: string;
  rows: string[][];
  columnCount: number;
  moreRows: boolean;
  moreColumns: boolean;
}

export interface SheetPreviewResult {
  names: string[];
  sheet: PreviewSheet;
}

/** Column letters without loading a workbook parser into the main bundle. */
export function columnLetter(index: number): string {
  let value = index + 1;
  let result = "";
  while (value > 0) {
    value--;
    result = String.fromCharCode(65 + value % 26) + result;
    value = Math.floor(value / 26);
  }
  return result;
}
