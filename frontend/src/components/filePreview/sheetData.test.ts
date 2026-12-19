import { describe, expect, it, vi } from "vitest";
import * as XLSX from "xlsx";

vi.mock("xlsx", async (original) => {
  const actual = await original<typeof import("xlsx")>();
  return { ...actual, read: vi.fn(actual.read) };
});

import { checkSheetArchive } from "./sheetArchive";

import {
  MAX_DELIMITED_BYTES,
  MAX_SHEET_COLUMNS,
  MAX_SHEET_ROWS,
  columnLetter,
  isWorkbookContainer,
  readSheetPreview,
} from "./sheetData";

const utf8 = (text: string) => new TextEncoder().encode(text).buffer as ArrayBuffer;

function workbook(sheets: Record<string, unknown[][]>, bookType: XLSX.BookType = "xlsx") {
  const wb = XLSX.utils.book_new();
  for (const [name, rows] of Object.entries(sheets)) {
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(rows), name);
  }
  return XLSX.write(wb, { type: "array", bookType }) as ArrayBuffer;
}

async function readSheets(buffer: ArrayBuffer) {
  const first = (await readSheetPreview(buffer));
  return Promise.all(first.names.map(async (_, index) => index === 0 ? first.sheet : (await readSheetPreview(buffer, index)).sheet));
}

describe("readSheets — CSV", () => {
  it("reads the rows as text, in order", async () => {
    const [sheet, ...rest] = (await readSheets(utf8('id,name\n1,"Müller, A"\n2,Zoë\n')));
    expect(rest).toEqual([]);
    expect(sheet.rows).toEqual([
      ["id", "name"],
      ["1", "Müller, A"],
      ["2", "Zoë"],
    ]);
    expect(sheet.columnCount).toBe(2);
    expect(sheet.moreRows).toBe(false);
    expect(sheet.moreColumns).toBe(false);
  });

  it("keeps a field as typed: no number, date or leading-zero conversion", async () => {
    const [sheet] = (await readSheets(utf8("007,2026-01-02,1e5,TRUE\n")));
    expect(sheet.rows).toEqual([["007", "2026-01-02", "1e5", "TRUE"]]);
  });

  it("decodes a UTF-16 file by its byte order mark", async () => {
    const text = "a,b\né,ü\n";
    const buf = new Uint8Array(2 + text.length * 2);
    buf.set([0xff, 0xfe]);
    for (let i = 0; i < text.length; i++) buf[2 + i * 2] = text.charCodeAt(i);
    expect((await readSheets(buf.buffer))[0].rows).toEqual([
      ["a", "b"],
      ["é", "ü"],
    ]);
  });

  it("reads the whole file, not just the first megabyte of text", async () => {
    // 200 rows of ~6 KB each: past the text preview's cut, still under the row cap.
    const line = `${"x".repeat(6000)},end\n`;
    const [sheet] = (await readSheets(utf8(line.repeat(200))));
    expect(sheet.rows).toHaveLength(200);
    expect(sheet.rows[199][1]).toBe("end");
  });

  it("pads a short row to the sheet's width", async () => {
    const [sheet] = (await readSheets(utf8("a,b,c\n1\n")));
    expect(sheet.rows).toEqual([
      ["a", "b", "c"],
      ["1", "", ""],
    ]);
    expect(sheet.columnCount).toBe(3);
  });

  it("takes the widest row as the sheet's width, wherever it is", async () => {
    const [sheet] = (await readSheets(utf8("a\n1,2,3\nx,y\n")));
    expect(sheet.columnCount).toBe(3);
    expect(sheet.rows).toEqual([
      ["a", "", ""],
      ["1", "2", "3"],
      ["x", "y", ""],
    ]);
  });

  // SheetJS guesses a format from the opening characters of text it is given:
  // "TABL" is a DIF file (read as empty), "<" is HTML. A CSV is never handed to it.
  it.each([
    ["TABLE_NAME,COLUMN_NAME\norders,id\n", [["TABLE_NAME", "COLUMN_NAME"], ["orders", "id"]]],
    ["<tag>,b\n1,2\n", [["<tag>", "b"], ["1", "2"]]],
    ["ID,name\n1,x\n", [["ID", "name"], ["1", "x"]]],
  ])("reads a CSV whose first cell looks like another format: %j", async (text, rows) => {
    expect((await readSheets(utf8(text)))[0].rows).toEqual(rows);
  });

  it("is one unnamed sheet", async () => {
    const sheets = (await readSheets(utf8("a\n")));
    expect(sheets).toHaveLength(1);
    expect(sheets[0].name).toBe("");
  });

  it("reads an empty file as no rows", async () => {
    expect((await readSheets(new ArrayBuffer(0)))).toEqual([
      { name: "", rows: [], columnCount: 0, moreRows: false, moreColumns: false },
    ]);
  });

  it("cuts a CSV wider than the column cap and says so", async () => {
    const wide = (n: number) => Array.from({ length: n }, (_, i) => `c${i + 1}`).join(",");
    const [atCap] = (await readSheets(utf8(wide(MAX_SHEET_COLUMNS))));
    expect(atCap.columnCount).toBe(MAX_SHEET_COLUMNS);
    expect(atCap.moreColumns).toBe(false);

    const [past] = (await readSheets(utf8(wide(MAX_SHEET_COLUMNS + 1))));
    expect(past.columnCount).toBe(MAX_SHEET_COLUMNS);
    expect(past.rows[0]).toHaveLength(MAX_SHEET_COLUMNS);
    expect(past.rows[0][MAX_SHEET_COLUMNS - 1]).toBe(`c${MAX_SHEET_COLUMNS}`);
    expect(past.moreColumns).toBe(true);
  });

  it("stops decoding at the byte cap, drops the half row there and says there is more", async () => {
    expect(MAX_DELIMITED_BYTES).toBe(8 * 1024 * 1024);
    // Three rows of 3 MB each: the cap falls inside the third.
    const line = `${"x".repeat(3 * 1024 * 1024 - 5)},end\n`;
    const [sheet] = (await readSheets(utf8(line.repeat(3))));
    expect(sheet.rows).toHaveLength(2);
    expect(sheet.rows[1][1]).toBe("end");
    expect(sheet.moreRows).toBe(true);
  });

  it("keeps the last row of a file exactly at the byte cap", async () => {
    const line = `${"x".repeat(4 * 1024 * 1024 - 5)},end\n`;
    const [sheet] = (await readSheets(utf8(line.repeat(2))));
    expect(sheet.rows).toHaveLength(2);
    expect(sheet.moreRows).toBe(false);
  });
});

