import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import {
  invalidateEnterpriseObjectRegistry,
  loadEnterpriseObjectRegistry,
} from "@/api/enterpriseObjects";
import { authReadScope } from "@/lib/authReadScope";
import { AuthProvider } from "@/hooks/AuthContext";
import { makeUser } from "@/test/render";
import type { EnterpriseObject } from "@/types";
import { useEnterpriseObjectRegistry } from "./useEnterpriseObjectRegistry";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));
const user = makeUser();
const wrapper = ({ children }: { children: React.ReactNode }) => (
  <AuthProvider user={user} refreshUser={async () => {}}>
    {children}
  </AuthProvider>
);
const old = [{ key: "Node" }] as EnterpriseObject[];
const fresh = [{ key: "Device" }] as EnterpriseObject[];
describe("useEnterpriseObjectRegistry", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset();
    invalidateEnterpriseObjectRegistry();
  });
  it("updates an already mounted consumer when a second consumer refreshes before A finishes", async () => {
    let finishA!: (value: EnterpriseObject[]) => void;
    let finishB!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get)
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishA = resolve;
          }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishB = resolve;
          }),
      );
    const first = renderHook(() => useEnterpriseObjectRegistry(), { wrapper });
    const oldPromise = loadEnterpriseObjectRegistry(authReadScope(user));
    const second = renderHook(({ enabled }) => useEnterpriseObjectRegistry(enabled), {
      wrapper,
      initialProps: { enabled: false },
    });
    second.rerender({ enabled: true });
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    await act(async () => finishB(fresh));
    await waitFor(() => expect(first.result.current.objects).toEqual(fresh));
    await act(async () => finishA(old));
    expect(first.result.current.objects).toEqual(fresh);
    expect(second.result.current.objects).toEqual(fresh);
    expect(await loadEnterpriseObjectRegistry(authReadScope(user))).toEqual(fresh);
    expect(await oldPromise).toEqual(fresh);
    expect(api.get).toHaveBeenCalledTimes(2);
  });
  it("keeps fresh B displayed and cached when A resolves after explicit re-entry", async () => {
    let finishA!: (value: EnterpriseObject[]) => void;
    let finishB!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get)
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishA = resolve;
          }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishB = resolve;
          }),
      );
    const hook = renderHook(({ enabled }) => useEnterpriseObjectRegistry(enabled), {
      wrapper,
      initialProps: { enabled: true },
    });
    hook.rerender({ enabled: false });
    expect(hook.result.current.objects).toEqual([]);
    hook.rerender({ enabled: true });
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    await act(async () => finishB(fresh));
    expect(hook.result.current.objects).toEqual(fresh);
    await act(async () => finishA(old));
    expect(hook.result.current.objects).toEqual(fresh);
    expect(await loadEnterpriseObjectRegistry(authReadScope(user))).toEqual(fresh);
  });
});
