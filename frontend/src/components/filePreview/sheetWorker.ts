import { MAX_ATTACHMENT_BYTES } from "@/lib/attachmentFormats";
import { SHEET_TIMEOUT_MS, type SheetPreviewResult } from "./sheetLimits";

/** Each operation owns a worker; abort and timeout stop synchronous parsing too. */
export function loadSheetPreview(blob: Blob, index: number, signal: AbortSignal): Promise<SheetPreviewResult> {
  return new Promise((resolve, reject) => {
    if (signal.aborted || blob.size > MAX_ATTACHMENT_BYTES) {
      reject(new Error("Spreadsheet preview unavailable"));
      return;
    }
    const worker = new Worker(new URL("./sheetPreview.worker.ts", import.meta.url), { type: "module" });
    let settled = false;
    const finish = (result?: SheetPreviewResult) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      worker.onmessage = null;
      worker.onerror = null;
      worker.onmessageerror = null;
      worker.terminate();
      if (result) resolve(result);
      else reject(new Error("Spreadsheet preview unavailable"));
    };
    const cancel = () => finish();
    const timer = setTimeout(cancel, SHEET_TIMEOUT_MS);
    signal.addEventListener("abort", cancel, { once: true });
    worker.onmessage = (event: MessageEvent<{ result?: SheetPreviewResult }>) => finish(event.data.result);
    worker.onerror = cancel;
    worker.onmessageerror = cancel;
    try { worker.postMessage({ blob, index }); } catch { cancel(); }
  });
}