describe("readSheets — a CSV stored under a workbook type", () => {
  // A .csv uploaded before MIME types were canonical can be stored as
  // application/vnd.ms-excel. The bytes decide, so its accents survive.
  it("reads text as delimited text whatever the file was called", async () => {
    const [sheet] = (await readSheets(utf8("Größe;Ort\n12;München\n")));
    expect(sheet.rows).toEqual([
      ["Größe", "Ort"],
      ["12", "München"],
    ]);
  });
});

describe("isWorkbookContainer", () => {
  const bytes = (...values: number[]) => new Uint8Array(values).buffer as ArrayBuffer;

  it("recognises a zip (XLSX, ODS) and an OLE2 file (XLS) by their leading bytes", () => {
    expect(isWorkbookContainer(bytes(0x50, 0x4b, 0x03, 0x04, 0x14))).toBe(true);
    expect(isWorkbookContainer(bytes(0x50, 0x4b, 0x03, 0x04))).toBe(true);
    expect(isWorkbookContainer(bytes(0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1, 0x00))).toBe(
      true,
    );
    expect(isWorkbookContainer(workbook({ A: [["a"]] }))).toBe(true);
    expect(isWorkbookContainer(workbook({ A: [["a"]] }, "xls"))).toBe(true);
    expect(isWorkbookContainer(workbook({ A: [["a"]] }, "ods"))).toBe(true);
  });

  it("takes anything else for text", () => {
    expect(isWorkbookContainer(new ArrayBuffer(0))).toBe(false);
    expect(isWorkbookContainer(utf8("PK,price\n"))).toBe(false);
    // Every byte of the signature counts, and a cut-off one is not a match.
    expect(isWorkbookContainer(bytes(0x50, 0x4b, 0x03))).toBe(false);
    expect(isWorkbookContainer(bytes(0x50, 0x4b, 0x03, 0x05))).toBe(false);
    expect(isWorkbookContainer(bytes(0x51, 0x4b, 0x03, 0x04))).toBe(false);
    expect(isWorkbookContainer(bytes(0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a))).toBe(false);
    expect(isWorkbookContainer(bytes(0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe2))).toBe(false);
  });
});

