import { MAX_ATTACHMENT_BYTES } from "@/lib/attachmentFormats";
import { checkSheetArchive } from "./sheetArchive";
import { MAX_EXPANDED_BYTES } from "./sheetLimits";

async function inflateInto(
  source: Uint8Array,
  target: Uint8Array,
  expected: number,
): Promise<void> {
  let inputOffset = 0;
  const input = new ReadableStream<Uint8Array>({
    pull(controller) {
      if (inputOffset === source.length) {
        controller.close();
        return;
      }
      const end = Math.min(inputOffset + 16384, source.length);
      controller.enqueue(source.subarray(inputOffset, end));
      inputOffset = end;
    },
  });
  const reader = input.pipeThrough(new DecompressionStream("deflate-raw")).getReader();
  let written = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (written + value.byteLength > expected)
        throw new Error("Spreadsheet expansion limit exceeded");
      target.set(value, written);
      written += value.byteLength;
    }
    if (written !== expected) throw new Error("Inconsistent spreadsheet expansion");
  } catch (error) {
    await reader.cancel().catch(() => {});
    throw error;
  } finally {
    reader.releaseLock();
  }
}

/** Validate actual expansion once, then give SheetJS only stored ZIP entries. */
export async function prepareSheetArchive(buffer: ArrayBuffer): Promise<ArrayBuffer> {
  if (buffer.byteLength > MAX_ATTACHMENT_BYTES) throw new Error("Spreadsheet file too large");
  const entries = checkSheetArchive(buffer);
  if (!entries.length) return buffer;
  const total = entries.reduce(
    (sum, entry) => sum + entry.unpacked + 76 + 2 * entry.name.length,
    22,
  );
  if (total > MAX_EXPANDED_BYTES + MAX_ATTACHMENT_BYTES)
    throw new Error("Spreadsheet archive too large");
  const output = new ArrayBuffer(total);
  const bytes = new Uint8Array(output);
  const view = new DataView(output);
  let local = 0;
  const centralStart = entries.reduce(
    (sum, entry) => sum + 30 + entry.name.length + entry.unpacked,
    0,
  );
  let central = centralStart;
  for (const entry of entries) {
    const nameSize = entry.name.length;
    const dataStart = local + 30 + nameSize;
    const target = new Uint8Array(output, dataStart, entry.unpacked);
    const source = new Uint8Array(buffer, entry.dataStart, entry.packed);
    if (entry.method === 8) await inflateInto(source, target, entry.unpacked);
    else target.set(source);
    view.setUint32(local, 0x04034b50, true);
    view.setUint16(local + 4, 20, true);
    view.setUint16(local + 6, entry.flags & 0x800, true);
    view.setUint32(local + 14, entry.crc, true);
    view.setUint32(local + 18, entry.unpacked, true);
    view.setUint32(local + 22, entry.unpacked, true);
    view.setUint16(local + 26, nameSize, true);
    bytes.set(entry.name, local + 30);
    view.setUint32(central, 0x02014b50, true);
    view.setUint16(central + 4, 20, true);
    view.setUint16(central + 6, 20, true);
    view.setUint16(central + 8, entry.flags & 0x800, true);
    view.setUint32(central + 16, entry.crc, true);
    view.setUint32(central + 20, entry.unpacked, true);
    view.setUint32(central + 24, entry.unpacked, true);
    view.setUint16(central + 28, nameSize, true);
    view.setUint32(central + 42, local, true);
    bytes.set(entry.name, central + 46);
    local = dataStart + entry.unpacked;
    central += 46 + nameSize;
  }
  view.setUint32(central, 0x06054b50, true);
  view.setUint16(central + 8, entries.length, true);
  view.setUint16(central + 10, entries.length, true);
  view.setUint32(central + 12, central - centralStart, true);
  view.setUint32(central + 16, centralStart, true);
  return output;
}
