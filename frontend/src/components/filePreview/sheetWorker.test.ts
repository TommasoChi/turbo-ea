import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_ATTACHMENT_BYTES } from "@/lib/attachmentFormats";
import { SHEET_TIMEOUT_MS, type SheetPreviewResult } from "./sheetLimits";
import { loadSheetPreview } from "./sheetWorker";

interface WorkerStub {
  onmessage: ((event: MessageEvent<{ result?: SheetPreviewResult }>) => void) | null;
  onerror: (() => void) | null;
  onmessageerror: (() => void) | null;
  terminate: ReturnType<typeof vi.fn>;
  postMessage: ReturnType<typeof vi.fn>;
}
const state = vi.hoisted(() => ({ workers: [] as WorkerStub[] }));
vi.stubGlobal("Worker", class {
    onmessage = null;
    onerror = null;
    onmessageerror = null;
    terminate = vi.fn();
    postMessage = vi.fn();
    constructor() { state.workers.push(this); }
});
const result: SheetPreviewResult = {
  names: ["Data"],
  sheet: { name: "Data", rows: [["value"]], columnCount: 1, moreRows: false, moreColumns: false },
};
beforeEach(() => { state.workers.length = 0; });
afterEach(() => { vi.useRealTimers(); });

describe("spreadsheet worker lifecycle", () => {
  it("returns only the selected preview and releases its worker on completion", async () => {
    const blob = new Blob(["value"]);
    const pending = loadSheetPreview(blob, 0, new AbortController().signal);
    const worker = state.workers[0];
    expect(worker.postMessage).toHaveBeenCalledWith({ blob, index: 0 });
    worker.onmessage?.({ data: { result } } as MessageEvent<{ result: SheetPreviewResult }>);
    await expect(pending).resolves.toEqual(result);
    expect(worker.terminate).toHaveBeenCalledOnce();
  });
  it("terminates parsing when the preview is closed or superseded", async () => {
    const controller = new AbortController();
    const pending = loadSheetPreview(new Blob(["a"]), 0, controller.signal);
    const rejected = expect(pending).rejects.toThrow();
    controller.abort();
    await rejected;
    expect(state.workers[0].terminate).toHaveBeenCalledOnce();
    expect(state.workers[0].onmessage).toBeNull();
  });
  it("terminates synchronous parsing at the deadline", async () => {
    vi.useFakeTimers();
    const pending = loadSheetPreview(new Blob(["a"]), 0, new AbortController().signal);
    const rejected = expect(pending).rejects.toThrow();
    await vi.advanceTimersByTimeAsync(SHEET_TIMEOUT_MS);
    await rejected;
    expect(state.workers[0].terminate).toHaveBeenCalledOnce();
    expect(vi.getTimerCount()).toBe(0);
  });
  it.each(["onerror", "onmessageerror"] as const)("releases resources after %s", async (event) => {
    const pending = loadSheetPreview(new Blob(["a"]), 0, new AbortController().signal);
    const rejected = expect(pending).rejects.toThrow();
    state.workers[0][event]?.();
    await rejected;
    expect(state.workers[0].terminate).toHaveBeenCalledOnce();
  });
  it("refuses an oversized file before creating a worker", async () => {
    await expect(loadSheetPreview(new Blob([new Uint8Array(MAX_ATTACHMENT_BYTES + 1)]), 0,
      new AbortController().signal)).rejects.toThrow();
    expect(state.workers).toHaveLength(0);
  });
});
