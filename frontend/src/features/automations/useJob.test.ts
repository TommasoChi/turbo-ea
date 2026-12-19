import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import type { AutomationJob } from "@/types";
import { useJob } from "./useJob";

const job = (state: AutomationJob["state"], over: Partial<AutomationJob> = {}): AutomationJob => ({
  job_id: "j1",
  rule_id: "r1",
  kind: "simulate",
  state,
  progress: {},
  result: null,
  error: null,
  started_at: null,
  finished_at: null,
  ...over,
});

const polls = () => mockApi.callsOf("get", "/automations/jobs/j1").length;
const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

describe("useJob", () => {
  beforeEach(() => {
    mockApi.reset();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("polls every 1.5 seconds until the job is done, then stops", async () => {
    const answers = [job("running", { progress: { scanned: 10, total: 40 } }), job("running"), job("done", { result: { scanned: 40 } })];
    mockApi.on("get", "/automations/jobs/j1", () => answers.shift());
    const { result } = renderHook(() => useJob("j1"));
    await tick(0);
    expect(result.current.job?.state).toBe("running");
    expect(result.current.job?.progress).toEqual({ scanned: 10, total: 40 });
    await tick(1499);
    expect(polls()).toBe(1);
    await tick(1);
    expect(polls()).toBe(2);
    await tick(1500);
    expect(result.current.job?.state).toBe("done");
    await tick(10_000);
    expect(polls()).toBe(3);
    expect(result.current.lost).toBe(false);
  });

  it("does nothing without a job", async () => {
    const { result } = renderHook(() => useJob(null));
    await tick(5000);
    expect(polls()).toBe(0);
    expect(result.current).toMatchObject({ job: null, lost: false, failed: false });
  });

  it("says the run is lost when the job disappears after a poll that worked", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => job("running"));
    const { result } = renderHook(() => useJob("j1"));
    await tick(0);
    mockApi.fail("get", "/automations/jobs/j1", 404, "Job not found");
    await tick(1500);
    expect(result.current.lost).toBe(true);
    await tick(10_000);
    expect(polls()).toBe(2);
  });

  it("says the run is lost when the very first answer is a 404 (a job somebody else started)", async () => {
    mockApi.fail("get", "/automations/jobs/j1", 404, "Job not found");
    const { result } = renderHook(() => useJob("j1"));
    await tick(0);
    expect(result.current.lost).toBe(true);
    expect(result.current.job).toBeNull();
  });

  it("stops polling and reports a failure for any other error", async () => {
    mockApi.fail("get", "/automations/jobs/j1", 500, "boom");
    const { result } = renderHook(() => useJob("j1"));
    await tick(0);
    expect(result.current.failed).toBe(true);
    expect(result.current.lost).toBe(false);
    await tick(10_000);
    expect(polls()).toBe(1);
  });

  it("stops on unmount", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => job("running"));
    const { unmount } = renderHook(() => useJob("j1"));
    await tick(0);
    await tick(1500);
    expect(polls()).toBe(2);
    unmount();
    await tick(10_000);
    expect(polls()).toBe(2);
  });

  it("starts over for another job and shows nothing of the one before", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => job("done"));
    mockApi.on("get", "/automations/jobs/j2", () => job("running", { job_id: "j2" }));
    const { result, rerender } = renderHook(({ id }) => useJob(id), { initialProps: { id: "j1" } });
    await tick(0);
    expect(result.current.job?.job_id).toBe("j1");
    rerender({ id: "j2" });
    expect(result.current.job).toBeNull();
    await tick(0);
    expect(result.current.job?.job_id).toBe("j2");
  });
});
