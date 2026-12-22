import { isWorkbookContainer, readSheetPreview } from "./sheetData";
import { MAX_DELIMITED_BYTES } from "./sheetLimits";
import { MAX_ATTACHMENT_BYTES } from "@/lib/attachmentFormats";

async function previewSheet(event: MessageEvent<{ blob: Blob; index: number }>) {
  // The dedicated worker channel can deliver messages with an empty origin.
  if (event.origin !== "" && event.origin !== self.location.origin) return;
  try {
    const { blob, index } = event.data;
    if (blob.size > MAX_ATTACHMENT_BYTES) throw new Error("Spreadsheet file too large");
    const signature = await blob.slice(0, 8).arrayBuffer();
    // One sentinel byte preserves the existing truncated-CSV indication.
    const source = isWorkbookContainer(signature) ? blob : blob.slice(0, MAX_DELIMITED_BYTES + 1);
    const result = await readSheetPreview(await source.arrayBuffer(), index);
    self.postMessage({ result });
  } catch {
    self.postMessage({ failed: true });
  }
}

if (typeof self.document === "undefined") self.onmessage = previewSheet;
