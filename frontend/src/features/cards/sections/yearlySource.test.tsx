import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  isAbortError: () => false,
}));

import { api } from "@/api/client";
import { useCardCostsSource, useCardLicensesSource } from "./yearlySource";

const mocked = vi.mocked(api);

beforeEach(() => {
  vi.clearAllMocks();
  mocked.get.mockResolvedValue({ years: [] });
  mocked.put.mockResolvedValue({});
  mocked.post.mockResolvedValue({});
  mocked.delete.mockResolvedValue({});
});

describe("useCardCostsSource", () => {
  it("reads /cards/{id}/costs and exposes it", async () => {
    const { result } = renderHook(() => useCardCostsSource("c1"));
    await waitFor(() => expect(result.current.data).toEqual({ years: [] }));
    expect(mocked.get.mock.calls[0][0]).toBe("/cards/c1/costs");
    expect(result.current.providers).toBe(true);
  });

  it("sends nothing for a null card", async () => {
    renderHook(() => useCardCostsSource(null));
    await Promise.resolve();
    expect(mocked.get).not.toHaveBeenCalled();
  });

  it("does not read when asked for writers only", async () => {
    renderHook(() => useCardCostsSource("c1", 0, { read: false }));
    await Promise.resolve();
    expect(mocked.get).not.toHaveBeenCalled();
  });

  it("writes through the card cost routes", async () => {
    const { result } = renderHook(() => useCardCostsSource("c1", 0, { read: false }));
    const body = { amount: 5, renewal_date: null };
    await act(() => result.current.setItem(2026, "licenses", body));
    expect(mocked.put).toHaveBeenCalledWith("/cards/c1/costs/2026/items/licenses", body);
    await act(() => result.current.removeItem(2026, "licenses"));
    expect(mocked.delete).toHaveBeenCalledWith("/cards/c1/costs/2026/items/licenses");
    await act(() => result.current.confirmYear(2026));
    expect(mocked.post).toHaveBeenCalledWith("/cards/c1/costs/2026/confirm");
    await act(() => result.current.copyToForecast(2026, "licenses"));
    expect(mocked.post).toHaveBeenCalledWith("/cards/c1/costs/2026/items/licenses/copy-to-forecast");
  });

  it("reload reads again", async () => {
    const { result } = renderHook(() => useCardCostsSource("c1"));
    await waitFor(() => expect(mocked.get).toHaveBeenCalledTimes(1));
    act(() => result.current.reload());
    await waitFor(() => expect(mocked.get).toHaveBeenCalledTimes(2));
  });
});

describe("useCardLicensesSource", () => {
  it("reads /cards/{id}/licenses and sends nothing for a null card", async () => {
    const { result } = renderHook(() => useCardLicensesSource("c1"));
    await waitFor(() => expect(result.current.data).toEqual({ years: [] }));
    expect(mocked.get.mock.calls[0][0]).toBe("/cards/c1/licenses");
    mocked.get.mockClear();
    renderHook(() => useCardLicensesSource(null));
    await Promise.resolve();
    expect(mocked.get).not.toHaveBeenCalled();
  });

  it("writes through the card license routes", async () => {
    const { result } = renderHook(() => useCardLicensesSource("c1", 0, { read: false }));
    const body = { licensed: 10, actual: null };
    await act(() => result.current.setCell(2026, "users", "std", body));
    expect(mocked.put).toHaveBeenCalledWith("/cards/c1/licenses/2026/items/users/std", body);
    await act(() => result.current.removeCell(2026, "users", "std"));
    expect(mocked.delete).toHaveBeenCalledWith("/cards/c1/licenses/2026/items/users/std");
    await act(() => result.current.confirmYear(2026));
    expect(mocked.post).toHaveBeenCalledWith("/cards/c1/licenses/2026/confirm");
    await act(() => result.current.copyToForecast(2026, "users", "std"));
    expect(mocked.post).toHaveBeenCalledWith(
      "/cards/c1/licenses/2026/items/users/std/copy-to-forecast",
    );
  });
});