describe("readSheets — row and column caps", () => {
  const csvRows = (n: number) => Array.from({ length: n }, (_, i) => `r${i + 1}`).join("\n");

  it("keeps a sheet exactly at the row cap whole", async () => {
    const [sheet] = (await readSheets(utf8(csvRows(MAX_SHEET_ROWS))));
    expect(sheet.rows).toHaveLength(MAX_SHEET_ROWS);
    expect(sheet.rows[MAX_SHEET_ROWS - 1]).toEqual([`r${MAX_SHEET_ROWS}`]);
    expect(sheet.moreRows).toBe(false);
  });

  it("cuts a sheet one row past the cap and says so", async () => {
    const [sheet] = (await readSheets(utf8(csvRows(MAX_SHEET_ROWS + 1))));
    expect(sheet.rows).toHaveLength(MAX_SHEET_ROWS);
    expect(sheet.rows[MAX_SHEET_ROWS - 1]).toEqual([`r${MAX_SHEET_ROWS}`]);
    expect(sheet.moreRows).toBe(true);
  });

  it("cuts a long workbook sheet too", async () => {
    const rows = Array.from({ length: MAX_SHEET_ROWS + 500 }, (_, i) => [i + 1]);
    const [sheet] = (await readSheets(workbook({ Long: rows })));
    expect(sheet.rows).toHaveLength(MAX_SHEET_ROWS);
    expect(sheet.rows[0]).toEqual(["1"]);
    expect(sheet.moreRows).toBe(true);
  });

  it.each([true, false])("flags skipped sparse cells even with a visible first cell: %s", async (visible) => {
    const wb = XLSX.utils.book_new();
    const ws = XLSX.utils.aoa_to_sheet(visible ? [["kept"]] : []);
    XLSX.utils.sheet_add_aoa(ws, [["outside"]], { origin: "CW2000" });
    XLSX.utils.book_append_sheet(wb, ws, "Sparse");
    const buf = XLSX.write(wb, { type: "array", bookType: "xlsx" }) as ArrayBuffer;
    const [sheet] = (await readSheets(buf));
    expect(sheet.moreRows).toBe(true);
    expect(sheet.moreColumns).toBe(true);
    expect(sheet.rows.length).toBeLessThanOrEqual(MAX_SHEET_ROWS);
    expect(sheet.columnCount).toBeLessThanOrEqual(MAX_SHEET_COLUMNS);
    expect(sheet.rows.flat()).not.toContain("outside");
    if (visible) expect(sheet.rows[0][0]).toBe("kept");
  });

  it("keeps a sheet exactly at the column cap whole", async () => {
    const header = Array.from({ length: MAX_SHEET_COLUMNS }, (_, i) => `c${i + 1}`);
    const [sheet] = (await readSheets(workbook({ Wide: [header] })));
    expect(sheet.columnCount).toBe(MAX_SHEET_COLUMNS);
    expect(sheet.rows[0]).toHaveLength(MAX_SHEET_COLUMNS);
    expect(sheet.rows[0][MAX_SHEET_COLUMNS - 1]).toBe(`c${MAX_SHEET_COLUMNS}`);
    expect(sheet.moreColumns).toBe(false);
  });

  it("cuts a sheet one column past the cap and says so", async () => {
    const header = Array.from({ length: MAX_SHEET_COLUMNS + 1 }, (_, i) => `c${i + 1}`);
    const [sheet] = (await readSheets(workbook({ Wide: [header] })));
    expect(sheet.columnCount).toBe(MAX_SHEET_COLUMNS);
    expect(sheet.rows[0]).toHaveLength(MAX_SHEET_COLUMNS);
    expect(sheet.rows[0][MAX_SHEET_COLUMNS - 1]).toBe(`c${MAX_SHEET_COLUMNS}`);
    expect(sheet.moreColumns).toBe(true);
  });

  it("caps at 1,000 rows and 100 columns", () => {
    expect(MAX_SHEET_ROWS).toBe(1000);
    expect(MAX_SHEET_COLUMNS).toBe(100);
  });
});

