import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

import { ApiError } from "@/api/client";
import { mockApi } from "@/test/apiMock";
import type { SurveyCostOp, SurveyLicenseOp } from "@/types";

import { useSurveyCostsDraft, useSurveyLicensesDraft } from "./useSurveyYearlyDraft";

const COSTS = "/surveys/s1/respond/c1/costs/preview";
const LICENSES = "/surveys/s1/respond/c1/licenses/preview";

/** The preview answer; `marker` says which request produced it. */
const answer = (marker: string) => ({ can_edit: true, years: [], catalogue: [], marker });
const markerOf = (data: unknown) => (data as { marker?: string } | undefined)?.marker;
const bodyOps = (call: { body: unknown }) => (call.body as { ops: unknown[] }).ops;

const SET_LIC: SurveyCostOp = { op: "set", year: 2026, key: "lic", amount: 5, renewal_date: null };

function gate() {
  let open!: () => void;
  const promise = new Promise<void>((res) => {
    open = res;
  });
  return { promise, open };
}

function mountCosts(ops: SurveyCostOp[] = []) {
  const onOps = vi.fn();
  const hook = renderHook(
    ({ ops }: { ops: SurveyCostOp[] }) => useSurveyCostsDraft("s1", "c1", ops, onOps),
    { initialProps: { ops } },
  );
  return { ...hook, onOps };
}

beforeEach(() => {
  mockApi.reset();
});

