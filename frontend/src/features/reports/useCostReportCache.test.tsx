import { act, renderHook } from "@testing-library/react";
import { StrictMode, useEffect } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { useCostReportCache } from "./useCostReportCache";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));

beforeEach(() => {
  vi.mocked(api.get).mockResolvedValue({ total: 10 });
});

describe("useCostReportCache", () => {
  it("shares pending and completed reads with the same query parameters", async () => {
    let resolve!: (value: unknown) => void;
    vi.mocked(api.get).mockImplementation(
      () =>
        new Promise((done) => {
          resolve = done;
        }) as never,
    );
    const { result } = renderHook(() => useCostReportCache("2026"));
    const consumer = new AbortController();
    const first = result.current("/reports/cost-treemap?type=Application&fiscal_year=2026", {
      signal: consumer.signal,
    });
    consumer.abort();
    const second = result.current("/reports/cost-treemap?fiscal_year=2026&type=Application");
    expect(second).toBe(first);
    expect(vi.mocked(api.get).mock.calls[0][1]?.signal?.aborted).toBe(false);
    resolve({ total: 10 });
    await expect(second).resolves.toEqual({ total: 10 });
    await expect(
      result.current("/reports/cost-treemap?type=Application&fiscal_year=2026"),
    ).resolves.toEqual({ total: 10 });
    expect(api.get).toHaveBeenCalledTimes(1);
  });

  it("discards cached reads and aborts unfinished reads when context changes or the report closes", async () => {
    const { result, rerender, unmount } = renderHook((context) => useCostReportCache(context), {
      initialProps: "2026",
    });
    await result.current("/reports/cost-treemap?type=Application");
    const firstSignal = vi.mocked(api.get).mock.calls[0][1]?.signal;
    rerender("2025");
    expect(firstSignal?.aborted).toBe(false);
    await result.current("/reports/cost-treemap?type=Application");
    expect(api.get).toHaveBeenCalledTimes(2);
    vi.mocked(api.get).mockImplementation(() => new Promise(() => {}));
    void result.current("/reports/cost-sankey");
    const pendingSignal = vi.mocked(api.get).mock.calls[2][1]?.signal;
    unmount();
    expect(pendingSignal?.aborted).toBe(true);
  });

  it("retries a rejected request instead of caching the failure", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("unavailable"));
    const { result } = renderHook(() => useCostReportCache("2026"));
    await expect(result.current("/reports/cost-sankey")).rejects.toThrow("unavailable");
    await expect(result.current("/reports/cost-sankey")).resolves.toEqual({ total: 10 });
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("can read after StrictMode's cleanup and setup cycle", async () => {
    const pending: { resolve: (value: unknown) => void; reject: (error: Error) => void }[] = [];
    vi.mocked(api.get).mockImplementation(
      () =>
        new Promise((resolve, reject) => {
          pending.push({ resolve, reject });
        }) as never,
    );
    const { result } = renderHook(
      () => {
        const get = useCostReportCache("2026");
        useEffect(() => {
          void get("/reports/cost-treemap").catch(() => {});
        }, [get]);
        return get;
      },
      { wrapper: StrictMode },
    );
    expect(api.get).toHaveBeenCalledTimes(2);
    expect(vi.mocked(api.get).mock.calls[0][1]?.signal?.aborted).toBe(true);
    expect(vi.mocked(api.get).mock.calls[1][1]?.signal?.aborted).toBe(false);
    await act(async () => {
      pending[0].reject(new Error("aborted"));
    });
    const shared = result.current("/reports/cost-treemap");
    expect(api.get).toHaveBeenCalledTimes(2);
    pending[1].resolve({ total: 10 });
    await expect(shared).resolves.toEqual({ total: 10 });
  });
});
