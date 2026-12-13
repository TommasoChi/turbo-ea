import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";

vi.mock("@/api/client", async () => ({
  ApiError: (await vi.importActual<typeof import("@/api/client")>("@/api/client")).ApiError,
  // `api` is consumed by loadUiExtensions(), which useAuth fires and forgets
  // after login; without this export the extension host's property access
  // rejects as an unhandled error and fails the whole vitest run.
  api: { get: vi.fn().mockResolvedValue([]), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  auth: {
    login: vi.fn(),
    register: vi.fn(),
    me: vi.fn(),
    refresh: vi.fn(),
    logout: vi.fn(),
    ssoCallback: vi.fn(),
    setPassword: vi.fn(),
  },
  setToken: vi.fn(),
  clearToken: vi.fn(),
  hasToken: vi.fn(),
  setAuthenticated: vi.fn(),
}));

import { ApiError, api, auth, setToken, clearToken, setAuthenticated } from "@/api/client";
import i18n from "@/i18n";
import { registerExtension, getRegisteredExtensions } from "@/lib/extensionHost";
import { cachedUserOptions, fetchUserOptions } from "@/components/UserMultiSelect";
import { useAuth } from "./useAuth";

beforeEach(() => {
  vi.clearAllMocks();
  // By default, auth.me rejects (no valid cookie)
  vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));
});

