import { MAX_ARCHIVE_ENTRIES, MAX_EXPANDED_BYTES } from "./sheetLimits";

/** Inspect ZIP metadata without inflating entries. Unsupported ZIP variants fail closed. */
export function checkSheetArchive(buffer: ArrayBuffer): void {
  const view = new DataView(buffer);
  if (buffer.byteLength < 4 || view.getUint32(0, true) !== 0x04034b50) return;
  const fail = () => { throw new Error("Unsupported or oversized spreadsheet archive"); };
  let end = buffer.byteLength - 22;
  const floor = Math.max(0, end - 65535);
  for (; end >= floor; end--) {
    if (view.getUint32(end, true) === 0x06054b50 &&
        end + 22 + view.getUint16(end + 20, true) === buffer.byteLength) break;
  }
  if (end < floor) return fail();
  const count = view.getUint16(end + 10, true);
  const size = view.getUint32(end + 12, true);
  const start = view.getUint32(end + 16, true);
  if (view.getUint16(end + 4, true) || view.getUint16(end + 6, true) ||
      view.getUint16(end + 8, true) !== count || !count ||
      count > MAX_ARCHIVE_ENTRIES || start + size !== end) return fail();
  let cursor = start;
  let expanded = 0;
  for (let i = 0; i < count; i++) {
    if (cursor + 46 > end || view.getUint32(cursor, true) !== 0x02014b50) return fail();
    const flags = view.getUint16(cursor + 8, true);
    const method = view.getUint16(cursor + 10, true);
    const packed = view.getUint32(cursor + 20, true);
    const unpacked = view.getUint32(cursor + 24, true);
    const local = view.getUint32(cursor + 42, true);
    const nameLength = view.getUint16(cursor + 28, true);
    const extraLength = view.getUint16(cursor + 30, true);
    const commentLength = view.getUint16(cursor + 32, true);
    if (flags & 1 || (method !== 0 && method !== 8) ||
        view.getUint16(cursor + 34, true) ||
        packed === 0xffffffff || unpacked === 0xffffffff || local === 0xffffffff ||
        local + 30 > start || view.getUint32(local, true) !== 0x04034b50) return fail();
    const dataStart = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
    if (dataStart + packed > start || view.getUint16(local + 6, true) !== flags ||
        view.getUint16(local + 8, true) !== method) return fail();
    // Reject ZIP64 extra fields even when their 32-bit sizes look ordinary.
    let extra = cursor + 46 + nameLength;
    const extraEnd = extra + extraLength;
    if (extraEnd + commentLength > end) return fail();
    while (extra < extraEnd) {
      if (extra + 4 > extraEnd || view.getUint16(extra, true) === 1) return fail();
      extra += 4 + view.getUint16(extra + 2, true);
      if (extra > extraEnd) return fail();
    }
    expanded += unpacked;
    if (expanded > MAX_EXPANDED_BYTES) return fail();
    cursor = extraEnd + commentLength;
  }
  if (cursor !== end) fail();
}
