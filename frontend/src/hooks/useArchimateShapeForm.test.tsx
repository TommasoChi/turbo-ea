import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import {
  invalidateArchimateLdvScopes,
  invalidateEnterpriseObjectRegistry,
} from "@/api/enterpriseObjects";
import { AuthProvider } from "@/hooks/AuthContext";
import { makeUser } from "@/test/render";
import type { ArchimateLdvScope, EnterpriseObject } from "@/types";
import { useArchimateShapeForm } from "./useArchimateShapeForm";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn() },
}));
const eligibility = vi.hoisted(() => ({ module: true }));
vi.mock("./useArchimateEnabled", () => ({
  useArchimateEnabled: () => ({ archimateEnabled: eligibility.module, archimateLoaded: true }),
}));
const objects = ["Device", "Node", "DataObject"].map((key) => ({
  key,
  name: key,
  is_standard: true,
  is_locked: false,
  is_hidden: false,
})) as EnterpriseObject[];
const parent: ArchimateLdvScope = {
  card_type_key: "ITComponent",
  card_subtype_key: null,
  candidates: [{ mapping_id: "node", element_type: "Node" }],
  default_mapping_id: "node",
};
let scopes: ArchimateLdvScope[];
let user = makeUser();
const wrapper = ({ children }: { children: React.ReactNode }) => (
  <AuthProvider user={user} refreshUser={async () => {}}>
    {children}
  </AuthProvider>
);
describe("useArchimateShapeForm", () => {
  beforeEach(() => {
    user = makeUser();
    eligibility.module = true;
    invalidateEnterpriseObjectRegistry();
    invalidateArchimateLdvScopes();
    scopes = [parent];
    vi.mocked(api.get).mockImplementation((path) =>
      Promise.resolve(path.includes("enterprise-objects") ? objects : scopes),
    );
  });
  it.each([null, "Hardware"])("writes only Draw.io fields with Studio disabled for %s", (subtype) => {
    eligibility.module = false;
    vi.mocked(api.get).mockClear();
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", subtype, true, "device"), { wrapper });
    expect(hook.result.current.drawVisible).toBe(true);
    expect(hook.result.current.visible).toBe(false);
    act(() => hook.result.current.drawChange("node"));
    act(() => hook.result.current.onChange("Device"));
    expect(hook.result.current.drawFields).toEqual({ archimate_element: "node" });
    expect(hook.result.current.mappingFields()).toEqual({ expected_mappings: {
      "4.0": { [subtype === null ? "type" : "subtype:" + subtype]: { archimate_element: "device" } },
    } });
    expect(hook.result.current.choice).toBeUndefined();
    expect(api.get).not.toHaveBeenCalled();
  });
  it.each(["permission", "inactive"])("blocks Draw.io writes without %s", (gate) => {
    eligibility.module = false;
    if (gate === "permission") user = makeUser({ role: "member", permissions: {} });
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, gate !== "inactive", "device"), { wrapper });
    act(() => hook.result.current.drawChange("node"));
    expect(hook.result.current.drawFields).toEqual({});
    expect(hook.result.current.mappingFields()).toEqual({});
  });
  it("keeps both drafts independent of late reads and freezes the original element", async () => {
    let finish!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get).mockImplementation((path) =>
      path.includes("enterprise-objects")
        ? new Promise((resolve) => {
            finish = resolve;
          })
        : Promise.resolve(scopes),
    );
    const hook = renderHook(
      ({ element }) => useArchimateShapeForm("ITComponent", null, true, element),
      { wrapper, initialProps: { element: "device" } },
    );
    act(() => hook.result.current.drawChange("node"));
    const count = vi.mocked(api.get).mock.calls.length;
    expect(hook.result.current.choice).toBeUndefined();
    await act(async () => finish(objects));
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    act(() => hook.result.current.onChange(null));
    hook.rerender({ element: "goal" });
    expect(hook.result.current.drawValue).toBe("node");
    expect(vi.mocked(api.get).mock.calls).toHaveLength(count);
    expect(hook.result.current.mappingFields().expected_mappings).toEqual({
      "3.2": { type: { default_mapping_id: "node" } },
      "4.0": { type: { archimate_element: "device" } },
    });
    act(() => hook.result.current.reset());
    expect(hook.result.current.drawValue).toBe("goal");
    expect(hook.result.current.choice).toBeUndefined();
  });
  it.each(["module", "permission"])(
    "drops hidden drafts immediately after losing %s eligibility",
    async (lost) => {
      const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
      await waitFor(() => expect(hook.result.current.ready).toBe(true));
      act(() => hook.result.current.onChange("Device"));
      expect(hook.result.current.dirty).toBe(true);
      act(() => hook.result.current.drawChange("node"));
      if (lost === "module") eligibility.module = false;
      else user = makeUser({ role: "member", permissions: {} });
      hook.rerender();
      expect(hook.result.current.visible).toBe(false);
      expect(hook.result.current.ready).toBe(false);
      expect(hook.result.current.options).toEqual([]);
      expect(hook.result.current.choice).toBeUndefined();
      expect(hook.result.current.dirty).toBe(false);
      expect(hook.result.current.drawFields).toEqual({});
      if (lost === "permission") expect(hook.result.current.canEdit).toBe(false);
    },
  );
  it("keeps inherited effective shape separate from the null exact comparison and creates an explicit override", async () => {
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", "Hardware", true), {
      wrapper,
    });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.value).toBe("Node");
    expect(hook.result.current.status).toBe("inherited");
    expect(hook.result.current.choice).toBeUndefined();
    act(() => hook.result.current.onChange("Node"));
    expect(hook.result.current.choice).toEqual({
      archimate_version: "3.2",
      subtype_key: "Hardware",
      element_key: "Node",
      expected_default_mapping_id: null,
    });
  });
  it("preserves unavailable stored identity on unrelated saves while showing the automatic candidate", async () => {
    scopes = [{ ...parent, default_mapping_id: "unavailable" }];
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.status).toBe("unavailable");
    expect(hook.result.current.effectiveElement).toBe("Node");
    expect(hook.result.current.choice).toBeUndefined();
    act(() => hook.result.current.onChange(null));
    expect(hook.result.current.choice).toEqual({
      archimate_version: "3.2",
      subtype_key: null,
      element_key: null,
      expected_default_mapping_id: "unavailable",
    });
  });
  it("omits an unchanged explicit choice", async () => {
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    act(() => hook.result.current.onChange("Node"));
    expect(hook.result.current.choice).toBeUndefined();
  });
  it("shows the unresolved parent reason when the subtype has no exact scope", async () => {
    scopes = [
      {
        ...parent,
        default_mapping_id: null,
        candidates: [...parent.candidates, { mapping_id: "device", element_type: "Device" }],
      },
    ];
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", "Software", true), {
      wrapper,
    });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.status).toBe("ambiguous");
    expect(hook.result.current.value).toBeNull();
    expect(hook.result.current.choice).toBeUndefined();
  });
  it.each([
    [[], "no_eligible_shape", null],
    [[{ mapping_id: "node", element_type: "Node" }], "automatic", "Node"],
    [
      [
        { mapping_id: "node", element_type: "Node" },
        { mapping_id: "device", element_type: "Device" },
      ],
      "ambiguous",
      null,
    ],
  ] as const)(
    "keeps exact scopes authoritative with %j candidates",
    async (candidates, status, value) => {
      scopes = [
        parent,
        {
          ...parent,
          card_subtype_key: "Hardware",
          candidates: [...candidates],
          default_mapping_id: null,
        },
      ];
      const hook = renderHook(() => useArchimateShapeForm("ITComponent", "Hardware", true), {
        wrapper,
      });
      await waitFor(() => expect(hook.result.current.ready).toBe(true));
      expect(hook.result.current.status).toBe(status);
      expect(hook.result.current.value).toBe(value);
    },
  );
  it("retains the selection after conflict refresh and compares against the fresh exact ID on the next Save", async () => {
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    act(() => hook.result.current.onChange("Device"));
    scopes = [{ ...parent, default_mapping_id: "other-admin" }];
    act(() => hook.result.current.conflict());
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.value).toBe("Device");
    expect(hook.result.current.choice?.expected_default_mapping_id).toBe("other-admin");
    expect(hook.result.current.stale).toBe(true);
  });
  it("discards closed-tier drafts and late registry replies after an identity change", async () => {
    let finish!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get).mockImplementation((path) =>
      path.includes("enterprise-objects")
        ? new Promise((resolve) => {
            finish = resolve;
          })
        : Promise.resolve(scopes),
    );
    const hook = renderHook(({ tier, open }) => useArchimateShapeForm("ITComponent", tier, open), {
      wrapper,
      initialProps: { tier: "Hardware", open: true },
    });
    hook.rerender({ tier: "Hardware", open: false });
    user = makeUser({ impersonated_role: "member", permissions: { "admin.metamodel": true } });
    vi.mocked(api.get).mockImplementation((path) =>
      Promise.resolve(path.includes("enterprise-objects") ? objects.slice(0, 1) : []),
    );
    hook.rerender({ tier: "Software", open: true });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    await act(async () => finish(objects));
    expect(hook.result.current.options.map((option) => option.key)).toEqual(["Device"]);
    expect(hook.result.current.value).toBeNull();
    expect(hook.result.current.choice).toBeUndefined();
    act(() => hook.result.current.onChange("Device"));
    expect(hook.result.current.choice).toEqual({
      archimate_version: "3.2",
      subtype_key: "Software",
      element_key: "Device",
      expected_default_mapping_id: null,
    });
  });
  it("shares bulk registry reads and distinguishes failure from an empty registry", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("offline"));
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
    await waitFor(() => expect(hook.result.current.error).toBe(true));
    expect(hook.result.current.ready).toBe(false);
    act(() => hook.result.current.retry());
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    const before = vi
      .mocked(api.get)
      .mock.calls.filter(([path]) => path.includes("enterprise-objects")).length;
    const second = renderHook(() => useArchimateShapeForm("ITComponent", "Hardware", true), {
      wrapper,
    });
    await waitFor(() => expect(second.result.current.ready).toBe(true));
    expect(
      vi.mocked(api.get).mock.calls.filter(([path]) => path.includes("enterprise-objects")),
    ).toHaveLength(before);
  });
  it("blocks only a dirty shape during read failure and keeps the draft for retry", async () => {
    const hook = renderHook(() => useArchimateShapeForm("ITComponent", null, true), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.blocked).toBe(false);
    act(() => hook.result.current.onChange("Device"));
    vi.mocked(api.get).mockRejectedValue(new Error("offline"));
    act(() => invalidateEnterpriseObjectRegistry());
    await waitFor(() => expect(hook.result.current.error).toBe(true));
    expect(hook.result.current.value).toBe("Device");
    expect(hook.result.current.blocked).toBe(true);
    expect(hook.result.current.options.some((option) => option.key === "Device")).toBe(true);
    expect(hook.result.current.choice).toBeUndefined();
    vi.mocked(api.get).mockImplementation((path) =>
      Promise.resolve(path.includes("enterprise-objects") ? objects : scopes),
    );
    act(() => hook.result.current.retry());
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.choice).toEqual({
      archimate_version: "3.2",
      subtype_key: null,
      element_key: "Device",
      expected_default_mapping_id: "node",
    });
  });
});
