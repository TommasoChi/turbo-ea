import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/api/client";
import { applyArchimateSync, getNativeDiagram, previewArchimateSync } from "@/api/diagrams";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import { randomUuid } from "@/lib/randomUuid";
import type {
  ArchimateSyncApplyRequest,
  ArchimateSyncApplyResponse,
  ArchimateSyncChoice,
  ArchimateSyncPreviewRequest,
  ArchimateSyncPreviewResponse,
  NativeDiagramDetail,
  NativeFullDiagram,
} from "@/types";
import { selectedOperations } from "./review";

import { archimateSubmissionKey, clearArchimateSubmissions } from "./submissionStorage";
export { archimateSubmissionKey } from "./submissionStorage";
function removeStored(key: string) {
  try { sessionStorage.removeItem(key); } catch { return; }
}
async function applyWithTimeout(pending: Submission) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      applyArchimateSync(pending.diagramId, pending.body),
      new Promise<never>((_resolve, reject) => { timer = setTimeout(() => reject(new Error("Sync result unknown")), 30_000); }),
    ]);
  } finally { clearTimeout(timer); }
}
type Submission = { identity: string; diagramId: string; principalId?: string; effectiveUserId?: string; effectiveRole?: string; body: ArchimateSyncApplyRequest };
type State = {
  phase: "closed" | "opening" | "review" | "previewing" | "submitting" | "uncertain";
  review: ArchimateSyncPreviewResponse | null;
  choices: ArchimateSyncChoice[];
  error: unknown;
};
const isDefinitive = (error: unknown) =>
  error instanceof ApiError && error.status >= 400 && error.status < 500;
const needsAccessRead = (error: unknown) =>
  error instanceof ApiError && [403, 404, 409].includes(error.status);
function fullDocument(document: NativeDiagramDetail): NativeFullDiagram {
  if (document.native_access !== "full" || !document.native_can_write)
    throw new ApiError("native_access_denied", 404, null);
  return document;
}
function assertResult(
  response: ArchimateSyncApplyResponse,
  document: NativeFullDiagram,
  pending: Submission,
) {
  if (
    response.diagram_id !== pending.diagramId ||
    response.submission_uuid !== pending.body.submission_uuid
  )
    throw new Error("Unmatched sync receipt");
  if (document.content_digest !== response.content_digest)
    throw new ApiError("sync_result_stale", 409, null);
}
function confirmable(state: State) {
  if (state.phase !== "review" || !state.review) return false;
  return (
    state.review.summary.blocked === 0 &&
    state.review.issues.length === 0 &&
    selectedOperations(state.review.operations).length > 0 &&
    state.choices.length > 0
  );
}
const closed: State = { phase: "closed", review: null, choices: [], error: null };

