/**
 * React state around the "Update all" queue (`updateAllRunner.ts`).
 *
 * Leaving lets the current item finish and stops the queue. A submitted apply
 * remains tracked across remounts; detached pages never write React state.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type { ExtensionInstall, StoreItem } from "./types";
import { runUpdateQueue, type UpdateState } from "./updateAllRunner";

export const UPDATE_POLL_MS = 2000;

export interface UpdateAllRun {
  status: "idle" | "running" | "done";
  /**
   * The items as they were at the start. The catalogue is re-read when the run
   * ends, and an updated extension is then no longer a pending update.
   */
  items: StoreItem[];
  states: Record<string, UpdateState>;
  /** Stop was pressed; the extension in flight is still finishing. */
  stopping: boolean;
  /** The queue has stopped, but this apply may still be running. */
  pendingApply?: { key: string; id: string };
}

export interface UpdateAll extends UpdateAllRun {
  start: (items: readonly StoreItem[]) => void;
  stop: () => void;
  /** Forget a finished run, so the dialog opens on its review again. */
  reset: () => void;
}

const IDLE: UpdateAllRun = { status: "idle", items: [], states: {}, stopping: false };
const PENDING_APPLY_KEY = "extensions.pendingBatchApply";
let activeQueue: Promise<void> | null = null;

function clearPendingApply(id: string | null): void {
  try {
    if (sessionStorage.getItem(PENDING_APPLY_KEY) === id)
      sessionStorage.removeItem(PENDING_APPLY_KEY);
  } catch {
    // A terminal outcome releases the in-memory lock even if storage is denied.
  }
}

function restoreRun(): UpdateAllRun {
  try {
    const id = sessionStorage.getItem(PENDING_APPLY_KEY);
    if (!id) return IDLE;
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) {
      clearPendingApply(id);
      return IDLE;
    }
    return { ...IDLE, status: "done", pendingApply: { id, key: id } };
  } catch {
    // Storage may be disabled; submitting an apply still requires a successful write.
    return IDLE;
  }
}

// A lost POST response can race a GET that still says "previewed".
// Only a terminal read releases the lock. Never repeat the apply.
async function waitForOutcome(
  id: string,
  pollMs: number,
  signal: AbortSignal,
): Promise<UpdateState | null> {
  while (!signal.aborted) {
    await new Promise((resolve) => setTimeout(resolve, pollMs));
    if (signal.aborted) return null;
    const row = await api
      .get<ExtensionInstall>(`/admin/extensions/install/${id}`, { signal })
      .catch((err: unknown) => {
        // A discarded or expired upload cannot still be applied.
        if (err instanceof ApiError && (err.status === 404 || err.status === 410)) {
          return { id, status: "failed" } as ExtensionInstall;
        }
        return null;
      });
    if (row?.id !== id) continue;
    if (row.status === "installed") return { phase: "updated" };
    if (row.status === "failed") {
      return { phase: "failed", reason: "error", message: row.error_message ?? undefined };
    }
  }
  return null;
}

export function useUpdateAll(onFinished: () => void, pollMs = UPDATE_POLL_MS): UpdateAll {
  const initialQueue = useRef(activeQueue);
  const [run, setRun] = useState<UpdateAllRun>(() =>
    initialQueue.current ? { ...IDLE, status: "running", stopping: true } : restoreRun(),
  );
  const runningRef = useRef(run.status === "running" || Boolean(run.pendingApply));
  const stopRef = useRef(false);
  const aliveRef = useRef(true);
  const onFinishedRef = useRef(onFinished);
  onFinishedRef.current = onFinished;

  useEffect(() => {
    aliveRef.current = true;
    let observing = true;
    const previousQueue = initialQueue.current;
    if (previousQueue) {
      void previousQueue.then(() => {
        if (!observing) return;
        const restored = restoreRun();
        runningRef.current = Boolean(restored.pendingApply);
        setRun(restored);
        onFinishedRef.current();
      });
    }
    return () => {
      observing = false;
      aliveRef.current = false;
      stopRef.current = true;
    };
  }, []);

  const { pendingApply } = run;
  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (!pendingApply) return;
      const { id, key } = pendingApply;
      const outcome = await waitForOutcome(id, pollMs, signal);
      if (!isCurrent() || !outcome) return;
      clearPendingApply(id);
      runningRef.current = false;
      setRun((prev) => ({
        ...prev,
        pendingApply: undefined,
        states: { ...prev.states, [key]: outcome },
      }));
      onFinishedRef.current();
    },
    [pendingApply, pollMs],
  );

  const start = useCallback(
    (items: readonly StoreItem[]) => {
      if (runningRef.current || activeQueue || items.length === 0) return;
      runningRef.current = true;
      stopRef.current = false;
      setRun({
        status: "running",
        items: [...items],
        states: Object.fromEntries(items.map((item) => [item.key, { phase: "queued" as const }])),
        stopping: false,
      });
      let uncertain: UpdateAllRun["pendingApply"];
      let submittedId: string | null = null;
      const promise = runUpdateQueue(items, {
        pollMs,
        shouldStop: () => stopRef.current,
        onApplyPending: (id) => {
          if (id) sessionStorage.setItem(PENDING_APPLY_KEY, id);
          else clearPendingApply(submittedId);
          submittedId = id;
        },
        onProgress: (key, state) => {
          if (state.phase === "failed" && state.pendingApplyId) {
            uncertain = { key, id: state.pendingApplyId };
          }
          if (!aliveRef.current) return;
          setRun((prev) => ({ ...prev, states: { ...prev.states, [key]: state } }));
        },
      }).then(() => {
        if (activeQueue === promise) activeQueue = null;
        runningRef.current = Boolean(uncertain);
        if (!aliveRef.current) return;
        setRun((prev) => ({ ...prev, status: "done", stopping: false, pendingApply: uncertain }));
        onFinishedRef.current();
      });
      activeQueue = promise;
    },
    [pollMs],
  );

  const stop = useCallback(() => {
    if (!runningRef.current) return;
    stopRef.current = true;
    setRun((prev) => ({ ...prev, stopping: true }));
  }, []);

  const reset = useCallback(() => {
    if (!runningRef.current) setRun(IDLE);
  }, []);

  return { ...run, start, stop, reset };
}
