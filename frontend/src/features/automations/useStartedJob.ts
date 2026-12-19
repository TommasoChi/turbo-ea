import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/api/client";
import type { AutomationJobStarted, AutomationProblem } from "@/types";
import { problemsOf } from "./api";

export type StartState =
  | { phase: "idle" }
  | { phase: "starting" }
  /** `kind` is the job's own (`simulate` is a test run); `followed`: it was already going, this dialog did not start it. */
  | { phase: "started"; jobId: string; kind: string; followed: boolean }
  /** The rule already has a job: `kind` is its code (`simulate` is a test run); `jobId` is null when it is not the caller's, so there is nothing to follow. */
  | { phase: "busy"; jobId: string | null; kind: string }
  | { phase: "refused"; problems: AutomationProblem[] }
  | { phase: "paused" }
  | { phase: "forbidden" }
  | { phase: "failed" };

/** What a refused start means: the answers the Automations API gives to a test run or a Run now. */
function stateOf(e: unknown): StartState {
  if (!(e instanceof ApiError)) return { phase: "failed" };
  const detail = e.detail as { error?: string; job_id?: string | null; job_kind?: string } | null;
  if (e.status === 409 && detail?.error === "job_busy") {
    return { phase: "busy", jobId: detail.job_id ?? null, kind: detail.job_kind ?? "" };
  }
  if (e.status === 409 && detail?.error === "rule_paused") return { phase: "paused" };
  const problems = problemsOf(e);
  if (e.status === 422 && problems.length) return { phase: "refused", problems };
  return e.status === 403 ? { phase: "forbidden" } : { phase: "failed" };
}

/**
 * Starts a job when `begin` is called and keeps the answer: the job to poll, or why none was started. A
 * start is a mutation, so it is never aborted, and an answer that lands after the dialog went is dropped.
 */
export function useStartedJob(request: () => Promise<AutomationJobStarted>) {
  const [state, setState] = useState<StartState>({ phase: "idle" });
  const latest = useRef(0);
  const mounted = useRef(true);
  const requestRef = useRef(request);
  requestRef.current = request;
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const begin = useCallback(async () => {
    const mine = ++latest.current;
    setState({ phase: "starting" });
    let next: StartState;
    try {
      const job = await requestRef.current();
      next = { phase: "started", jobId: job.job_id, kind: job.kind, followed: false };
    } catch (e) {
      next = stateOf(e);
    }
    if (mounted.current && mine === latest.current) setState(next);
  }, []);

  const follow = useCallback((jobId: string, kind: string) => setState({ phase: "started", jobId, kind, followed: true }), []);
  return { state, begin, follow };
}
