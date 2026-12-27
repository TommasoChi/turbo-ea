/**
 * The "Update all" queue: one store update after another, unattended.
 *
 * No React in here, so every outcome is testable as plain async code. Each
 * extension takes exactly the routes a single update takes (download, verify
 * and dry-run preview, apply), so the signature check, the preview, the audit
 * rows and the "Extension Updated" notification are the same ones.
 *
 * What differs is who answers when something needs a person: nobody is asked
 * mid-run. An update that would stop on a question (a downgrade, a missing
 * license, a preview with problems) ends that extension with a reason, its
 * upload is discarded, and the queue moves on.
 *
 * The one thing that ends the run is an apply whose outcome is unknown. The
 * backend does not serialise applies, so starting the next extension while
 * that one may still be running would put two at once on the server.
 */
import { ApiError, api } from "@/api/client";
import type { ExtensionInstall } from "./types";

export type FailureReason =
  /** The server gave its own message (download, verification or apply). */
  | "error"
  /** The dry-run preview reported rows it could not write. */
  | "preview"
  /** The server stopped answering about this update. */
  | "noAnswer";

export type SkipReason =
  | "downgrade"
  | "license"
  /** Never started: Stop was pressed. */
  | "stopped"
  /** Never started: the apply before it may still be running. */
  | "unfinished";

export type UpdateState =
  | { phase: "queued" | "downloading" | "installing" | "updated" }
  | { phase: "failed"; reason: FailureReason; message?: string; pendingApplyId?: string }
  | { phase: "skipped"; reason: SkipReason };

export interface UpdateQueueOptions {
  onProgress: (key: string, state: UpdateState) => void;
  /** Read before each extension; true ends the run without starting it. */
  shouldStop: () => boolean;
  /** Pause before each status read. Tests pass 0. */
  pollMs: number;
  /** Persist before sending apply; clear only on a definite outcome. */
  onApplyPending?: (id: string | null) => void;
}

/** Failed status reads in a row that count as "no answer": a blip must not end an update. */
export const MAX_POLL_ERRORS = 5;
/** Status reads per step: ten minutes at the page's two seconds, so a dead job cannot hold the queue. */
export const MAX_POLLS = 300;

const PREVIEW_DONE = ["previewed", "failed"];
const APPLY_DONE = ["installed", "failed"];

const installPath = (id: string) => `/admin/extensions/install/${id}`;

function failed(message: string | null | undefined): UpdateState {
  return { phase: "failed", reason: "error", message: message ?? undefined };
}

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Poll until the upload reaches one of `done`; null when the server never says so. */
async function waitFor(
  id: string,
  done: readonly string[],
  pollMs: number,
): Promise<ExtensionInstall | null> {
  let errors = 0;
  for (let polls = 0; polls < MAX_POLLS && errors < MAX_POLL_ERRORS; polls += 1) {
    await new Promise((resolve) => setTimeout(resolve, pollMs));
    try {
      const row = await api.get<ExtensionInstall>(installPath(id));
      errors = 0;
      if (done.includes(row.status)) return row;
    } catch {
      errors += 1;
    }
  }
  return null;
}

/** Drop an upload that will not be applied. Best-effort, like the page's own Discard. */
async function discard(id: string): Promise<void> {
  try {
    await api.delete(installPath(id));
  } catch {
    /* a leftover upload changes nothing about the outcome */
  }
}

async function previewIssue(id: string, pollMs: number): Promise<UpdateState | null> {
  const preview = await waitFor(id, PREVIEW_DONE, pollMs);
  if (!preview) {
    await discard(id);
    return { phase: "failed", reason: "noAnswer" };
  }
  if (preview.status === "failed") return failed(preview.error_message);
  if (preview.diff?.downgrade) {
    await discard(id);
    return { phase: "skipped", reason: "downgrade" };
  }
  if (preview.diff?.totals?.failed) {
    await discard(id);
    return { phase: "failed", reason: "preview" };
  }
  return null;
}

function applyRefusal(err: ApiError): UpdateState {
  if (
    err.status === 403 &&
    typeof err.detail === "string" &&
    err.detail.startsWith("No usable license")
  ) {
    return { phase: "skipped", reason: "license" };
  }
  if (
    err.status === 409 &&
    (err.detail as { code?: string } | null)?.code === "version_downgrade"
  ) {
    return { phase: "skipped", reason: "downgrade" };
  }
  return failed(err.message);
}

/**
 * Take one extension through its update and report every step, the outcome
 * included. False when its apply may still be running on the server.
 */
async function updateOne(
  key: string,
  report: (state: UpdateState) => void,
  options: UpdateQueueOptions,
): Promise<boolean> {
  const { pollMs, onApplyPending } = options;
  const settled = (state: UpdateState) => {
    report(state);
    return true;
  };
  report({ phase: "downloading" });
  let id: string;
  try {
    id = (await api.post<ExtensionInstall>("/admin/extensions/store/install", { key })).id;
  } catch (err) {
    return settled(failed(errorText(err)));
  }

  const unsettled = (reason: FailureReason, message?: string) => {
    report({ phase: "failed", reason, message, pendingApplyId: id });
    return false;
  };
  const issue = await previewIssue(id, pollMs);
  if (issue) return settled(issue);

  try {
    onApplyPending?.(id);
  } catch (err) {
    await discard(id);
    return settled(failed(errorText(err)));
  }
  report({ phase: "installing" });
  try {
    await api.post<ExtensionInstall>(`${installPath(id)}/apply`);
  } catch (err) {
    // Only a refusal proves that nothing was started. A lost connection or a
    // server error may hide an apply that is running: leave its upload alone.
    if (!(err instanceof ApiError) || err.status >= 500) return unsettled("error", errorText(err));
    onApplyPending?.(null);
    await discard(id);
    return settled(applyRefusal(err));
  }

  const applied = await waitFor(id, APPLY_DONE, pollMs);
  if (!applied) return unsettled("noAnswer");
  onApplyPending?.(null);
  if (applied.status === "failed") return settled(failed(applied.error_message));
  return settled({ phase: "updated" });
}

/**
 * Update every item in order, never two at once. A failure does not end the
 * run. `shouldStop` does, once the extension in flight has finished, and so
 * does an apply that may still be running; the rest is reported as skipped.
 */
export async function runUpdateQueue(
  items: readonly { key: string }[],
  options: UpdateQueueOptions,
): Promise<void> {
  const { onProgress, shouldStop } = options;
  let unfinished = false;
  for (const { key } of items) {
    const report = (state: UpdateState) => onProgress(key, state);
    if (unfinished) report({ phase: "skipped", reason: "unfinished" });
    else if (shouldStop()) report({ phase: "skipped", reason: "stopped" });
    else unfinished = !(await updateOne(key, report, options));
  }
}
