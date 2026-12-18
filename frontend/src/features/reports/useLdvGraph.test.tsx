import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, Suspense, useState, type ReactNode } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { buildLdvFlow, relationValueSuffix, type GNode, type LdvEdgeData } from "./layeredDependencyLayout";
import { decorateArchimateEdges, ldvEdgeTitle } from "./ldvArchimateEdges";
import { CARD_TYPES } from "@/test/fixtures/metamodel";
import type { User, RelationType } from "@/types";
import type { LdvNotation } from "@/types";
import { useLdvGraph } from "./useLdvGraph";

const authState = vi.hoisted(() => ({ user: { id: "viewer", role: "admin", permissions: { "*": true } } as User }));
vi.mock("@/hooks/AuthContext", () => ({ useAuthContext: () => ({ user: authState.user }) }));

const flags = vi.hoisted(() => ({ enabled: true, ready: true, error: false }));
const meta = vi.hoisted(() => ({ loading: false, error: false, invalidateCache: vi.fn(async () => {}) }));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: () => meta }));
vi.mock("@/hooks/useArchimateEnabled", () => ({
  useArchimateEnabled: () => ({ archimateEnabled: flags.enabled, archimateLoaded: flags.ready }),
}));
vi.mock("@/hooks/useArchimateLdvScopes", () => ({
  useArchimateLdvScopes: (enabled: boolean) => ({ scopes: [], loading: false, error: enabled && flags.error, retry: vi.fn() }),
}));
vi.mock("./ldvDisplaySettings", () => ({
  useLdvNotation: () => useState<LdvNotation>("standard"),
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
    { source: "a", target: "b", type: "uses", id: "old", description: "Original row", attributes: { flowDirection: "reverse", critical: true }, lifecycle: { endOfLife: "2001-01-01" } },
    { source: "b", target: "a", type: "uses", id: "current", description: "Opposite row", attributes: { flowDirection: "forward", critical: false }, crudRead: true },
  ],
};

beforeEach(() => {
  authState.user = { id: "viewer", role: "admin", permissions: { "*": true } } as User;
  meta.error = false;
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
  act(() => result.current.archimate?.onNotationChange("archimate-3.2"));
  expect(result.current.edges).toEqual(
    summary.records.map((record) => ({ ...record, label: "Uses" })),
  );
  flags.error = true;
  rerender();
  expect(result.current.edges).toEqual([summary]);
  expect(result.current.archimate?.error).toBe(true);
  expect(result.current.archimate?.notation).toBe("archimate-3.2");
  act(() => result.current.archimate?.onNotationChange("standard"));
  expect(result.current.archimate?.notation).toBe("standard");
  expect(api.get).toHaveBeenCalledTimes(1);
});

it("waits for the module flag and keeps 4.0 records and suppresses native choices when disabled", async () => {
  flags.ready = false;
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  expect(api.get).not.toHaveBeenCalled();
  flags.enabled = false;
  flags.ready = true;
  rerender();
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  expect(api.get).toHaveBeenCalledWith("/reports/dependencies?include_relation_records=true", expect.anything());
  expect(result.current.archimate.nativeEnabled).toBe(false);
  act(() => result.current.archimate.onNotationChange("archimate-3.2"));
  expect(result.current.archimate.effectiveNotation).toBe("standard");
  act(() => result.current.archimate.onNotationChange("archimate-4.0"));
  expect(result.current.edges.map(row => row.id)).toEqual(["old", "current"]);
  expect(api.get).toHaveBeenCalledTimes(1);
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

it("never tags a pending previous reader response as the next reader during a suspended render", async () => {
  let finish!: (value: unknown) => void;
  const blocked = new Promise<void>(() => {});
  vi.mocked(api.get).mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
  const snapshots: ReturnType<typeof useLdvGraph>[] = [];
  const hook = renderHook(({ viewer, suspend }) => {
    const graph = useLdvGraph(viewer, true);
    snapshots.push(graph);
    if (suspend) throw blocked;
    return graph;
  }, {
    initialProps: { viewer: "first", suspend: false },
    wrapper: ({ children }: { children: ReactNode }) => createElement(Suspense, { fallback: null }, children),
  });
  hook.rerender({ viewer: "second", suspend: true });
  expect(api.get).toHaveBeenCalledTimes(1);
  await act(async () => finish({ nodes: [{ id: "private-first" }], edges: [summary] }));
  expect(snapshots.at(-1)?.nodes).toEqual([]);
});

it.each([true, false])("keeps opposite rows' descriptions and presentation attributes with native mapping %s", async (native) => {
  const { result } = renderHook(() => useLdvGraph("viewer", true));
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  act(() => result.current.archimate?.onNotationChange("archimate-3.2"));
  const nodes: GNode[] = [
    { id: "a", type: "Application", name: "A" },
    { id: "b", type: "Application", name: "B" },
  ];
  const rt = { key: "uses", archimate_type: "Serving", attributes_schema: [
    { key: "critical", label: "Critical", type: "boolean" },
  ] } as RelationType;
  const relTypes = new Map([[rt.key, rt]]);
  const flow = buildLdvFlow(nodes, result.current.edges, CARD_TYPES,
    (edge) => relationValueSuffix(edge, relTypes, (option) => option.label ?? option.key));
  const edges = decorateArchimateEdges(flow.edges, [rt], { notation: "archimate-3.2", elements: native
    ? new Map([["a", "ApplicationComponent"], ["b", "ApplicationComponent"]]) : new Map() });
  expect(edges).toHaveLength(2);
  for (const [index, edge] of edges.entries()) {
    const record = summary.records[index];
    const data = edge.data as LdvEdgeData;
    expect(edge.id).toBe(record.id);
    expect(ldvEdgeTitle(data)).toContain(record.description);
    expect(data.flowDirection).toBe(record.attributes.flowDirection);
    expect(data.archimate?.verb ?? data.relLabel).toBe(index === 0 ? "Uses [Critical]" : "Uses");
    expect(data.archimateReason).toBe(native ? undefined : "unresolved_endpoint");
  }
});

it.each([
  { role: "viewer" },
  { impersonated_role: "viewer" },
  { permissions: { "reports.dependencies": true } },
  { type_permissions: { Application: { "inventory.view": false } } },
])("clears and refetches the same account graph when its read scope changes: %j", async (patch) => {
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  authState.user = { ...authState.user, ...patch };
  vi.mocked(api.get).mockResolvedValue({ nodes: [], edges: [] });
  rerender();
  expect(result.current.edges).toEqual([]);
  await waitFor(() => expect(result.current.loading).toBe(false));
  expect(result.current.edges).toEqual([]);
  expect(api.get).toHaveBeenCalledTimes(2);
});

it("discards a pending graph from before a same-account role downgrade", async () => {
  let finishManager!: (value: unknown) => void;
  let finishViewer!: (value: unknown) => void;
  vi.mocked(api.get)
    .mockImplementationOnce(() => new Promise((resolve) => { finishManager = resolve; }))
    .mockImplementationOnce(() => new Promise((resolve) => { finishViewer = resolve; }));
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  authState.user = { ...authState.user, impersonated_role: "viewer", permissions: { "reports.dependencies": true } };
  rerender();
  expect(api.get).toHaveBeenCalledTimes(2);
  await act(async () => finishManager({ nodes: [{ id: "manager-only" }], edges: [summary] }));
  expect(result.current.nodes).toEqual([]);
  expect(result.current.edges).toEqual([]);
  expect(result.current.loading).toBe(true);
  await act(async () => finishViewer({ nodes: [], edges: [] }));
  expect(result.current.nodes).toEqual([]);
  expect(result.current.loading).toBe(false);
});

it("falls back on 4.0 discovery failure, retries and restores the preference on the same graph", async () => {
  meta.error = true;
  const { result, rerender } = renderHook(() => useLdvGraph("viewer", true));
  await waitFor(() => expect(result.current.edges).toEqual([summary]));
  act(() => result.current.archimate.onNotationChange("archimate-4.0"));
  expect(result.current.archimate).toMatchObject({ error: true, notation: "archimate-4.0", effectiveNotation: "standard" });
  expect(result.current.edges).toEqual([summary]);
  await act(async () => result.current.archimate.onRetry());
  expect(meta.invalidateCache).toHaveBeenCalledTimes(1);
  meta.error = false;
  rerender();
  expect(result.current.archimate.effectiveNotation).toBe("archimate-4.0");
  expect(result.current.edges).toHaveLength(2);
  expect(api.get).toHaveBeenCalledTimes(1);
});
