import { useState } from "react";
import { ApiError } from "@/api/client";
import { useAbortableEffect, type RequestCtx } from "@/hooks/useLatestRequest";
import type { AutomationJob } from "@/types";
import { getJob } from "./api";

const POLL_MS = 1500;

interface State {
  /** The job this state belongs to: a state of another job is never shown. */
  id: string | null;
  /** Polls made so far while the job runs; a new value is what asks for the next poll. */
  round: number;
  job: AutomationJob | null;
  lost: boolean;
  failed: boolean;
}

const EMPTY: State = { id: null, round: 0, job: null, lost: false, failed: false };

/** Resolves after `ms`, or at once when the request is aborted (a newer poll, or the component leaving). */
const pause = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });

/** One poll, after the pause that follows the first: the state it leads to, or nothing when a newer poll took over. */
async function poll(jobId: string, round: number, { isCurrent, signal }: RequestCtx): Promise<State | null> {
  if (round > 0) await pause(POLL_MS, signal);
  if (!isCurrent()) return null;
  try {
    const job = await getJob(jobId, signal);
    return isCurrent() ? { id: jobId, round: job.state === "running" ? round + 1 : round, job, lost: false, failed: false } : null;
  } catch (e) {
    const lost = e instanceof ApiError && e.status === 404;
    return isCurrent() ? { id: jobId, round, job: null, lost, failed: !lost } : null;
  }
}

/**
 * A job polled every 1.5 s until it is done or failed. `lost`: the server no longer has it (a restart, or it
 * was started by somebody else); `failed`: the poll itself could not be answered.
 */
export function useJob(jobId: string | null) {
  const [state, setState] = useState<State>(EMPTY);
  const round = state.id === jobId ? state.round : 0;

  useAbortableEffect(
    async (ctx) => {
      const next = jobId ? await poll(jobId, round, ctx) : null;
      if (next) setState(next);
    },
    [jobId, round],
  );

  const own = state.id === jobId && jobId !== null ? state : EMPTY;
  return { job: own.job, lost: own.lost, failed: own.failed };
}