describe("useSurveyCostsDraft", () => {
  it("loads the preview with the starting ops", async () => {
    mockApi.on("post", COSTS, answer("load"));
    const { result } = mountCosts([SET_LIC]);

    await waitFor(() => expect(markerOf(result.current.data)).toBe("load"));
    expect(bodyOps(mockApi.callsOf("post", COSTS)[0])).toEqual([SET_LIC]);
    expect(result.current.providers).toBe(false);
    expect(result.current.busy).toBe(false);
  });

  it("a write appends and reports the new list", async () => {
    mockApi.on("post", COSTS, (_p, body) => answer(`ops:${(body as { ops: unknown[] }).ops.length}`));
    const { result, onOps } = mountCosts();
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:0"));

    await act(() => result.current.setItem(2026, "lic", { amount: 5, renewal_date: null }));

    expect(onOps).toHaveBeenCalledWith([SET_LIC]);
    expect(markerOf(result.current.data)).toBe("ops:1");
  });

  it("sends no provider, even when the dialog hands one in", async () => {
    mockApi.on("post", COSTS, answer("x"));
    const { result } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());

    await act(() =>
      result.current.setItem(2026, "lic", { amount: 5, renewal_date: null, provider_id: "p1" }),
    );

    const last = mockApi.callsOf("post", COSTS).at(-1);
    expect(bodyOps(last as { body: unknown })).toEqual([SET_LIC]);
  });

  it("maps the other three writers to their operations", async () => {
    mockApi.on("post", COSTS, answer("x"));
    const { result, onOps } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());

    await act(async () => {
      await result.current.removeItem(2026, "lic");
      await result.current.confirmYear(2026);
      await result.current.copyToForecast(2026, "lic");
    });

    expect(onOps).toHaveBeenLastCalledWith([
      { op: "remove", year: 2026, key: "lic" },
      { op: "confirm", year: 2026 },
      { op: "copy_to_forecast", year: 2026, key: "lic" },
    ]);
  });

  it("a refused write keeps the list and rethrows the refusal as the route sent it", async () => {
    mockApi.on("post", COSTS, answer("load"));
    const { result, onOps } = mountCosts();
    await waitFor(() => expect(markerOf(result.current.data)).toBe("load"));
    // The preview route answers a refusal with the service's status and a plain string code.
    mockApi.on("post", COSTS, () => {
      throw new ApiError("archived_item", 409, "archived_item");
    });

    await expect(
      act(() => result.current.setItem(2026, "lic", { amount: 5, renewal_date: null })),
    ).rejects.toMatchObject({ message: "archived_item", status: 409, detail: "archived_item" });

    expect(onOps).not.toHaveBeenCalled();
    expect(markerOf(result.current.data)).toBe("load");

    // The next write starts from the list as it was: the refused op is gone.
    mockApi.on("post", COSTS, (_p, body) => answer(JSON.stringify((body as { ops: unknown[] }).ops)));
    await act(() => result.current.confirmYear(2026));
    expect(onOps).toHaveBeenCalledWith([{ op: "confirm", year: 2026 }]);
  });

  it("another failure is rethrown as it came", async () => {
    mockApi.on("post", COSTS, answer("load"));
    const { result } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());
    mockApi.fail("post", COSTS, 500, "boom");

    await expect(act(() => result.current.confirmYear(2026))).rejects.toMatchObject({
      status: 500,
    });
  });

  it("two writes in a row are both kept, in order", async () => {
    const release = gate();
    let held = true;
    mockApi.on("post", COSTS, async (_p, body) => {
      const ops = (body as { ops: unknown[] }).ops;
      if (ops.length === 1 && held) await release.promise;
      return answer(`ops:${ops.length}`);
    });
    const { result, onOps } = mountCosts();
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:0"));

    let first!: Promise<void>;
    let second!: Promise<void>;
    act(() => {
      first = result.current.setItem(2026, "lic", { amount: 5, renewal_date: null });
      second = result.current.confirmYear(2026);
    });
    // The second write waits for the first: one write is on the wire.
    await waitFor(() => expect(mockApi.callsOf("post", COSTS)).toHaveLength(2));
    held = false;
    release.open();
    await act(async () => {
      await Promise.all([first, second]);
    });

    const last = mockApi.callsOf("post", COSTS).at(-1) as { body: unknown };
    expect(bodyOps(last)).toEqual([SET_LIC, { op: "confirm", year: 2026 }]);
    expect(onOps).toHaveBeenLastCalledWith([SET_LIC, { op: "confirm", year: 2026 }]);
    expect(markerOf(result.current.data)).toBe("ops:2");
  });

  it("a failed write does not block the one queued behind it", async () => {
    mockApi.on("post", COSTS, answer("load"));
    const { result, onOps } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());
    mockApi.fail("post", COSTS, 422, { code: "x", index: 0 });

    let first!: Promise<void>;
    let second!: Promise<void>;
    act(() => {
      first = result.current.setItem(2026, "lic", { amount: 5, renewal_date: null });
      second = result.current.confirmYear(2026);
    });
    await act(async () => {
      await Promise.allSettled([first, second]);
    });
    expect(onOps).not.toHaveBeenCalled();
    expect(mockApi.callsOf("post", COSTS)).toHaveLength(3);
  });

  it("is busy while a write is pending", async () => {
    const release = gate();
    mockApi.on("post", COSTS, async (_p, body) => {
      if ((body as { ops: unknown[] }).ops.length === 1) await release.promise;
      return answer("x");
    });
    const { result } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());

    let write!: Promise<void>;
    act(() => {
      write = result.current.confirmYear(2026);
    });
    await waitFor(() => expect(result.current.busy).toBe(true));
    release.open();
    await act(() => write);
    expect(result.current.busy).toBe(false);
  });

  it("undo: reloading with no ops shows the card's own data", async () => {
    mockApi.on("post", COSTS, (_p, body) => answer(`ops:${(body as { ops: unknown[] }).ops.length}`));
    const { result, rerender } = mountCosts([SET_LIC]);
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:1"));

    rerender({ ops: [] });
    act(() => result.current.reload());

    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:0"));
    expect(bodyOps(mockApi.callsOf("post", COSTS).at(-1) as { body: unknown })).toEqual([]);
  });

  it("a slow first load does not overwrite a later write", async () => {
    const release = gate();
    mockApi.on("post", COSTS, async (_p, body) => {
      if ((body as { ops: unknown[] }).ops.length === 0) {
        await release.promise;
        return answer("load");
      }
      return answer("write");
    });
    const { result } = mountCosts();

    await act(() => result.current.confirmYear(2026));
    expect(markerOf(result.current.data)).toBe("write");
    await act(async () => {
      release.open();
      await release.promise;
    });

    expect(markerOf(result.current.data)).toBe("write");
  });

  it("a reload after a write sends no second preview: one change is one request", async () => {
    mockApi.on("post", COSTS, (_p, body) => answer(`ops:${(body as { ops: unknown[] }).ops.length}`));
    const { result } = mountCosts();
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:0"));

    await act(() => result.current.confirmYear(2026));
    act(() => result.current.reload());

    // The load, then the write's own preview: nothing else.
    expect(mockApi.callsOf("post", COSTS)).toHaveLength(2);
    expect(markerOf(result.current.data)).toBe("ops:1");
  });

  it("after two quick writes with a reload between them, the view is the final draft", async () => {
    mockApi.on("post", COSTS, (_p, body) => answer(`ops:${(body as { ops: unknown[] }).ops.length}`));
    const { result } = mountCosts();
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ops:0"));

    let first!: Promise<void>;
    let second!: Promise<void>;
    act(() => {
      first = result.current.confirmYear(2026);
      second = result.current.confirmYear(2027);
    });
    await act(async () => {
      await first;
      result.current.reload();
      await second;
    });

    expect(markerOf(result.current.data)).toBe("ops:2");
  });

  it("a write finishing after the hook unmounted reports nothing", async () => {
    const release = gate();
    mockApi.on("post", COSTS, async (_p, body) => {
      if ((body as { ops: unknown[] }).ops.length === 1) await release.promise;
      return answer("x");
    });
    const { result, onOps, unmount } = mountCosts();
    await waitFor(() => expect(result.current.data).toBeDefined());

    let write!: Promise<void>;
    act(() => {
      write = result.current.confirmYear(2026);
    });
    unmount();
    release.open();
    await write;

    expect(onOps).not.toHaveBeenCalled();
  });

  it("keeps the load error and clears it on the next good answer", async () => {
    mockApi.fail("post", COSTS, 500, "boom");
    const { result } = mountCosts();
    await waitFor(() => expect(result.current.error).toBeTruthy());

    mockApi.on("post", COSTS, answer("ok"));
    act(() => result.current.reload());
    await waitFor(() => expect(markerOf(result.current.data)).toBe("ok"));
    expect(result.current.error).toBeNull();
  });
});

describe("useSurveyLicensesDraft", () => {
  it("previews on its own route and maps the writers to license operations", async () => {
    mockApi.on("post", LICENSES, answer("x"));
    const onOps = vi.fn();
    const ops: SurveyLicenseOp[] = [];
    const { result } = renderHook(() => useSurveyLicensesDraft("s1", "c1", ops, onOps));
    await waitFor(() => expect(result.current.data).toBeDefined());

    await act(async () => {
      await result.current.setCell(2026, "users", "prod", { licensed: 10, actual: null });
      await result.current.removeCell(2026, "users", "prod");
      await result.current.confirmYear(2026);
      await result.current.copyToForecast(2026, "users", "prod");
    });

    expect(onOps).toHaveBeenLastCalledWith([
      { op: "set", year: 2026, metric: "users", key: "prod", licensed: 10, actual: null },
      { op: "remove", year: 2026, metric: "users", key: "prod" },
      { op: "confirm", year: 2026 },
      { op: "copy_to_forecast", year: 2026, metric: "users", key: "prod" },
    ]);
    expect(mockApi.callsOf("post", COSTS)).toHaveLength(0);
  });
});
