import { TransformStream } from "node:stream/web";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/attachmentFormats", async (original) => ({
  ...(await original<typeof import("@/lib/attachmentFormats")>()),
  MAX_ATTACHMENT_BYTES: 256,
}));
vi.mock("./sheetLimits", async (original) => ({
  ...(await original<typeof import("./sheetLimits")>()),
  MAX_EXPANDED_BYTES: 4,
}));

import { prepareSheetArchive } from "./sheetArchivePrepare";

// Only tiny metadata and mocked decoder output: no hostile compressed inputs.
function archive(name = "é.xml", declared = 2): ArrayBuffer {
  const filename = new TextEncoder().encode(name);
  const localSize = 30 + filename.length + 2;
  const centralSize = 46 + filename.length;
  const end = localSize + centralSize;
  const buffer = new ArrayBuffer(end + 22);
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  view.setUint32(0, 0x04034b50, true);
  view.setUint16(6, 0x800, true);
  view.setUint16(8, 8, true);
  view.setUint32(18, 2, true);
  view.setUint32(22, declared, true);
  view.setUint16(26, filename.length, true);
  bytes.set(filename, 30);
  bytes.set([3, 0], 30 + filename.length);
  view.setUint32(localSize, 0x02014b50, true);
  view.setUint16(localSize + 8, 0x800, true);
  view.setUint16(localSize + 10, 8, true);
  view.setUint32(localSize + 20, 2, true);
  view.setUint32(localSize + 24, declared, true);
  view.setUint16(localSize + 28, filename.length, true);
  bytes.set(filename, localSize + 46);
  view.setUint32(end, 0x06054b50, true);
  view.setUint16(end + 8, 1, true);
  view.setUint16(end + 10, 1, true);
  view.setUint32(end + 12, centralSize, true);
  view.setUint32(end + 16, localSize, true);
  return buffer;
}
function decoder(chunks: number[][]) {
  const created = vi.fn();
  vi.stubGlobal(
    "DecompressionStream",
    class extends TransformStream<Uint8Array, Uint8Array> {
      constructor(format: string) {
        created(format);
        super({
          transform(_input, controller) {
            for (const chunk of chunks) controller.enqueue(new Uint8Array(chunk));
          },
        });
      }
    },
  );
  return created;
}
afterEach(() => vi.unstubAllGlobals());
describe("bounded spreadsheet archive preparation", () => {
  it("normalizes valid bounded output to stored entries and preserves Unicode names", async () => {
    const created = decoder([[65], [66]]);
    const source = archive();
    const normalized = await prepareSheetArchive(source);
    const view = new DataView(normalized);
    expect(created).toHaveBeenCalledWith("deflate-raw");
    expect(view.getUint16(8, true)).toBe(0);
    expect(view.getUint32(18, true)).toBe(2);
    expect(view.getUint32(22, true)).toBe(2);
    const nameSize = view.getUint16(26, true);
    expect(new TextDecoder().decode(new Uint8Array(normalized, 30, nameSize))).toBe("é.xml");
    expect([...new Uint8Array(normalized, 30 + nameSize, 2)]).toEqual([65, 66]);
    expect(new DataView(source).getUint16(8, true)).toBe(8);
  });
  it.each([[[65, 66, 67]], [[65]]])(
    "rejects output inconsistent with declared size: %j",
    async (...chunks) => {
      decoder(chunks);
      await expect(prepareSheetArchive(archive())).rejects.toThrow();
    },
  );
  it("fails closed when the native decoder is unavailable", async () => {
    vi.stubGlobal("DecompressionStream", undefined);
    await expect(prepareSheetArchive(archive())).rejects.toThrow();
  });
  it("passes XLS and CSV bytes through without decoding", async () => {
    const created = decoder([]);
    for (const source of [
      new Uint8Array([0xd0, 0xcf, 0x11, 0xe0]).buffer,
      new TextEncoder().encode("a,b").buffer,
    ]) {
      expect(await prepareSheetArchive(source)).toBe(source);
    }
    expect(created).not.toHaveBeenCalled();
  });
});

it("rejects declared expansion beyond the cumulative budget before decoding", async () => {
  const created = decoder([[65]]);
  await expect(prepareSheetArchive(archive("é.xml", 5))).rejects.toThrow();
  expect(created).not.toHaveBeenCalled();
});
it("keeps the original attachment limit before preparing internal bytes", async () => {
  await expect(prepareSheetArchive(new ArrayBuffer(257))).rejects.toThrow();
});
