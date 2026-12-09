import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { loadArchimateLdvScopes } from "@/api/enterpriseObjects";
import { authReadScope } from "@/lib/authReadScope";
import type { User } from "@/types";
import { useAuthContext } from "./AuthContext";
import { invalidateArchimateLdvScopes, useArchimateLdvScopes } from "./useArchimateLdvScopes";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));
vi.mock("./AuthContext", () => ({ useAuthContext: vi.fn() }));
const scope = {
  card_type_key: "Application",
  card_subtype_key: null,
  candidates: [{ mapping_id: "m1", element_type: "ApplicationComponent" }],
  default_mapping_id: null,
};

describe("useArchimateLdvScopes", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    invalidateArchimateLdvScopes();
    vi.mocked(useAuthContext).mockReturnValue({
      user: { id: "reader" } as User,
      refreshUser: vi.fn(),
    });
    vi.mocked(api.get).mockResolvedValue([scope]);
  });
  it("shares the bulk read and caches its result across consumers", async () => {
    const first = renderHook(() => useArchimateLdvScopes());
    const second = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(first.result.current.scopes).toEqual([scope]));
    expect(second.result.current.scopes).toEqual([scope]);
    expect(api.get).toHaveBeenCalledTimes(1);
    expect(api.get).toHaveBeenCalledWith("/metamodel/archimate-ldv/scopes");
  });
  it("revalidates on a later view entry but reuses data for toggles and rerenders", async () => {
    const first = renderHook(({ enabled }) => useArchimateLdvScopes(enabled), { initialProps: { enabled: true } });
    await waitFor(() => expect(first.result.current.scopes).toEqual([scope]));
    first.rerender({ enabled: false });
    first.rerender({ enabled: true });
    await waitFor(() => expect(first.result.current.scopes).toEqual([scope]));
    expect(api.get).toHaveBeenCalledTimes(1);
    first.unmount();
    vi.mocked(api.get).mockResolvedValue([]);
    const next = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(next.result.current.loading).toBe(false));
    expect(next.result.current.scopes).toEqual([]);
    expect(api.get).toHaveBeenCalledTimes(2);
  });
  it("revalidates a newly entered view even while another consumer remains mounted", async () => {
    const first = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(first.result.current.scopes).toEqual([scope]));
    vi.mocked(api.get).mockResolvedValue([]);
    const next = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(next.result.current.loading).toBe(false));
    expect(next.result.current.scopes).toEqual([]);
    expect(api.get).toHaveBeenCalledTimes(2);
  });
  it("does not fetch while disabled and retries a failed bulk read", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("offline"));
    const hook = renderHook(({ enabled }) => useArchimateLdvScopes(enabled), {
      initialProps: { enabled: false },
    });
    expect(api.get).not.toHaveBeenCalled();
    hook.rerender({ enabled: true });
    await waitFor(() => expect(hook.result.current.error).toBe(true));
    act(() => hook.result.current.retry());
    await waitFor(() => expect(hook.result.current.scopes).toEqual([scope]));
    expect(hook.result.current.error).toBe(false);
  });
  it("never exposes the previous user's scopes or late response", async () => {
    let finish!: (value: (typeof scope)[]) => void;
    vi.mocked(api.get).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const hook = renderHook(() => useArchimateLdvScopes());
    vi.mocked(useAuthContext).mockReturnValue({
      user: { id: "other" } as User,
      refreshUser: vi.fn(),
    });
    vi.mocked(api.get).mockResolvedValue([]);
    hook.rerender();
    await waitFor(() => expect(hook.result.current.loading).toBe(false));
    await act(async () => finish([scope]));
    expect(hook.result.current.scopes).toEqual([]);
    expect(api.get).toHaveBeenCalledTimes(2);
  });
  it("invalidates an already mounted consumer after admin changes", async () => {
    const hook = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(hook.result.current.scopes).toEqual([scope]));
    vi.mocked(api.get).mockResolvedValue([]);
    act(() => invalidateArchimateLdvScopes());
    await waitFor(() => expect(hook.result.current.scopes).toEqual([]));
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("hides cached manager defaults and refetches after a same-account downgrade", async () => {
    const manager = { id: "same", role: "admin", permissions: { "*": true } } as User;
    vi.mocked(useAuthContext).mockReturnValue({ user: manager, refreshUser: vi.fn() });
    vi.mocked(api.get).mockResolvedValue([{ ...scope, default_mapping_id: "hidden-default" }]);
    const hook = renderHook(() => useArchimateLdvScopes());
    await waitFor(() => expect(hook.result.current.scopes[0]?.default_mapping_id).toBe("hidden-default"));
    vi.mocked(useAuthContext).mockReturnValue({ user: { ...manager, impersonated_role: "viewer", permissions: { "reports.dependencies": true } }, refreshUser: vi.fn() });
    vi.mocked(api.get).mockResolvedValue([scope]);
    hook.rerender();
    expect(hook.result.current.scopes).toEqual([]);
    await waitFor(() => expect(hook.result.current.scopes).toEqual([scope]));
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("does not reuse or publish a manager request after the same account impersonates a viewer", async () => {
    let finish!: (value: (typeof scope)[]) => void;
    const manager = { id: "same", role: "admin", permissions: { "*": true } } as User;
    vi.mocked(useAuthContext).mockReturnValue({ user: manager, refreshUser: vi.fn() });
    vi.mocked(api.get).mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; })).mockResolvedValue([scope]);
    const hook = renderHook(() => useArchimateLdvScopes());
    const viewer = { ...manager, impersonated_role: "viewer", permissions: { "reports.dependencies": true } };
    vi.mocked(useAuthContext).mockReturnValue({ user: viewer, refreshUser: vi.fn() });
    hook.rerender();
    await waitFor(() => expect(hook.result.current.scopes).toEqual([scope]));
    await act(async () => finish([{ ...scope, default_mapping_id: "hidden-default" }]));
    expect(hook.result.current.scopes).toEqual([scope]);
    expect(await loadArchimateLdvScopes(authReadScope(viewer))).toEqual([scope]);
    expect(api.get).toHaveBeenCalledTimes(2);
  });

});