describe("readSheets — workbooks", () => {
  it("returns every sheet in workbook order, cells as the text shown", async () => {
    const sheets = (await readSheets(
      workbook({
        People: [
          ["Name", "Age", "Active"],
          ["Ann", 31, true],
        ],
        Second: [["only"]],
      }),
    ));
    expect(sheets.map((s) => s.name)).toEqual(["People", "Second"]);
    expect(sheets[0].rows).toEqual([
      ["Name", "Age", "Active"],
      ["Ann", "31", "TRUE"],
    ]);
    expect(sheets[0].columnCount).toBe(3);
    expect(sheets[1].rows).toEqual([["only"]]);
  });

  it("shows a date cell as its formatted date, not a serial number", async () => {
    const wb = XLSX.utils.book_new();
    const ws = XLSX.utils.aoa_to_sheet([[new Date(Date.UTC(2026, 2, 5))]], { dateNF: "yyyy-mm-dd" });
    XLSX.utils.book_append_sheet(wb, ws, "Dates");
    const buf = XLSX.write(wb, { type: "array", bookType: "xlsx" }) as ArrayBuffer;
    expect((await readSheets(buf))[0].rows).toEqual([["2026-03-05"]]);
  });

  it("starts at the sheet's first row and column even when the data does not", async () => {
    const wb = XLSX.utils.book_new();
    const ws = XLSX.utils.aoa_to_sheet([["x"]], { origin: "B3" });
    XLSX.utils.book_append_sheet(wb, ws, "Offset");
    const buf = XLSX.write(wb, { type: "array", bookType: "xlsx" }) as ArrayBuffer;
    const [sheet] = (await readSheets(buf));
    // Row 3, column B: the grid's own numbering stays the spreadsheet's.
    expect(sheet.rows).toEqual([
      ["", ""],
      ["", ""],
      ["", "x"],
    ]);
    expect(sheet.columnCount).toBe(2);
  });

  it("reads an empty sheet as no rows", async () => {
    const [sheet] = (await readSheets(workbook({ Empty: [] })));
    expect(sheet).toEqual({
      name: "Empty",
      rows: [],
      columnCount: 0,
      moreRows: false,
      moreColumns: false,
    });
  });

  it.each(["xls", "ods"] as const)("reads a .%s workbook", async (bookType) => {
    const sheets = (await readSheets(workbook({ Old: [["a", 1]], Two: [["b"]] }, bookType)));
    expect(sheets.map((s) => s.name)).toEqual(["Old", "Two"]);
    expect(sheets[0].rows).toEqual([["a", "1"]]);
  });
});

describe("columnLetter", () => {
  it("names columns the way a spreadsheet does", () => {
    expect(columnLetter(0)).toBe("A");
    expect(columnLetter(25)).toBe("Z");
    expect(columnLetter(26)).toBe("AA");
    expect(columnLetter(99)).toBe("CV");
  });
});


describe("spreadsheet preview work budget", () => {
  it.each(["xlsx", "xls", "ods"] as const)("refuses more than 64 sheets in a valid %s workbook", async (format) => {
    const sheets = Object.fromEntries(Array.from({ length: 65 }, (_, i) => [`Sheet${i}`, [[i]]]));
    await expect(readSheets(workbook(sheets, format))).rejects.toThrow();
  });

  it("refuses cumulative declared expanded contents beyond the preview budget", async () => {
    const buffer = declaredArchive([32 * 1024 * 1024, 32 * 1024 * 1024 + 1]);
    vi.mocked(XLSX.read).mockClear();
    await expect(readSheetPreview(buffer)).rejects.toThrow("Unsupported or oversized spreadsheet archive");
    expect(XLSX.read).not.toHaveBeenCalled();
  });

  it("rejects output exceeding the shared text budget rather than cloning huge cells", async () => {
    const text = "x".repeat(5000);
    await expect(readSheets(workbook({ Data: Array.from({ length: 500 }, () => [text, text, text, text]) }))).rejects.toThrow();
  });
});


