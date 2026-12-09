import { act, renderHook, waitFor } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { DiagramNotation } from "@/types";
import { useLdvGraph } from "./useLdvGraph";

const flags = vi.hoisted(() => ({ enabled: true, ready: true, error: false }));
vi.mock("@/hooks/useArchimateEnabled", () => ({
  useArchimateEnabled: () => ({ archimateEnabled: flags.enabled, archimateLoaded: flags.ready }),
}));
vi.mock("@/hooks/useArchimateLdvScopes", () => ({
  useArchimateLdvScopes: () => ({ scopes: [], loading: false, error: flags.error, retry: vi.fn() }),
}));
vi.mock("./ldvDisplaySettings", () => ({
  useLdvNotation: () => useState<DiagramNotation>("standard"),
}));
vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn() },
}));

const summary = {
  source: "a",
  target: "b",
  type: "uses",
  label: "Uses",
  lifecycle: { endOfLife: "2001-01-01" },
  records: [
    { source: "a", target: "b", type: "uses", id: "old", lifecycle: { endOfLife: "2001-01-01" } },
    { source: "b", target: "a", type: "uses", id: "current", crudRead: true },
  ],
};

beforeEach(() => {
  Object.assign(flags, { enabled: true, ready: true, error: false });
  vi.mocked(api.get)
    .mockReset()
    .mockResolvedValue({ nodes: [], edges: [summary] });
});

it("reuses the initial graph across notation changes and restores the summary on mapping failure", async () => {
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  expect(api.get).toHaveBeenCalledWith(
    "/reports/dependencies?include_relation_records=true",
    expect.anything(),
  );
  act(() => result.current.archimate?.onNotationChange("archimate"));
  expect(result.current.edges).toEqual(
    summary.records.map((record) => ({ ...record, label: "Uses" })),
  );
  flags.error = true;
  rerender();
  expect(result.current.edges).toEqual([summary]);
  expect(result.current.archimate?.error).toBe(true);
  expect(api.get).toHaveBeenCalledTimes(1);
});

it("waits for the module flag and requests the ordinary graph when disabled", async () => {
  flags.ready = false;
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  expect(api.get).not.toHaveBeenCalled();
  flags.enabled = false;
  flags.ready = true;
  rerender();
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  expect(api.get).toHaveBeenCalledWith("/reports/dependencies", expect.anything());
  expect(result.current.archimate).toBeUndefined();
});

it("clears the previous reader's graph when the signed-in account changes", async () => {
  const { result, rerender } = renderHook(({ viewer }) => useLdvGraph(viewer, true), {
    initialProps: { viewer: "first" },
  });
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  vi.mocked(api.get).mockResolvedValueOnce({ nodes: [], edges: [] });
  rerender({ viewer: "second" });
  expect(result.current.edges).toEqual([]);
  await waitFor(() => expect(result.current.loading).toBe(false));
  expect(result.current.edges).toEqual([]);
  expect(api.get).toHaveBeenCalledTimes(2);
});
