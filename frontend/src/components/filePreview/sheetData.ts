/**
 * Reads the start of a spreadsheet (CSV, XLSX, XLS, ODS) for the preview.
 *
 * Cells come back as the text the spreadsheet shows (a date as its formatted
 * date, not a serial number). Only the first rows and columns are kept: a
 * preview is for recognising a file. A CSV is read no further than the cap;
 * workbook parsing runs in a terminable worker after archive preflight.
 */
import * as XLSX from "xlsx";
import { prepareSheetArchive } from "./sheetArchivePrepare";

import { decodeText } from "@/lib/filePreview";

import { parseDelimited } from "./delimitedText";

import { checkSheetArchive } from "./sheetArchive";
import {
  MAX_SHEET_ROWS, MAX_SHEET_COLUMNS, MAX_DELIMITED_BYTES, MAX_SHEET_TEXT_BYTES,
  MAX_WORKBOOK_SHEETS, type PreviewSheet, type SheetPreviewResult,
} from "./sheetLimits";
export { MAX_SHEET_ROWS, MAX_SHEET_COLUMNS, MAX_DELIMITED_BYTES, columnLetter } from "./sheetLimits";

function checkTextBudget(rows: string[][]): void {
  let remaining = MAX_SHEET_TEXT_BYTES;
  const encoder = new TextEncoder();
  for (const row of rows) for (const cell of row) {
    if (cell.length > remaining) throw new Error("Spreadsheet text budget exceeded");
    remaining -= encoder.encode(cell).byteLength;
    if (remaining < 0) throw new Error("Spreadsheet text budget exceeded");
  }
}

/** Leading bytes of the two workbook containers: zip (XLSX, ODS) and OLE2 (XLS). */
const ZIP_SIGNATURE = [0x50, 0x4b, 0x03, 0x04];
const OLE2_SIGNATURE = [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1];

function startsWith(bytes: Uint8Array, signature: number[]): boolean {
  return bytes.length >= signature.length && signature.every((byte, i) => bytes[i] === byte);
}

/**
 * Whether the bytes are a workbook container rather than delimited text.
 *
 * Decided from the bytes, not the stored MIME type: a `.csv` uploaded before
 * MIME types were canonical can be stored as `application/vnd.ms-excel` (what
 * Windows calls it), and SheetJS reads CSV bytes as Latin-1.
 */
export function isWorkbookContainer(buffer: ArrayBuffer): boolean {
  const bytes = new Uint8Array(buffer, 0, Math.min(buffer.byteLength, OLE2_SIGNATURE.length));
  return startsWith(bytes, ZIP_SIGNATURE) || startsWith(bytes, OLE2_SIGNATURE);
}

function readDelimited(buffer: ArrayBuffer): PreviewSheet {
  const { text, truncated } = decodeText(buffer, MAX_DELIMITED_BYTES);
  // Keep one extra column to detect truncation without retaining a very wide row.
  const parsed = parseDelimited(text, MAX_SHEET_ROWS, MAX_SHEET_COLUMNS + 1);
  // Cut mid-file, the last row read may be half a row.
  const rows = truncated && !parsed.more ? parsed.rows.slice(0, -1) : parsed.rows;
  const widest = rows.reduce((max, row) => Math.max(max, row.length), 0);
  const columnCount = Math.min(widest, MAX_SHEET_COLUMNS);
  return {
    name: "",
    rows: rows.map((row) => Array.from({ length: columnCount }, (_, c) => row[c] ?? "")),
    columnCount,
    moreRows: parsed.more || truncated,
    moreColumns: widest > MAX_SHEET_COLUMNS,
  };
}

function readSheet(name: string, ws: XLSX.WorkSheet | undefined): PreviewSheet {
  const empty = { name, rows: [], columnCount: 0, moreRows: false, moreColumns: false };
  const ref = ws?.["!ref"];
  // With sheetRows, SheetJS shrinks !ref to the cells it actually read.
  // A sparse sheet may have its next cell well beyond the preview window.
  const fullRef = ws?.["!fullref"] ?? ref;
  if (!ws || !fullRef) return empty;
  const full = XLSX.utils.decode_range(fullRef);
  const limits = {
    moreRows: full.e.r >= MAX_SHEET_ROWS,
    moreColumns: full.e.c >= MAX_SHEET_COLUMNS,
  };
  if (!ref) return { ...empty, ...limits };
  const range = XLSX.utils.decode_range(ref);
  const rowCount = range.e.r + 1;
  const totalColumns = range.e.c + 1;
  const columnCount = Math.min(totalColumns, MAX_SHEET_COLUMNS);
  const rows = XLSX.utils.sheet_to_json<string[]>(ws, {
    header: 1,
    raw: false,
    defval: "",
    blankrows: true,
    // From A1, so the row numbers and column letters shown are the sheet's own.
    range: {
      s: { r: 0, c: 0 },
      e: { r: Math.min(rowCount, MAX_SHEET_ROWS) - 1, c: columnCount - 1 },
    },
  });
  return {
    name,
    rows: rows.map((row) => row.map((cell) => String(cell))),
    columnCount,
    ...limits,
  };
}

/** Metadata and only the selected sheet: never materialise every sheet's grid. */
export async function readSheetPreview(buffer: ArrayBuffer, index = 0): Promise<SheetPreviewResult> {
  return parseSheetPreview(await prepareSheetArchive(buffer), index);
}

function parseSheetPreview(buffer: ArrayBuffer, index: number): SheetPreviewResult {
  if (!Number.isInteger(index) || index < 0) throw new Error("Invalid sheet index");
  if (!isWorkbookContainer(buffer)) {
    if (index !== 0) throw new Error("Invalid sheet index");
    const sheet = readDelimited(buffer);
    checkTextBudget(sheet.rows);
    return { names: [sheet.name], sheet };
  }
  checkSheetArchive(buffer);
  const metadata = XLSX.read(buffer, { type: "array", bookSheets: true, sheetRows: 1 });
  const names = metadata.SheetNames;
  if (names.some((name) => name.length > 1024)) throw new Error("Spreadsheet sheet name too long");
  if (!names.length || names.length > MAX_WORKBOOK_SHEETS || index >= names.length)
    throw new Error("Spreadsheet sheet budget exceeded");
  const wb = XLSX.read(buffer, { type: "array", sheets: index, sheetRows: MAX_SHEET_ROWS + 1 });
  const sheet = readSheet(names[index], wb.Sheets[names[index]]);
  checkTextBudget(sheet.rows);
  return { names, sheet };
}