describe("selected spreadsheet preview", () => {
  it.each(["xlsx", "xls", "ods"] as const)("reads the requested %s sheet without converting other grids", async (format) => {
    const buffer = workbook({ First: [["first"]], Second: [["second"]] }, format);
    const convert = vi.spyOn(XLSX.utils, "sheet_to_json");
    try {
      const preview = (await readSheetPreview(buffer, 1));
      expect(preview.names).toEqual(["First", "Second"]);
      expect(preview.sheet.name).toBe("Second");
      expect(preview.sheet.rows).toEqual([["second"]]);
      expect(convert).toHaveBeenCalledOnce();
    } finally { convert.mockRestore(); }
  });
  it("accepts cumulative metadata exactly at the expanded budget without inflating it", () => {
    const buffer = declaredArchive([32 * 1024 * 1024, 32 * 1024 * 1024]);
    vi.mocked(XLSX.read).mockClear();
    expect(() => checkSheetArchive(buffer)).not.toThrow();
    expect(XLSX.read).not.toHaveBeenCalled();
  });
});


describe("bounded workbook metadata", () => {
  it.each(["xlsx", "xls", "ods"] as const)("caps metadata rows before discovering %s sheet names", async (format) => {
    const buffer = workbook({ First: [["first"], ["later"]], Second: [["second"], ["retained"]] }, format);
    const result = (await readSheetPreview(buffer, 1));
    expect(XLSX.read).toHaveBeenNthCalledWith(1, expect.any(ArrayBuffer),
      expect.objectContaining({ bookSheets: true, sheetRows: 1 }));
    expect(result.names).toEqual(["First", "Second"]);
    expect(result.sheet.rows).toEqual([["second"], ["retained"]]);
  });
});


function declaredArchive(expandedSizes: number[]): ArrayBuffer {
  const sample = archive({ descriptor: true });
  const localSize = sample.central;
  const centralSize = 47;
  const central = localSize * expandedSizes.length;
  const end = central + centralSize * expandedSizes.length;
  const buffer = new ArrayBuffer(end + 22);
  const bytes = new Uint8Array(buffer);
  const view = new DataView(buffer);
  for (const [index, expanded] of expandedSizes.entries()) {
    const local = localSize * index;
    const entry = central + centralSize * index;
    bytes.set(new Uint8Array(sample.buffer, 0, localSize), local);
    bytes.set(new Uint8Array(sample.buffer, sample.central, centralSize), entry);
    bytes[local + 30] = 97 + index;
    bytes[entry + 46] = 97 + index;
    view.setUint32(local + 18, 2, true);
    view.setUint32(local + 22, expanded, true);
    view.setUint32(local + sample.descriptorStart + 12, expanded, true);
    view.setUint32(entry + 24, expanded, true);
    view.setUint32(entry + 42, local, true);
  }
  view.setUint32(end, 0x06054b50, true);
  view.setUint16(end + 8, expandedSizes.length, true);
  view.setUint16(end + 10, expandedSizes.length, true);
  view.setUint32(end + 12, centralSize * expandedSizes.length, true);
  view.setUint32(end + 16, central, true);
  return buffer;
}