describe("useAuth", () => {
  it.each(["network", "503"])("keeps the identical pending Apply through an auth.me %s outage and same-identity return", async failure => {
    const user = { id: "u1", display_name: "Alice", email: "a@b.com", role: "admin", permissions: { "relations.manage": true } };
    vi.mocked(auth.me).mockResolvedValue(user);
    const first = renderHook(() => useAuth());
    await waitFor(() => expect(first.result.current.loading).toBe(false));
    const key = "archimate-sync-pending:actor-role-d1";
    const body = JSON.stringify({ submission_uuid: "11111111-1111-4111-8111-111111111111", body: { expected_digest: "a".repeat(64), snapshot_xml: "saved", choices: [] } });
    sessionStorage.setItem(key, body);
    first.unmount();
    vi.mocked(auth.me).mockRejectedValueOnce(failure === "network" ? new Error("offline") : new ApiError("unavailable", 503, null));
    const second = renderHook(() => useAuth());
    await waitFor(() => expect(second.result.current.loading).toBe(false));
    expect(second.result.current.user).toBeNull();
    expect(setAuthenticated).toHaveBeenLastCalledWith(false);
    expect(sessionStorage.getItem(key)).toBe(body);
    await act(() => second.result.current.refreshUser());
    expect(second.result.current.user?.id).toBe("u1");
    expect(sessionStorage.getItem(key)).toBe(body);
  });
  it.each(["network", "503"])("keeps pending Apply after periodic refresh %s and verifies identity before reentry", async failure => {
    const user = { id: "u1", display_name: "Alice", email: "a@b.com", role: "admin" };
    vi.mocked(auth.me).mockResolvedValue(user);
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    vi.useFakeTimers();
    try {
      await act(() => result.current.refreshUser());
      sessionStorage.setItem("archimate-sync-pending:refresh", "identical UUID and body");
      vi.mocked(auth.refresh).mockRejectedValueOnce(failure === "network" ? new Error("offline") : new ApiError("unavailable", 503, null));
      await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
      expect(result.current.user).toBeNull();
      expect(setAuthenticated).toHaveBeenLastCalledWith(false);
      expect(sessionStorage.getItem("archimate-sync-pending:refresh")).toBe("identical UUID and body");
      await act(() => result.current.refreshUser());
      expect(result.current.user?.id).toBe("u1");
      expect(sessionStorage.getItem("archimate-sync-pending:refresh")).toBe("identical UUID and body");
    } finally { vi.useRealTimers(); }
  });
  it("clears the pending Apply on a definitive auth.me 401", async () => {
    vi.mocked(auth.me).mockResolvedValue({ id: "u1", display_name: "Alice", email: "a@b.com", role: "admin" });
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    sessionStorage.setItem("archimate-sync-pending:denied", "old UUID and body");
    vi.mocked(auth.me).mockRejectedValueOnce(new ApiError("unauthorized", 401, null));
    await act(() => result.current.refreshUser());
    expect(result.current.user).toBeNull();
    expect(sessionStorage.getItem("archimate-sync-pending:denied")).toBeNull();
  });
  it.each(["actor", "role", "permissions"])("clears a retained attempt when a different %s is confirmed after an outage", async change => {
    const user = { id: "u1", display_name: "Alice", email: "a@b.com", role: "admin", permissions: { "relations.manage": true } };
    vi.mocked(auth.me).mockResolvedValue(user);
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    sessionStorage.setItem("archimate-sync-pending:old-context", "old UUID and body");
    vi.mocked(auth.me).mockRejectedValueOnce(new ApiError("unavailable", 503, null));
    await act(() => result.current.refreshUser());
    expect(result.current.user).toBeNull();
    expect(sessionStorage.getItem("archimate-sync-pending:old-context")).toBe("old UUID and body");
    const next = { actor: { ...user, id: "u2" }, role: { ...user, impersonated_role: "viewer" }, permissions: { ...user, permissions: { "relations.manage": false } } }[change];
    vi.mocked(auth.me).mockResolvedValue(next!);
    await act(() => result.current.refreshUser());
    expect(sessionStorage.getItem("archimate-sync-pending:old-context")).toBeNull();
  });

  it.each(["actor", "role", "permissions"])("clears queued native Apply attempts on %s changes even with no editor mounted", async change => {
    const user = { id: "u1", display_name: "Alice", email: "a@b.com", role: "admin", permissions: { "relations.manage": true } };
    vi.mocked(auth.me).mockResolvedValue(user);
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    const key = "archimate-sync-pending:old-admin-d1";
    sessionStorage.setItem(key, "pending body");
    const next = { actor: { ...user, id: "u2" }, role: { ...user, impersonated_role: "viewer" }, permissions: { ...user, permissions: { "relations.manage": false } } }[change];
    vi.mocked(auth.me).mockResolvedValue(next!);
    await act(() => result.current.refreshUser());
    expect(sessionStorage.getItem(key)).toBeNull();
    vi.mocked(auth.me).mockResolvedValue(user);
    await act(() => result.current.refreshUser());
    expect(sessionStorage.getItem(key)).toBeNull();
  });
  it("preserves queued native attempts through a same-identity page reload", async () => {
    vi.mocked(auth.me).mockResolvedValue({ id: "u1", display_name: "Alice", email: "a@b.com", role: "admin" });
    const first = renderHook(() => useAuth());
    await waitFor(() => expect(first.result.current.loading).toBe(false));
    sessionStorage.setItem("archimate-sync-pending:same-actor-d1", "pending body");
    first.unmount();
    const second = renderHook(() => useAuth());
    await waitFor(() => expect(second.result.current.loading).toBe(false));
    expect(sessionStorage.getItem("archimate-sync-pending:same-actor-d1")).toBe("pending body");
  });
  it("clears native queued attempts when the periodic refresh expires", async () => {
    vi.mocked(auth.me).mockResolvedValue({ id: "u1", display_name: "Alice", email: "a@b.com", role: "admin" });
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    sessionStorage.setItem("archimate-sync-pending:expired", "pending body");
    vi.mocked(auth.refresh).mockRejectedValue(new ApiError("expired", 401, null));
    vi.useFakeTimers();
    // Restart the timer under the simulated clock.
    await act(() => result.current.refreshUser());
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(result.current.user).toBeNull();
    expect(sessionStorage.getItem("archimate-sync-pending:expired")).toBeNull();
    vi.useRealTimers();
  });
  it("initial state has null user when cookie is missing", async () => {
    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.user).toBeNull();
  });

  it("loads user on mount when cookie is present", async () => {
    vi.mocked(auth.me).mockResolvedValueOnce({
      id: "u1",
      email: "a@b.com",
      display_name: "Alice",
      role: "admin",
    });

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(auth.me).toHaveBeenCalled();
    expect(setAuthenticated).toHaveBeenCalledWith(true);
    expect(result.current.user).toEqual(
      expect.objectContaining({ id: "u1", email: "a@b.com" }),
    );
  });

  it("login stores token and fetches user", async () => {
    vi.mocked(auth.login).mockResolvedValueOnce({
      access_token: "jwt-new",
    });
    vi.mocked(auth.me).mockResolvedValue({
      id: "u2",
      email: "b@c.com",
      display_name: "Bob",
      role: "member",
    });

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    await act(async () => {
      await result.current.login("b@c.com", "pass123");
    });

    expect(auth.login).toHaveBeenCalledWith("b@c.com", "pass123");
    expect(setToken).toHaveBeenCalledWith("jwt-new");
  });

  it("logout clears auth state and calls backend", async () => {
    sessionStorage.setItem("archimate-sync-pending:actor-role-diagram", "protected body");
    vi.mocked(auth.me).mockResolvedValueOnce({
      id: "u1",
      email: "a@b.com",
      display_name: "Alice",
      role: "admin",
    });
    vi.mocked(auth.logout).mockResolvedValueOnce({ ok: true });

    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.user).not.toBeNull();
    });

    // Simulate the previous user's extension having registered a plugin.
    registerExtension("prev-user-ext", { key: "prev-user-ext", sdkVersion: "1.3" });
    expect(getRegisteredExtensions()).toHaveLength(1);

    await act(async () => {
      await result.current.logout();
    });

    expect(auth.logout).toHaveBeenCalled();
    expect(sessionStorage.getItem("archimate-sync-pending:actor-role-diagram")).toBeNull();
    expect(clearToken).toHaveBeenCalled();
    expect(result.current.user).toBeNull();
    // The extension host is reset so the next login re-loads its own bundles.
    expect(getRegisteredExtensions()).toHaveLength(0);
  });

  it("clears auth state when loadUser fails", async () => {
    const { result } = renderHook(() => useAuth());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(setAuthenticated).toHaveBeenCalledWith(false);
    expect(result.current.user).toBeNull();
  });
});

