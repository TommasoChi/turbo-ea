/**
 * Fetching an uploaded file and handing it to the browser as a download.
 *
 * The download routes answer with `Content-Disposition: attachment`, so a file
 * is always fetched as a blob: the preview dialog renders that blob, and a
 * download saves it through a temporary link.
 */
import { api } from "@/api/client";

/** The bytes of a file, from its download route (`/file-attachments/{id}/download`, …). */
export async function fetchFileBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  // Recheck access even if the browser has a fresh copy from a previous opening.
  const res = await api.getRaw(path, { signal, cache: "no-store" });
  return res.blob();
}

/** Save a blob the page already holds under `name`. */
export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  try {
    a.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Fetch a file and save it. Rejects when the fetch fails. */
export async function downloadFile(path: string, name: string): Promise<void> {
  saveBlob(await fetchFileBlob(path), name);
}
