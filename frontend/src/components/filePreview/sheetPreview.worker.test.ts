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

async function loadWorker() {
  const worker = {
    location: self.location,
    onmessage: null as null | ((event: MessageEvent) => Promise<void>),
    postMessage: vi.fn(),
  };
  vi.stubGlobal("self", worker);
  await import("./sheetPreview.worker");
  return worker;
}

function request(origin: string) {
  return new MessageEvent("message", { origin, data: { blob: new Blob(["tiny"]), index: 0 } });
}

it("does not install the worker handler on a page", async () => {
  const page = { document, onmessage: null };
  vi.stubGlobal("self", page);
  await import("./sheetPreview.worker");
  expect(page.onmessage).toBeNull();
});

it("ignores foreign origins before reading the file", async () => {
  const worker = await loadWorker();
  await worker.onmessage?.(request("https://other.example"));
  expect(state.prepare).not.toHaveBeenCalled();
  expect(worker.postMessage).not.toHaveBeenCalled();
});

it.each(["", window.location.origin])(
  "waits for archive preparation and parses only normalized bytes with origin '%s'",
  async (origin) => {
    let finish!: (buffer: ArrayBuffer) => void;
    state.prepare.mockReturnValue(
      new Promise<ArrayBuffer>((resolve) => {
        finish = resolve;
      }),
    );
    const worker = await loadWorker();
    const pending = worker.onmessage?.(request(origin));
    await vi.waitFor(() => expect(state.prepare).toHaveBeenCalledOnce());
    expect(state.read).not.toHaveBeenCalled();
    const normalized = new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]).buffer;
    finish(normalized);
    await pending;
    expect(state.read).toHaveBeenCalledWith(
      normalized,
      expect.objectContaining({ bookSheets: true }),
    );
  },
);
