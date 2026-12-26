import { act, renderHook, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/api/client";
import type { StoreItem } from "./types";
import type { UpdateQueueOptions } from "./updateAllRunner";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() }, isAbortError: () => false }));
vi.mock("./updateAllRunner", () => ({ runUpdateQueue: vi.fn() }));

import { runUpdateQueue } from "./updateAllRunner";
import { UPDATE_POLL_MS, useUpdateAll } from "./useUpdateAll";

const item = (key: string): StoreItem => ({
  key,
  name: key,
  description: "",
  price: "",
  payment_link: "",
  version: "1.1.0",
  installed_version: "1.0.0",
  update_available: true,
  entitlement_state: "free",
});
const ITEMS = [item("alpha"), item("beta")];

/** The queue under test control: its options, and the switch that ends it. */
let queue: UpdateQueueOptions;
let finish: () => void;

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(runUpdateQueue).mockImplementation((_items, options) => {
    queue = options;
    return new Promise<void>((resolve) => {
      finish = resolve;
    });
  });
});

describe("useUpdateAll", () => {
  it("runs the given items and reports each one's progress", async () => {
    const onFinished = vi.fn();
    const { result } = renderHook(() => useUpdateAll(onFinished, 7), { wrapper: StrictMode });
    expect(result.current).toMatchObject({ status: "idle", items: [], states: {} });

    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    expect(vi.mocked(runUpdateQueue).mock.calls[0][0]).toEqual(ITEMS);
    expect(queue.pollMs).toBe(7);
    expect(queue.shouldStop()).toBe(false);
    expect(result.current).toMatchObject({
      status: "running",
      items: ITEMS,
      states: { alpha: { phase: "queued" }, beta: { phase: "queued" } },
      stopping: false,
    });

    act(() => queue.onProgress("alpha", { phase: "updated" }));
    expect(result.current.states).toEqual({
      alpha: { phase: "updated" },
      beta: { phase: "queued" },
    });
    expect(onFinished).not.toHaveBeenCalled();

    act(() => finish());
    await waitFor(() => expect(result.current.status).toBe("done"));
    expect(onFinished).toHaveBeenCalledTimes(1);
    expect(result.current.items).toEqual(ITEMS);
    expect(result.current.states.alpha).toEqual({ phase: "updated" });
  });

  it("polls every two seconds unless told otherwise", () => {
    const { result } = renderHook(() => useUpdateAll(() => {}));
    act(() => result.current.start(ITEMS));
    expect(queue.pollMs).toBe(UPDATE_POLL_MS);
    expect(UPDATE_POLL_MS).toBe(2000);
  });

  it("starts with the newest poll interval", () => {
    const { result, rerender } = renderHook(({ pollMs }) => useUpdateAll(() => {}, pollMs), {
      initialProps: { pollMs: 7 },
    });
    rerender({ pollMs: 11 });
    act(() => result.current.start(ITEMS));
    expect(queue.pollMs).toBe(11);
  });

  it("starts nothing for an empty list, and never two runs at once", () => {
    const { result } = renderHook(() => useUpdateAll(() => {}));
    act(() => result.current.start([]));
    expect(result.current.status).toBe("idle");
    act(() => result.current.start(ITEMS));
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
  });

  it("tells the queue to stop, and says so until the run has ended", async () => {
    const { result } = renderHook(() => useUpdateAll(() => {}));
    act(() => result.current.stop());
    expect(result.current.stopping).toBe(false);

    act(() => result.current.start(ITEMS));
    act(() => result.current.stop());
    expect(queue.shouldStop()).toBe(true);
    expect(result.current).toMatchObject({ status: "running", stopping: true });

    act(() => finish());
    await waitFor(() => expect(result.current.status).toBe("done"));
    expect(result.current.stopping).toBe(false);

    // A stopped run does not stop the next one.
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(2);
    expect(queue.shouldStop()).toBe(false);
    expect(result.current).toMatchObject({ status: "running", stopping: false });
  });

  it("forgets a finished run on reset, but not a running one", async () => {
    const { result } = renderHook(() => useUpdateAll(() => {}));
    act(() => result.current.start(ITEMS));
    act(() => result.current.reset());
    expect(result.current.status).toBe("running");

    act(() => finish());
    await waitFor(() => expect(result.current.status).toBe("done"));
    act(() => result.current.reset());
    expect(result.current).toMatchObject({ status: "idle", items: [], states: {} });
  });

  it("keeps an unconfirmed apply locked through failed reads until a terminal failure", async () => {
    const onFinished = vi.fn();
    let answer!: (row: unknown) => void;
    vi.mocked(api.get)
      .mockResolvedValueOnce({ id: "another-upload", status: "installed" })
      .mockRejectedValueOnce(new Error("offline"))
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            answer = resolve;
          }),
      );
    const { result } = renderHook(() => useUpdateAll(onFinished, 1));
    act(() => result.current.start(ITEMS));
    await act(async () => {
      queue.onProgress("alpha", {
        phase: "failed",
        reason: "noAnswer",
        pendingApplyId: "id-alpha",
      });
      finish();
    });
    expect(result.current.status).toBe("done");
    act(() => result.current.reset());
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(3));
    await act(async () =>
      answer({ id: "id-alpha", status: "failed", error_message: "Apply failed" }),
    );
    expect(result.current.states.alpha).toEqual({
      phase: "failed",
      reason: "error",
      message: "Apply failed",
    });
    expect(onFinished).toHaveBeenCalledTimes(2);
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(2);
  });

  it("abandons an unconfirmed apply status read on unmount", async () => {
    let answer!: (row: unknown) => void;
    vi.mocked(api.get).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          answer = resolve;
        }),
    );
    const onFinished = vi.fn();
    const { result, unmount } = renderHook(() => useUpdateAll(onFinished, 1));
    act(() => result.current.start(ITEMS));
    await act(async () => {
      queue.onProgress("alpha", { phase: "failed", reason: "error", pendingApplyId: "id-alpha" });
      finish();
    });
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
    const signal = vi.mocked(api.get).mock.calls[0][1]?.signal;
    unmount();
    expect(signal?.aborted).toBe(true);
    await act(async () => answer({ id: "id-alpha", status: "installed" }));
    expect(onFinished).toHaveBeenCalledTimes(1);
  });

  it("calls the newest onFinished", async () => {
    const first = vi.fn();
    const second = vi.fn();
    const { result, rerender } = renderHook(({ cb }) => useUpdateAll(cb), {
      initialProps: { cb: first },
    });
    act(() => result.current.start(ITEMS));
    rerender({ cb: second });
    act(() => finish());
    await waitFor(() => expect(second).toHaveBeenCalledTimes(1));
    expect(first).not.toHaveBeenCalled();
  });

  it("stops the queue and writes nothing once its page is gone", async () => {
    const onFinished = vi.fn();
    const { result, unmount } = renderHook(() => useUpdateAll(onFinished));
    act(() => result.current.start(ITEMS));
    const last = result.current;
    unmount();
    expect(queue.shouldStop()).toBe(true);

    await act(async () => {
      queue.onProgress("alpha", { phase: "updated" });
      finish();
      await Promise.resolve();
    });
    expect(onFinished).not.toHaveBeenCalled();
    expect(result.current).toBe(last);
  });
});
