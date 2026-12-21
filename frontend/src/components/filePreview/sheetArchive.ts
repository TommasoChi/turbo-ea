import { MAX_ARCHIVE_ENTRIES, MAX_EXPANDED_BYTES } from "./sheetLimits";

function requireArchive(condition: boolean): asserts condition {
  if (!condition) throw new Error("Unsupported or oversized spreadsheet archive");
}

function checkExtra(view: DataView, offset: number, length: number, limit: number): void {
  const end = offset + length;
  requireArchive(end <= limit);
  while (offset < end) {
    requireArchive(offset + 4 <= end && view.getUint16(offset, true) !== 1);
    offset += 4 + view.getUint16(offset + 2, true);
  }
  requireArchive(offset === end);
}

function directoryEnd(view: DataView): number {
  const floor = Math.max(0, view.byteLength - 22 - 65535);
  for (let end = view.byteLength - 22; end >= floor; end--) {
    if (
      view.getUint32(end, true) === 0x06054b50 &&
      end + 22 + view.getUint16(end + 20, true) === view.byteLength
    )
      return end;
  }
  requireArchive(false);
}

interface EntrySizes {
  crc: number;
  packed: number;
  unpacked: number;
}

function checkLocalSizes(
  view: DataView,
  local: number,
  dataEnd: number,
  limit: number,
  method: number,
  flags: number,
  sizes: EntrySizes,
): void {
  const localCrc = view.getUint32(local + 14, true);
  const localPacked = view.getUint32(local + 18, true);
  const localUnpacked = view.getUint32(local + 22, true);
  if (!(flags & 8)) {
    requireArchive(
      localCrc === sizes.crc && localPacked === sizes.packed && localUnpacked === sizes.unpacked,
    );
    return;
  }
  // Stored entries do not give the parser a deflate stream boundary.
  requireArchive(method === 8);
  requireArchive(localCrc === 0 || localCrc === sizes.crc);
  requireArchive(localPacked === 0 || localPacked === sizes.packed);
  requireArchive(localUnpacked === 0 || localUnpacked === sizes.unpacked);
  let descriptor = dataEnd;
  requireArchive(descriptor + 12 <= limit);
  if (view.getUint32(descriptor, true) === 0x08074b50) descriptor += 4;
  requireArchive(descriptor + 12 <= limit);
  requireArchive(
    view.getUint32(descriptor, true) === sizes.crc &&
      view.getUint32(descriptor + 4, true) === sizes.packed &&
      view.getUint32(descriptor + 8, true) === sizes.unpacked,
  );
}

function checkEntry(view: DataView, cursor: number, start: number, end: number) {
  requireArchive(cursor + 46 <= end && view.getUint32(cursor, true) === 0x02014b50);
  const flags = view.getUint16(cursor + 8, true);
  const method = view.getUint16(cursor + 10, true);
  const sizes = {
    crc: view.getUint32(cursor + 16, true),
    packed: view.getUint32(cursor + 20, true),
    unpacked: view.getUint32(cursor + 24, true),
  };
  const local = view.getUint32(cursor + 42, true);
  const nameLength = view.getUint16(cursor + 28, true);
  const extraLength = view.getUint16(cursor + 30, true);
  const commentLength = view.getUint16(cursor + 32, true);
  requireArchive(!(flags & 1) && (method === 0 || method === 8));
  requireArchive(view.getUint16(cursor + 34, true) === 0);
  requireArchive(
    sizes.packed !== 0xffffffff && sizes.unpacked !== 0xffffffff && local !== 0xffffffff,
  );
  requireArchive(local + 30 <= start && view.getUint32(local, true) === 0x04034b50);
  const localNameLength = view.getUint16(local + 26, true);
  const localExtraLength = view.getUint16(local + 28, true);
  const localExtra = local + 30 + localNameLength;
  const dataStart = localExtra + localExtraLength;
  requireArchive(
    dataStart + sizes.packed <= start &&
      view.getUint16(local + 6, true) === flags &&
      view.getUint16(local + 8, true) === method,
  );
  const extra = cursor + 46 + nameLength;
  const next = extra + extraLength + commentLength;
  requireArchive(next <= end && localNameLength === nameLength);
  for (let n = 0; n < nameLength; n++) {
    requireArchive(view.getUint8(local + 30 + n) === view.getUint8(cursor + 46 + n));
  }
  // Both headers must describe the same ordinary ZIP entry.
  checkExtra(view, extra, extraLength, end);
  checkExtra(view, localExtra, localExtraLength, start);
  checkLocalSizes(view, local, dataStart + sizes.packed, start, method, flags, sizes);
  requireArchive(method !== 0 || sizes.packed === sizes.unpacked);
  return { next, ...sizes, method, flags, dataStart, name: new Uint8Array(view.buffer, cursor + 46, nameLength) };
}

/** Inspect ZIP metadata without inflating entries. Unsupported ZIP variants fail closed. */
export function checkSheetArchive(buffer: ArrayBuffer) {
  const view = new DataView(buffer);
  if (buffer.byteLength < 4 || view.getUint32(0, true) !== 0x04034b50) return [];
  const end = directoryEnd(view);
  const count = view.getUint16(end + 10, true);
  const size = view.getUint32(end + 12, true);
  const start = view.getUint32(end + 16, true);
  requireArchive(
    view.getUint16(end + 4, true) === 0 &&
      view.getUint16(end + 6, true) === 0 &&
      view.getUint16(end + 8, true) === count,
  );
  requireArchive(count > 0 && count <= MAX_ARCHIVE_ENTRIES && start + size === end);
  let cursor = start;
  let expanded = 0;
  const entries = [];
  for (let i = 0; i < count; i++) {
    const entry = checkEntry(view, cursor, start, end);
    entries.push(entry);
    expanded += entry.unpacked;
    requireArchive(expanded <= MAX_EXPANDED_BYTES);
    cursor = entry.next;
  }
  requireArchive(cursor === end);
  return entries;
}