export function useArchimateSync(options: {
  diagramId: string;
  identity: string;
  authorized: boolean;
  actor?: { principalId: string; effectiveUserId: string; effectiveRole: string };
  flush: () => Promise<void>;
  snapshot: () => ArchimateSyncPreviewRequest;
  applied: (response: ArchimateSyncApplyResponse, document: NativeFullDiagram) => void;
  revalidate: () => Promise<void>;
}) {
  const latest = useRef(options);
  latest.current = options;
  const [state, setState] = useState<State>(closed);
  const stateRef = useRef(state);
  const update = useCallback((next: State) => {
    stateRef.current = next;
    setState(next);
  }, []);
  const submission = useRef<Submission | null>(null);
  const snapshot = useRef<ArchimateSyncPreviewRequest | null>(null);
  const { run, cancel: cancelRequest } = useLatestRequest();
  const context = `${options.identity}:${options.diagramId}`;
  const contextRef = useRef(context);
  contextRef.current = context;
  const previous = useRef({ context, identity: options.identity, diagramId: options.diagramId });
  const mounted = useRef(true);
  const generation = useRef(0);
  const retrying = useRef<number | null>(null);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; generation.current += 1; };
  }, []);
  const removeSubmission = useCallback(() => {
    const pending = submission.current;
    if (pending) removeStored(archimateSubmissionKey(pending.identity, pending.diagramId));
    else removeStored(archimateSubmissionKey(latest.current.identity, latest.current.diagramId));
    submission.current = null;
  }, []);
  useEffect(() => {
    const old = previous.current;
    if (old.context === context) return;
    previous.current = { context, identity: options.identity, diagramId: options.diagramId };
    if (old.identity !== options.identity) clearArchimateSubmissions();
    generation.current += 1;
    cancelRequest();
    submission.current = null;
    snapshot.current = null;
    update(closed);
  }, [context, options.identity, options.diagramId, cancelRequest, update]);
  const stillCurrent = (owner: string) => mounted.current && owner === contextRef.current && latest.current.authorized;
  const operationCurrent = (owner: string, version: number) => version === generation.current && stillCurrent(owner);
  const previewFailure = async (error: unknown, current: () => boolean) => {
    if (!current()) return;
    update({ ...stateRef.current, phase: "review", review: null, error });
    if (needsAccessRead(error)) await latest.current.revalidate();
  };
  const refresh = (choices: ArchimateSyncChoice[]) =>
    run(async ({ signal, isCurrent }) => {
      const owner = contextRef.current;
      const current = () => isCurrent() && stillCurrent(owner);
      update({ ...stateRef.current, phase: "previewing", choices, error: null });
      try {
        const response = await previewArchimateSync(
          options.diagramId,
          { ...snapshot.current!, choices },
          signal,
        );
        if (current()) update({ phase: "review", review: response, choices, error: null });
      } catch (error) {
        await previewFailure(error, current);
      }
    });
  const open = async () => {
    if (stateRef.current.phase !== "closed" || !latest.current.authorized) return;
    const owner = contextRef.current;
    const opening = ++generation.current;
    update({ ...closed, phase: "opening" });
    try {
      await latest.current.flush();
      if (!operationCurrent(owner, opening)) return;
      snapshot.current = latest.current.snapshot();
      await refresh([]);
    } catch (error) {
      if (operationCurrent(owner, opening)) update({ ...closed, error });
    }
  };
  const definitiveFailure = async (error: unknown) => {
    removeSubmission();
    update({ ...closed, phase: "opening", error });
    const owner = contextRef.current;
    await latest.current.revalidate();
    if (stillCurrent(owner)) update({ ...closed, error });
  };
  const submitFailure = async (error: unknown, current: () => boolean) => {
    if (!current()) return;
    if (isDefinitive(error)) await definitiveFailure(error);
    else update({ ...stateRef.current, phase: "uncertain", error });
  };
  const send = async (pending: Submission) => {
    const owner = contextRef.current;
    const version = generation.current;
    const current = () => operationCurrent(owner, version);
    update({ ...stateRef.current, phase: "submitting", error: null });
    try {
      const response = await applyWithTimeout(pending);
      if (!current()) return;
      const document = await getNativeDiagram(pending.diagramId);
      if (!current()) return;
      const full = fullDocument(document);
      assertResult(response, full, pending);
      latest.current.applied(response, full);
      removeSubmission();
      update(closed);
    } catch (error) {
      await submitFailure(error, current);
    }
  };
  const confirm = async () => {
    const current = stateRef.current;
    if (!confirmable(current) || !latest.current.authorized) return;
    const selected = selectedOperations(current.review!.operations);
    const pending: Submission = {
      identity: options.identity,
      ...options.actor,
      diagramId: options.diagramId,
      body: {
        ...snapshot.current!,
        choices: current.choices,
        review_fingerprint: current.review!.review_fingerprint,
        selected_operation_ids: selected.map((operation) => operation.operation_id),
        submission_uuid: randomUuid(),
      },
    };
    try {
      sessionStorage.setItem(archimateSubmissionKey(options.identity, options.diagramId), JSON.stringify(pending));
    } catch (error) {
      update({ ...current, error });
      return;
    }
    submission.current = pending;
    await send(pending);
  };
  const loadSubmission = () => {
    const pending: Submission | null =
      submission.current ?? JSON.parse(sessionStorage.getItem(archimateSubmissionKey(options.identity, options.diagramId)) ?? "null");
    if (!pending) return null;
    if (`${pending.identity}:${pending.diagramId}` !== contextRef.current) {
      removeSubmission();
      update(closed);
      return null;
    }
    submission.current = pending;
    return pending;
  };
  const finishRetry = (version: number) => { if (retrying.current === version) retrying.current = null; };
  const retry = async () => {
    if (retrying.current === generation.current || stateRef.current.phase === "submitting" || !latest.current.authorized) return;
    const owner = contextRef.current;
    const version = generation.current;
    retrying.current = version;
    try {
      const pending = loadSubmission();
      if (!pending) return;
      update({ ...closed, phase: "opening" });
      fullDocument(await getNativeDiagram(options.diagramId));
      if (operationCurrent(owner, version)) await send(pending);
    } catch (error) {
      await submitFailure(error, () => operationCurrent(owner, version));
    } finally { finishRetry(version); }
  };
  const clear = useCallback(() => {
    cancelRequest();
    removeSubmission();
    snapshot.current = null;
    update(closed);
  }, [cancelRequest, removeSubmission, update]);
  const pause = useCallback(() => {
    generation.current += 1;
    cancelRequest();
    update(submission.current ? { ...closed, phase: "uncertain" } : { ...closed, error: stateRef.current.error });
  }, [cancelRequest, update]);
  const cancel = () => {
    if (
      submission.current ||
      stateRef.current.phase === "submitting" ||
      stateRef.current.phase === "uncertain"
    )
      return;
    generation.current += 1;
    cancelRequest();
    snapshot.current = null;
    update(closed);
  };
  return {
    ...state,
    locked: state.phase !== "closed",
    open,
    choose: (choices: ArchimateSyncChoice[]) => ["review", "previewing"].includes(stateRef.current.phase) ? refresh(choices) : Promise.resolve(),
    confirm,
    cancel,
    retry,
    clear,
    pause,
    canConfirm: confirmable(state),
  };
}
