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
  /** Times the person asked to try again after a poll could not be answered. */
  attempt: number;
  job: AutomationJob | null;
  lost: boolean;
  failed: boolean;
}

const EMPTY: State = { id: null, round: 0, attempt: 0, job: null, lost: false, failed: false };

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
async function poll(jobId: string, round: number, attempt: number, { isCurrent, signal }: RequestCtx): Promise<State | null> {
  if (round > 0) await pause(POLL_MS, signal);
  if (!isCurrent()) return null;
  try {
    const job = await getJob(jobId, signal);
    return isCurrent()
      ? { id: jobId, round: job.state === "running" ? round + 1 : round, attempt, job, lost: false, failed: false }
      : null;
  } catch (e) {
    const lost = e instanceof ApiError && e.status === 404;
    return isCurrent() ? { id: jobId, round, attempt, job: null, lost, failed: !lost } : null;
  }
}

/**
 * A job polled every 1.5 s until it is done or failed. `lost`: the server no longer has it (a restart, or it
 * was started by somebody else); `failed`: the poll itself could not be answered.
 */
export function useJob(jobId: string | null) {
  const [state, setState] = useState<State>(EMPTY);
  const mine = state.id === jobId;
  const round = mine ? state.round : 0;
  const attempt = mine ? state.attempt : 0;

  useAbortableEffect(
    async (ctx) => {
      const next = jobId ? await poll(jobId, round, attempt, ctx) : null;
      if (next && ctx.isCurrent()) setState(next);
    },
    [jobId, round, attempt],
  );

  const own = mine && jobId !== null ? state : EMPTY;
  /** Asks the same job again, once, after a poll failed; never starts anything. */
  const retry = () => setState({ ...own, id: jobId, attempt: attempt + 1, failed: false });
  return { job: own.job, lost: own.lost, failed: own.failed, retry };
}