function archive({ descriptor = false, signed = true, extra = [] as number[] } = {}) {
  const packed = descriptor ? 2 : 0;
  const flags = descriptor ? 8 : 0;
  const prefix = signed ? 4 : 0;
  const dataStart = 31 + extra.length;
  const descriptorStart = dataStart + packed;
  const central = descriptorStart + (descriptor ? prefix + 12 : 0);
  const end = central + 47;
  const buffer = new ArrayBuffer(end + 22);
  const bytes = new Uint8Array(buffer);
  const view = new DataView(buffer);
  view.setUint32(0, 0x04034b50, true);
  view.setUint16(6, flags, true);
  view.setUint16(8, flags, true);
  view.setUint16(26, 1, true);
  view.setUint16(28, extra.length, true);
  bytes[30] = 97;
  bytes.set(extra, 31);
  if (descriptor) {
    bytes.set([3, 0], dataStart);
    if (signed) view.setUint32(descriptorStart, 0x08074b50, true);
    view.setUint32(descriptorStart + prefix + 4, packed, true);
  }
  view.setUint32(central, 0x02014b50, true);
  view.setUint16(central + 8, flags, true);
  view.setUint16(central + 10, flags, true);
  view.setUint32(central + 20, packed, true);
  view.setUint16(central + 28, 1, true);
  bytes[central + 46] = 97;
  view.setUint32(end, 0x06054b50, true);
  view.setUint16(end + 8, 1, true);
  view.setUint16(end + 10, 1, true);
  view.setUint32(end + 12, 47, true);
  view.setUint32(end + 16, central, true);
  return { buffer, view, central, descriptorStart };
}
describe("spreadsheet archive header consistency", () => {
  async function rejectsBeforeParsing(buffer: ArrayBuffer) {
    vi.mocked(XLSX.read).mockClear();
    await expect(readSheetPreview(buffer)).rejects.toThrow("Unsupported or oversized spreadsheet archive");
    expect(XLSX.read).not.toHaveBeenCalled();
  }
  it.each([18, 22])(
    "rejects local size %s inconsistent with the central directory before parsing",
    async (offset) => {
      const { buffer, view } = archive();
      view.setUint32(offset, 1, true);
      (await rejectsBeforeParsing(buffer));
    },
  );
  it("rejects inconsistent CRC metadata before parsing", async () => {
    const { buffer, view } = archive();
    view.setUint32(14, 1, true);
    (await rejectsBeforeParsing(buffer));
  });
  it("rejects unequal packed and expanded sizes for a stored entry", async () => {
    const { buffer, view, central } = archive();
    view.setUint32(22, 1, true);
    view.setUint32(central + 24, 1, true);
    (await rejectsBeforeParsing(buffer));
  });
  it("rejects an inconsistent local filename before parsing", async () => {
    const { buffer, view } = archive();
    view.setUint8(30, 98);
    (await rejectsBeforeParsing(buffer));
  });
  it.each([[1, 0, 0, 0], [2, 0, 1, 0], [2]])(
    "rejects unsupported or incomplete local extra metadata %j",
    async (...extra) => {
      (await rejectsBeforeParsing(archive({ extra }).buffer));
    },
  );
  it.each([true, false])("accepts a bounded deflate descriptor (signature: %s)", (signed) => {
    expect(() => checkSheetArchive(archive({ descriptor: true, signed }).buffer)).not.toThrow();
  });
  it.each([true, false])(
    "rejects an inconsistent deflate descriptor before parsing (signature: %s)",
    async (signed) => {
      const { buffer, view, descriptorStart } = archive({ descriptor: true, signed });
      view.setUint32(descriptorStart + (signed ? 12 : 8), 1, true);
      (await rejectsBeforeParsing(buffer));
    },
  );
  it("rejects local nonzero sizes inconsistent with a deflate descriptor", async () => {
    const { buffer, view } = archive({ descriptor: true });
    view.setUint32(18, 1, true);
    (await rejectsBeforeParsing(buffer));
  });
  it("accepts bounded local extra metadata and an empty stored entry", () => {
    expect(() => checkSheetArchive(archive({ extra: [2, 0, 1, 0, 0] }).buffer)).not.toThrow();
  });
});

it.each(["xlsx", "ods"] as const)("reads real compressed %s bytes through bounded preparation", async (bookType) => {
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["Müller", "東京"], ["ok", 7]]), "Données");
  const source = XLSX.write(wb, { type: "array", bookType, compression: true }) as ArrayBuffer;
  const original = new Uint8Array(source).slice();
  expect(checkSheetArchive(source).some((entry) => entry.method === 8)).toBe(true);
  vi.mocked(XLSX.read).mockClear();
  const preview = await readSheetPreview(source);
  expect(preview.names).toEqual(["Données"]);
  expect(preview.sheet.rows).toEqual([["Müller", "東京"], ["ok", "7"]]);
  const parserBytes = vi.mocked(XLSX.read).mock.calls[0][0] as ArrayBuffer;
  expect(checkSheetArchive(parserBytes).every((entry) => entry.method === 0)).toBe(true);
  expect(new Uint8Array(source)).toEqual(original);
});