describe("useAuth — SSO landing support", () => {
  const USER = {
    id: "1",
    email: "sso@example.com",
    display_name: "SSO User",
    role: "member",
    permissions: { "ppm.view": true },
  };

  it("resolves ssoCallback with the signed-in user, so the caller can check permissions", async () => {
    vi.mocked(auth.ssoCallback).mockResolvedValue({ access_token: "tok" });
    vi.mocked(auth.me).mockResolvedValue(USER);

    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));

    let signedIn: unknown;
    await act(async () => {
      signedIn = await result.current.ssoCallback("code", "https://app/auth/callback");
    });

    expect(signedIn).toMatchObject({ id: "1", permissions: { "ppm.view": true } });
  });

  it("resolves ssoCallback with null when the profile fetch fails", async () => {
    vi.mocked(auth.ssoCallback).mockResolvedValue({ access_token: "tok" });
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));

    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));

    let signedIn: unknown = "unset";
    await act(async () => {
      signedIn = await result.current.ssoCallback("code", "https://app/auth/callback");
    });

    expect(signedIn).toBeNull();
  });

  it("drops the cached user list on logout, so the next user refetches their own e-mail view", async () => {
    vi.mocked(auth.me).mockResolvedValue(USER);
    vi.mocked(api.get).mockResolvedValue([]);
    await fetchUserOptions();
    expect(cachedUserOptions()).not.toBeNull();

    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => {
      await result.current.logout();
    });

    expect(cachedUserOptions()).toBeNull();
  });

  it("drops the cached user list when another user signs in after the session expired", async () => {
    vi.mocked(auth.me).mockResolvedValue(USER);
    vi.mocked(api.get).mockResolvedValue([]);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const { result } = renderHook(() => useAuth());
      await waitFor(() => expect(result.current.user).not.toBeNull());
      await fetchUserOptions();
      expect(cachedUserOptions()).not.toBeNull();

      // The 10-minute refresh fails: the session is gone, the cache is not.
      vi.mocked(auth.refresh).mockRejectedValueOnce(new Error("expired"));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10 * 60 * 1000);
      });
      await waitFor(() => expect(result.current.user).toBeNull());

      vi.mocked(auth.login).mockResolvedValueOnce({ access_token: "t" } as never);
      await act(async () => {
        await result.current.login("b@x.com", "pw");
      });

      expect(cachedUserOptions()).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("drops any remembered deep link on logout", async () => {
    vi.mocked(auth.me).mockResolvedValue(USER);
    sessionStorage.setItem("turboea_sso_return_path", "/ppm");

    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));

    await act(async () => {
      await result.current.logout();
    });

    expect(sessionStorage.getItem("turboea_sso_return_path")).toBeNull();
  });
});

describe("useAuth — interface language", () => {
  const USER = { id: "1", email: "u@example.com", display_name: "U", role: "member" };
  const THAI_SAVE = "บันทึก";

  afterEach(async () => {
    vi.mocked(api.get).mockImplementation(async () => []);
    await i18n.changeLanguage("en");
  });

  it("switches to a built-in language without loading anything", async () => {
    vi.mocked(auth.me).mockResolvedValue({ ...USER, locale: "de" });
    const { result } = renderHook(() => useAuth());
    await waitFor(() => expect(result.current.loading).toBe(false));
    await waitFor(() => expect(i18n.language).toBe("de"));
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/^\/custom-locales\//));
  });

  it("loads the user's custom language before switching to it", async () => {
    vi.mocked(api.get).mockImplementation(async (path: string) =>
      path === "/custom-locales/th/bundle"
        ? {
            code: "th",
            name: "ไทย",
            rtl: false,
            hash: "t",
            resources: { common: { "actions.save": THAI_SAVE } },
          }
        : [],
    );
    vi.mocked(auth.me).mockResolvedValue({ ...USER, locale: "th" });
    renderHook(() => useAuth());
    await waitFor(() => expect(i18n.language).toBe("th"));
    expect(api.get).toHaveBeenCalledWith("/custom-locales/th/bundle");
    expect(i18n.t("actions.save")).toBe(THAI_SAVE);
  });

  it("falls back to English when the custom language cannot be loaded", async () => {
    await i18n.changeLanguage("de");
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path.startsWith("/custom-locales/")) throw new Error("gone");
      return [];
    });
    vi.mocked(auth.me).mockResolvedValue({ ...USER, locale: "xq" });
    renderHook(() => useAuth());
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/custom-locales/xq/bundle"));
    await waitFor(() => expect(i18n.language).toBe("en"));
  });

  it("uses English for a user without a language", async () => {
    await i18n.changeLanguage("de");
    vi.mocked(auth.me).mockResolvedValue({ ...USER });
    renderHook(() => useAuth());
    await waitFor(() => expect(i18n.language).toBe("en"));
  });
});
