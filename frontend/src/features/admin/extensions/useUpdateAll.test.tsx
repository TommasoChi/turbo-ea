import { act, renderHook, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/api/client";
import type { StoreItem } from "./types";
import type { UpdateQueueOptions } from "./updateAllRunner";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn() },
  isAbortError: () => false,
  ApiError: class ApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
}));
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
let pendingFinishes: (() => void)[] = [];

beforeEach(() => {
  pendingFinishes = [];
  vi.clearAllMocks();
  sessionStorage.clear();
  vi.mocked(runUpdateQueue).mockImplementation((_items, options) => {
    queue = options;
    return new Promise<void>((resolve) => {
      finish = resolve;
      pendingFinishes.push(resolve);
    });
  });
});

afterEach(async () => {
  await act(async () => {
    for (const resolve of pendingFinishes) resolve();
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
        pendingApplyId: "11111111-1111-4111-8111-111111111111",
      });
      finish();
    });
    expect(result.current.status).toBe("done");
    act(() => result.current.reset());
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(3));
    await act(async () =>
      answer({
        id: "11111111-1111-4111-8111-111111111111",
        status: "failed",
        error_message: "Apply failed",
      }),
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
      queue.onProgress("alpha", {
        phase: "failed",
        reason: "error",
        pendingApplyId: "11111111-1111-4111-8111-111111111111",
      });
      finish();
    });
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
    const signal = vi.mocked(api.get).mock.calls[0][1]?.signal;
    unmount();
    expect(signal?.aborted).toBe(true);
    await act(async () =>
      answer({ id: "11111111-1111-4111-8111-111111111111", status: "installed" }),
    );
    expect(onFinished).toHaveBeenCalledTimes(1);
  });

  it.each(["installed", "failed"])(
    "reconciles an apply submitted before unmount: %s",
    async (status) => {
      vi.mocked(api.get).mockResolvedValue({
        id: "11111111-1111-4111-8111-111111111111",
        status: "previewed",
      });
      const first = renderHook(() => useUpdateAll(() => {}, 1));
      act(() => first.result.current.start(ITEMS));
      act(() => queue.onApplyPending?.("11111111-1111-4111-8111-111111111111"));
      first.unmount();
      await act(async () => {
        queue.onProgress("alpha", {
          phase: "failed",
          reason: "noAnswer",
          pendingApplyId: "11111111-1111-4111-8111-111111111111",
        });
        finish();
      });
      const onFinished = vi.fn();
      const second = renderHook(() => useUpdateAll(onFinished, 1));
      expect(second.result.current.pendingApply?.id).toBe("11111111-1111-4111-8111-111111111111");
      act(() => second.result.current.start(ITEMS));
      expect(runUpdateQueue).toHaveBeenCalledTimes(1);
      await waitFor(() => expect(api.get).toHaveBeenCalled());
      vi.mocked(api.get).mockResolvedValue({ id: "11111111-1111-4111-8111-111111111111", status });
      await waitFor(() => expect(second.result.current.pendingApply).toBeUndefined());
      expect(onFinished).toHaveBeenCalledTimes(1);
      expect(sessionStorage.length).toBe(0);
      act(() => second.result.current.start(ITEMS));
      expect(runUpdateQueue).toHaveBeenCalledTimes(2);
    },
  );

  it("reconciles an unknown outcome after the detached queue settles without replay", async () => {
    const id = "11111111-1111-4111-8111-111111111111";
    vi.mocked(api.get).mockResolvedValue({ id, status: "previewed" });
    const first = renderHook(() => useUpdateAll(() => {}, 1));
    act(() => first.result.current.start(ITEMS));
    const detached = queue;
    first.unmount();
    const second = renderHook(() => useUpdateAll(() => {}, 1), { wrapper: StrictMode });
    expect(second.result.current.status).toBe("running");
    act(() => second.result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    await act(async () => {
      detached.onApplyPending?.(id);
      detached.onProgress("alpha", { phase: "failed", reason: "noAnswer", pendingApplyId: id });
      finish();
    });
    expect(second.result.current.pendingApply?.id).toBe(id);
    act(() => second.result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    vi.mocked(api.get).mockResolvedValue({ id, status: "installed" });
    await waitFor(() => expect(second.result.current.pendingApply).toBeUndefined());
    act(() => second.result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(2);
  });

  it.each([404, 410])("releases a discarded apply after remount: %s", async (status) => {
    sessionStorage.setItem("extensions.pendingBatchApply", "22222222-2222-4222-8222-222222222222");
    vi.mocked(api.get).mockRejectedValue(new ApiError("Gone", status));
    const { result } = renderHook(() => useUpdateAll(() => {}, 1));
    expect(result.current.pendingApply?.id).toBe("22222222-2222-4222-8222-222222222222");
    await waitFor(() => expect(result.current.pendingApply).toBeUndefined());
    act(() => result.current.start(ITEMS));
    expect(runUpdateQueue).toHaveBeenCalledTimes(1);
  });

  it.each(["../../license", "abc"])(
    "ignores a malformed saved apply ID without requesting its path: %s",
    (id) => {
      sessionStorage.setItem("extensions.pendingBatchApply", id);
      const { result } = renderHook(() => useUpdateAll(() => {}, 1));
      expect(result.current.status).toBe("idle");
      expect(sessionStorage.length).toBe(0);
      expect(api.get).not.toHaveBeenCalled();
    },
  );

  it("mounts when session storage reads are denied", () => {
    const read = vi
      .spyOn(Object.getPrototypeOf(sessionStorage), "getItem")
      .mockImplementation(() => {
        throw new DOMException("Denied", "SecurityError");
      });
    try {
      const { result } = renderHook(() => useUpdateAll(() => {}, 1));
      expect(result.current.status).toBe("idle");
      expect(read).toHaveBeenCalled();
    } finally {
      read.mockRestore();
    }
  });

  it("releases a terminal apply even when storage cleanup is denied", async () => {
    sessionStorage.setItem("extensions.pendingBatchApply", "11111111-1111-4111-8111-111111111111");
    vi.mocked(api.get).mockResolvedValue({
      id: "11111111-1111-4111-8111-111111111111",
      status: "installed",
    });
    const remove = vi
      .spyOn(Object.getPrototypeOf(sessionStorage), "removeItem")
      .mockImplementation(() => {
        throw new DOMException("Denied", "SecurityError");
      });
    try {
      const { result } = renderHook(() => useUpdateAll(() => {}, 1));
      await waitFor(() => expect(result.current.pendingApply).toBeUndefined());
      act(() => result.current.start(ITEMS));
      expect(runUpdateQueue).toHaveBeenCalledTimes(1);
    } finally {
      remove.mockRestore();
    }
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
