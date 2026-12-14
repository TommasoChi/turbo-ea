import { afterEach, describe, expect, it, vi } from "vitest";

import { canCreateViewer, isDisposableTarget } from "./disposable-target";

const project = "tea-e2e-feat-guard-1234abcd";
const stack = {
  E2E_PROJECT: project,
  E2E_BASE_URL: `http://${project}:8080`,
  E2E_HOST_PORT: "19000",
  E2E_PML_DISPOSABLE: "1",
  CI: "1",
};

describe("isolated browser target", () => {
  it.each([isDisposableTarget, canCreateViewer])(
    "accepts the branch network and GitHub Actions only",
    (check) => {
      expect(check(stack)).toEqual({ ok: true, reason: "" });
      expect(check({ CI: "true", GITHUB_ACTIONS: "true" }).ok).toBe(true);
      expect(check({ CI: "1", GITHUB_ACTIONS: "true" }).ok).toBe(true);
      expect(check({ CI: "1" }).ok).toBe(false);
      expect(check({ E2E_PML_DISPOSABLE: "1" }).ok).toBe(false);
      expect(check({})).toMatchObject({ ok: false });
    },
  );

  it.each([
    "http://localhost:8920",
    "http://localhost:19000",
    "http://host.docker.internal:19000",
    "http://127.0.0.1:19000",
    "http://evil.example:19000",
    "not a URL",
    "",
    `https://${project}:8080`,
    `http://${project}:8000`,
    `http://tea-e2e-other-1234abcd:8080`,
    `http://user:pw@${project}:8080`,
    `http://${project}:8080/api`,
    `http://${project}:8080/?next=bad`,
    `http://${project}:8080/#bad`,
  ])("refuses %s even with CI and the disposable flag", (url) => {
    const result = isDisposableTarget({ ...stack, E2E_BASE_URL: url });
    expect(result.ok).toBe(false);
    expect(result.reason).not.toBe("");
  });

  it.each(["", "18999", "19500", "8920", "5440", "70000", "abc"])(
    "refuses an invalid HTTP port %s",
    (port) => {
      expect(isDisposableTarget({ ...stack, E2E_HOST_PORT: port }).ok).toBe(false);
    },
  );

  it.each(["19000", "19499"])("accepts both HTTP range boundaries %s", (port) => {
    expect(isDisposableTarget({ ...stack, E2E_HOST_PORT: port }).ok).toBe(true);
  });

  it.each([
    "tea-e2e",
    "tea-e2e-other",
    "other-1234abcd",
    "tea-e2e-Upper-1234abcd",
    "tea-e2e--1234abcd",
    "tea-e2e-x-zzzzzzzz",
  ])("refuses an invalid project %s", (name) => {
    expect(
      isDisposableTarget({ ...stack, E2E_PROJECT: name, E2E_BASE_URL: `http://${name}:8080` }).ok,
    ).toBe(false);
  });

  it.each(["E2E_BASE_URL", "E2E_PROJECT", "E2E_HOST_PORT", "E2E_PML_DISPOSABLE"])(
    "requires %s for the local runner",
    (key) => {
      expect(isDisposableTarget({ ...stack, [key]: undefined }).ok).toBe(false);
    },
  );

  it.each(["E2E_BASE_URL", "E2E_PROJECT", "E2E_HOST_PORT", "E2E_PML_DISPOSABLE"])(
    "rejects an inherited %s even in GitHub Actions",
    (key) => {
      expect(isDisposableTarget({ CI: "true", GITHUB_ACTIONS: "true", [key]: "" }).ok).toBe(false);
    },
  );
});

const registered = vi.hoisted(() => [] as Array<(args: { request: unknown }) => Promise<void>>);
vi.mock("@playwright/test", () => ({
  defineConfig: (config: unknown) => config,
  devices: { "Desktop Chrome": {} },
  test: Object.assign(
    (_name: string, callback: (args: { request: unknown }) => Promise<void>) =>
      registered.push(callback),
    { skip: vi.fn() },
  ),
  expect,
}));
vi.mock("../e2e/fixtures", () => ({
  ADMIN: { email: "admin@demo.example", password: "demo" },
  VIEWER: { email: "viewer@demo.example", password: "demo" },
  STORAGE_STATE: "admin.json",
  VIEWER_STORAGE_STATE: "viewer.json",
}));

function setEnv(env: Record<string, string>) {
  for (const key of [
    "CI",
    "GITHUB_ACTIONS",
    "E2E_BASE_URL",
    "E2E_PROJECT",
    "E2E_HOST_PORT",
    "E2E_PML_DISPOSABLE",
  ])
    vi.stubEnv(key, env[key]);
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
  registered.length = 0;
});

describe("validation before setup or requests", () => {
  it("rejects unsafe configuration before registering authentication", async () => {
    setEnv({ ...stack, E2E_BASE_URL: "http://localhost:8920", GITHUB_ACTIONS: "true" });
    await expect(import("../playwright.config")).rejects.toThrow(/isolated/i);
    await expect(import("../e2e/auth.setup")).rejects.toThrow(/isolated/i);
    expect(registered).toHaveLength(0);
  });

  it("configures the branch runner without a local web server", async () => {
    setEnv(stack);
    const { default: config } = await import("../playwright.config");
    expect(config.use?.baseURL).toBe(stack.E2E_BASE_URL);
    expect(config.webServer).toBeUndefined();
  });

  it("configures a fresh preview server in GitHub Actions", async () => {
    setEnv({ CI: "true", GITHUB_ACTIONS: "true" });
    const { default: config } = await import("../playwright.config");
    expect(config.use?.baseURL).toBe("http://localhost:4173");
    expect(config.webServer).toMatchObject({ reuseExistingServer: false });
  });

  it("authenticates only after validation and refuses API redirects", async () => {
    setEnv(stack);
    await import("../e2e/auth.setup");
    const request = {
      post: vi
        .fn()
        .mockResolvedValue({ ok: () => true, status: () => 200, text: async () => "ok" }),
      storageState: vi.fn().mockResolvedValue(undefined),
    };
    for (const callback of registered) await callback({ request });
    expect(request.post).toHaveBeenCalledTimes(3);
    expect(request.post.mock.calls.every(([, options]) => options.maxRedirects === 0)).toBe(true);
    expect(request.storageState).toHaveBeenCalledTimes(2);
  });
});
