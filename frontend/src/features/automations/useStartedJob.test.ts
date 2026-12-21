import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { ApiError } from "@/api/client";
import type { AutomationJobStarted } from "@/types";
import { startedFixture } from "./jobFixtures";
import { useStartedJob } from "./useStartedJob";

const refuse = (status: number, detail: unknown) => () => Promise.reject(new ApiError("x", status, detail));

describe("useStartedJob", () => {
  it("is idle until begun, then starting, then holds the job the server started", async () => {
    const { result } = renderHook(() => useStartedJob(() => Promise.resolve(startedFixture({ job_id: "j7", kind: "run" }))));
    expect(result.current.state).toEqual({ phase: "idle" });
    act(() => void result.current.begin());
    expect(result.current.state).toEqual({ phase: "starting" });
    await waitFor(() => expect(result.current.state).toEqual({ phase: "started", jobId: "j7", kind: "run", followed: false }));
  });

  it("reads a busy rule with a job id as something that can be followed", async () => {
    const { result } = renderHook(() => useStartedJob(refuse(409, { error: "job_busy", job_id: "j9", job_kind: "simulate" })));
    act(() => void result.current.begin());
    await waitFor(() => expect(result.current.state).toEqual({ phase: "busy", jobId: "j9", kind: "simulate" }));
    act(() => result.current.follow("j9", "simulate"));
    expect(result.current.state).toEqual({ phase: "started", jobId: "j9", kind: "simulate", followed: true });
  });

  it("reads a busy rule with a null job id as one with nothing to follow", async () => {
    const { result } = renderHook(() => useStartedJob(refuse(409, { error: "job_busy", job_id: null, job_kind: "run" })));
    act(() => void result.current.begin());
    await waitFor(() => expect(result.current.state).toEqual({ phase: "busy", jobId: null, kind: "run" }));
  });

  it("keeps the problems of a 422 refusal", async () => {
    const problems = [{ code: "card_type_unknown", path: "subject_type", params: {} }];
    const { result } = renderHook(() => useStartedJob(refuse(422, { problems })));
    act(() => void result.current.begin());
    await waitFor(() => expect(result.current.state).toEqual({ phase: "refused", problems }));
  });

  it("words a paused rule, a forbidden start and any other failure apart", async () => {
    const answers = [refuse(409, { error: "rule_paused" }), refuse(403, null), refuse(500, null), () => Promise.reject(new Error("net"))];
    let at = 0;
    const { result } = renderHook(() => useStartedJob(() => answers[at++]()));
    for (const phase of ["paused", "forbidden", "failed", "failed"]) {
      act(() => void result.current.begin());
      await waitFor(() => expect(result.current.state.phase).toBe(phase));
    }
  });

  it("ignores an answer that arrives after a newer start", async () => {
    const pending: ((j: AutomationJobStarted) => void)[] = [];
    const { result } = renderHook(() => useStartedJob(() => new Promise<AutomationJobStarted>((res) => pending.push(res))));
    act(() => void result.current.begin());
    act(() => void result.current.begin());
    await act(async () => pending[1](startedFixture({ job_id: "new" })));
    await act(async () => pending[0](startedFixture({ job_id: "old" })));
    expect(result.current.state).toMatchObject({ phase: "started", jobId: "new" });
  });

  it("drops an answer that lands after the component went", async () => {
    let resolve: (j: AutomationJobStarted) => void = () => {};
    const { result, unmount } = renderHook(() => useStartedJob(() => new Promise<AutomationJobStarted>((res) => (resolve = res))));
    act(() => void result.current.begin());
    unmount();
    await act(async () => resolve(startedFixture()));
    expect(result.current.state).toEqual({ phase: "starting" });
  });
});
