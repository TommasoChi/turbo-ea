import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { BuildCostResponse, BuildCostRow } from "@/types";
import { useBuildCostData } from "./useBuildCostData";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));

const get = vi.mocked(api.get);

function row(id: string): BuildCostRow {
  return {
    id,
    kind: "cost",
    initiative_id: "i1",
    category: "capex",
    amount: 1,
    fiscal_year: null,
    date: "2026-01-01",
    parent_provider_id: null,
    parent_provider_name: null,
    provider_id: null,
    provider_name: null,
  };
}

function page(
  n: number,
  rows: string[],
  total: number,
  over: Partial<BuildCostResponse> = {},
): BuildCostResponse {
  return {
    fiscal_year: 2026,
    current_fiscal_year: 2026,
    fiscal_year_start: 1,
    years: [2026],
    narrowed_by_child_provider: false,
    initiatives: n === 1 ? [{ id: "i1" } as never] : null,
    rows: rows.map(row),
    total,
    page: n,
    page_size: 10000,
    ...over,
  };
}

const params = { fiscalYear: 2026, groupBy: null, cardFilters: undefined };

beforeEach(() => get.mockReset());

describe("useBuildCostData", () => {
  it("loads every page and takes initiatives from page 1", async () => {
    get
      .mockResolvedValueOnce(page(1, ["a", "b"], 3) as never)
      .mockResolvedValueOnce(page(2, ["c"], 3) as never);
    const { result } = renderHook(() =>
      useBuildCostData({ fiscalYear: 2026, groupBy: "g", cardFilters: "f=1" }),
    );
    await waitFor(() => expect(result.current.data).not.toBeNull());
    expect(result.current.data?.rows.map((r) => r.id)).toEqual(["a", "b", "c"]);
    expect(result.current.data?.initiatives).toEqual([{ id: "i1" }]);
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBe(false);
    const first = String(get.mock.calls[0][0]);
    expect(first).toContain("/reports/ppm/build-cost?");
    expect(first).toContain("page=1");
    expect(first).toContain("page_size=10000");
    expect(first).toContain("fiscal_year=2026");
    expect(first).toContain("group_by=g");
    expect(first).toContain("card_filters=f%3D1");
    expect(String(get.mock.calls[1][0])).toContain("page=2");
  });

  it("omits the optional parameters it was not given", async () => {
    get.mockResolvedValueOnce(page(1, ["a"], 1) as never);
    renderHook(() => useBuildCostData({ fiscalYear: null, groupBy: null, cardFilters: undefined }));
    await waitFor(() => expect(get).toHaveBeenCalled());
    const url = String(get.mock.calls[0][0]);
    expect(url).not.toContain("fiscal_year");
    expect(url).not.toContain("group_by");
    expect(url).not.toContain("card_filters");
  });

  it("fails when the total changes between pages", async () => {
    get
      .mockResolvedValueOnce(page(1, ["a"], 2) as never)
      .mockResolvedValueOnce(page(2, ["b"], 3) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
    expect(result.current.data).toBeNull();
    expect(result.current.loading).toBe(false);
  });

  it("fails on a repeated row id", async () => {
    get
      .mockResolvedValueOnce(page(1, ["a"], 2) as never)
      .mockResolvedValueOnce(page(2, ["a"], 2) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
  });

  it("fails on an empty page before the total is reached", async () => {
    get
      .mockResolvedValueOnce(page(1, ["a"], 2) as never)
      .mockResolvedValueOnce(page(2, [], 2) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
  });

  it("ignores the answer of a superseded fiscal year", async () => {
    let resolveOld!: (v: unknown) => void;
    get
      .mockImplementationOnce(() => new Promise((resolve) => (resolveOld = resolve)) as never)
      .mockResolvedValueOnce(page(1, ["new"], 1, { fiscal_year: 2027 }) as never);
    const { result, rerender } = renderHook((p) => useBuildCostData(p), {
      initialProps: params,
    });
    await waitFor(() => expect(resolveOld).toBeDefined());
    rerender({ ...params, fiscalYear: 2027 });
    await waitFor(() => expect(result.current.data?.fiscal_year).toBe(2027));
    resolveOld(page(1, ["old"], 1));
    await new Promise((r) => setTimeout(r, 0));
    expect(result.current.data?.rows.map((r) => r.id)).toEqual(["new"]);
  });

  it("keeps the previous data while the next year loads", async () => {
    let resolveNext!: (v: unknown) => void;
    get
      .mockResolvedValueOnce(page(1, ["old"], 1) as never)
      .mockImplementationOnce(() => new Promise((resolve) => (resolveNext = resolve)) as never);
    const { result, rerender } = renderHook((p) => useBuildCostData(p), {
      initialProps: params,
    });
    await waitFor(() => expect(result.current.data).not.toBeNull());
    rerender({ ...params, fiscalYear: 2027 });
    await waitFor(() => expect(result.current.loading).toBe(true));
    expect(result.current.data?.rows.map((r) => r.id)).toEqual(["old"]);
    resolveNext(page(1, ["new"], 1));
    await waitFor(() => expect(result.current.data?.rows.map((r) => r.id)).toEqual(["new"]));
    expect(result.current.loading).toBe(false);
  });

  it("keeps the last good data and flags the error when the next load fails", async () => {
    get
      .mockResolvedValueOnce(page(1, ["old"], 1) as never)
      .mockRejectedValueOnce(new Error("boom"));
    const { result, rerender } = renderHook((p) => useBuildCostData(p), {
      initialProps: params,
    });
    await waitFor(() => expect(result.current.data).not.toBeNull());
    rerender({ ...params, fiscalYear: 2027 });
    await waitFor(() => expect(result.current.error).toBe(true));
    expect(result.current.loading).toBe(false);
    expect(result.current.data?.rows[0].id).toBe("old");
  });

  it("fails when a page carries more rows than the total", async () => {
    get.mockResolvedValueOnce(page(1, ["a", "b"], 1) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
  });

  it("loads an empty report with no rows and no error", async () => {
    get.mockResolvedValueOnce(page(1, [], 0) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.data).not.toBeNull());
    expect(result.current.data?.rows).toEqual([]);
    expect(result.current.error).toBe(false);
    expect(result.current.loading).toBe(false);
  });

  it("reports the grouping the data on screen was served for, not the requested one", async () => {
    let resolveNext!: (v: unknown) => void;
    get
      .mockResolvedValueOnce(page(1, ["old"], 1) as never)
      .mockImplementationOnce(() => new Promise((resolve) => (resolveNext = resolve)) as never);
    const { result, rerender } = renderHook((p) => useBuildCostData(p), {
      initialProps: { ...params, groupBy: "A" as string | null },
    });
    await waitFor(() => expect(result.current.data).not.toBeNull());
    expect(result.current.servedGroupBy).toBe("A");
    rerender({ ...params, groupBy: null });
    await waitFor(() => expect(result.current.loading).toBe(true));
    expect(result.current.servedGroupBy).toBe("A");
    resolveNext(page(1, ["new"], 1));
    await waitFor(() => expect(result.current.servedGroupBy).toBeNull());
  });

  it("retry loads again after a failure", async () => {
    get.mockRejectedValueOnce(new Error("boom")).mockResolvedValueOnce(page(1, ["a"], 1) as never);
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
    result.current.retry();
    await waitFor(() => expect(result.current.data?.rows).toHaveLength(1));
    expect(result.current.error).toBe(false);
  });

  it("while held it sends nothing and stays loading without an error", async () => {
    const { result } = renderHook(() => useBuildCostData({ ...params, hold: true }));
    await new Promise((r) => setTimeout(r, 0));
    expect(get).not.toHaveBeenCalled();
    expect(result.current.loading).toBe(true);
    expect(result.current.error).toBe(false);
    expect(result.current.data).toBeNull();
  });

  it("passes the abort signal to every page request", async () => {
    get.mockResolvedValueOnce(page(1, ["a"], 1) as never);
    renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(get).toHaveBeenCalled());
    const options = get.mock.calls[0][1] as { signal: AbortSignal };
    expect(options.signal).toBeInstanceOf(AbortSignal);
  });

  it("does not flag an error for a superseded request that fails late", async () => {
    let rejectOld!: (e: Error) => void;
    get
      .mockImplementationOnce(() => new Promise((_, reject) => (rejectOld = reject)) as never)
      .mockResolvedValueOnce(page(1, ["new"], 1) as never);
    const { result, rerender } = renderHook((p) => useBuildCostData(p), { initialProps: params });
    await waitFor(() => expect(rejectOld).toBeDefined());
    rerender({ ...params, fiscalYear: 2027 });
    await waitFor(() => expect(result.current.data?.rows.map((r) => r.id)).toEqual(["new"]));

    await act(async () => {
      rejectOld(new Error("late"));
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe(false);
    expect(result.current.data?.rows.map((r) => r.id)).toEqual(["new"]);
  });

  it("retry sends a fresh request and clears the error while it loads", async () => {
    get.mockRejectedValueOnce(new Error("boom"));
    const { result } = renderHook(() => useBuildCostData(params));
    await waitFor(() => expect(result.current.error).toBe(true));
    expect(get).toHaveBeenCalledTimes(1);
    get.mockResolvedValueOnce(page(1, ["a"], 1) as never);

    act(() => result.current.retry());
    await waitFor(() => expect(result.current.data).not.toBeNull());

    expect(get).toHaveBeenCalledTimes(2);
    act(() => result.current.retry());
    await waitFor(() => expect(get).toHaveBeenCalledTimes(3));
  });
});
