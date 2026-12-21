import { afterEach, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  prepare: vi.fn(),
  read: vi.fn(() => ({
    SheetNames: ["Data"],
    Sheets: { Data: { A1: { t: "s", v: "ok" }, "!ref": "A1" } },
  })),
}));
vi.mock("./sheetArchivePrepare", () => ({ prepareSheetArchive: state.prepare }));
vi.mock("xlsx", async (original) => ({
  ...(await original<typeof import("xlsx")>()),
  read: state.read,
}));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
  vi.clearAllMocks();
});
it("waits for bounded archive preparation and gives the parser only normalized bytes", async () => {
  let finish!: (buffer: ArrayBuffer) => void;
  state.prepare.mockReturnValue(
    new Promise<ArrayBuffer>((resolve) => {
      finish = resolve;
    }),
  );
  const worker = {
    onmessage: null as null | ((event: { data: { blob: Blob; index: number } }) => Promise<void>),
    postMessage: vi.fn(),
  };
  vi.stubGlobal("self", worker);
  await import("./sheetPreview.worker");
  const pending = worker.onmessage?.({ data: { blob: new Blob(["tiny"]), index: 0 } });
  await vi.waitFor(() => expect(state.prepare).toHaveBeenCalledOnce());
  expect(state.read).not.toHaveBeenCalled();
  const normalized = new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]).buffer;
  finish(normalized);
  await pending;
  expect(state.read).toHaveBeenCalledWith(
    normalized,
    expect.objectContaining({ bookSheets: true }),
  );
});
