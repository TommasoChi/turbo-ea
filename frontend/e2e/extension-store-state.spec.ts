import { captureProfile } from "./archimate-profile-support";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

// Block the two font stylesheets requested by index.html separately from Store traffic.
const fontStylesheets = new Set([
  "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200",
  "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap",
]);

const extension = {
  key: "e2e-store-state",
  name: "Synthetic Store State",
  description: "Synthetic extension for the installed update state visual check.",
  price: "",
  payment_link: "",
  version: "2.0.0",
  installed_version: "1.0.0",
  update_available: true,
  entitlement_state: "active",
};

for (const viewport of [
  { width: 1600, height: 1000 },
  { width: 390, height: 844 },
]) {
  test.describe(`extension store installed update — ${viewport.width}`, () => {
    test.use({ viewport });

    test("shows the installed version and available update together", async ({ page, baseURL }, testInfo) => {
      if (!baseURL) throw new Error("An isolated app origin is required");
      const origin = new URL(baseURL).origin;
      const unexpected: string[] = [];
      const mockedReads: string[] = [];
      const responses: Record<string, unknown> = {
        "/api/v1/admin/extensions": [{
          key: extension.key,
          name: extension.name,
          version: extension.installed_version,
          status: "loaded",
          enabled: true,
          capabilities: [],
          entitlement: { state: "active" },
        }],
        "/api/v1/admin/extensions/license": {
          licensee: "Synthetic customer",
          customer_id: "synthetic-store-state",
          grace_days: 0,
          entitlements: [{ extension_key: extension.key }],
        },
        "/api/v1/admin/extensions/instance": { instance_id: "synthetic-instance" },
        "/api/v1/admin/extensions/community/catalog": { enabled: false, items: [] },
        "/api/v1/admin/extensions/store/catalog": {
          configured: true,
          reachable: true,
          store_url: `${origin}/synthetic-store`,
          items: [extension],
        },
        "/api/v1/settings/extension-store-status": {
          seeded: false,
          known_count: 1,
          pending_updates: { [extension.key]: extension.version },
          enabled: false,
          last_new: 0,
          last_updates: 0,
          last_notified: 0,
        },
      };
      // Only browser fixture responses enable this catalogue. Store defaults
      // remain off, and no purchase, claim, check or install reaches a server.
      await page.route("**/*", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const storeRequest = url.pathname.startsWith("/api/v1/admin/extensions")
          || url.pathname.startsWith("/api/v1/settings/extension-store-")
          || url.pathname.startsWith("/synthetic-store");
        if (request.method() === "GET" && request.resourceType() === "stylesheet" && fontStylesheets.has(url.href)) {
          await route.abort("blockedbyclient");
        } else if (url.origin !== origin || (storeRequest && request.method() !== "GET")) {
          unexpected.push(`${request.method()} ${url.pathname}`);
          await route.abort();
        } else if (Object.hasOwn(responses, url.pathname)) {
          mockedReads.push(url.pathname);
          await route.fulfill({ json: responses[url.pathname] });
        } else if (storeRequest) {
          unexpected.push(`${request.method()} ${url.pathname}`);
          await route.abort();
        } else {
          await route.continue();
        }
      });
      await page.addInitScript(() => localStorage.setItem("turboea-theme-mode", "light"));
      await gotoApp(page, "/admin/extensions?tab=store");
      await expect(page.getByRole("tab", { name: t("admin:extensions.tabs.store"), exact: true }))
        .toHaveAttribute("aria-selected", "true");
      const tile = page.getByRole("button", {
        name: t("admin:extensions.store.openDetails", { name: extension.name }),
        exact: true,
      });
      const state = tile.getByText(t("admin:extensions.store.installedUpdateChip", {
        version: extension.installed_version,
      }), { exact: true });
      await expect(state).toBeVisible();
      await expect(page.getByRole("button", {
        name: `upgrade ${t("admin:extensions.store.update", { version: extension.version })}`,
        exact: true,
      })).toBeEnabled();
      await tile.focus();
      await expect(tile).toBeFocused();
      await expect(page.getByRole("progressbar")).toHaveCount(0);
      expect(mockedReads).toContain("/api/v1/admin/extensions/store/catalog");
      expect(unexpected).toEqual([]);
      await page.screenshot({
        path: testInfo.outputPath(`store-installed-update-${viewport.width}x${viewport.height}.png`),
        fullPage: true,
      });
    });
  });
}

// Keep the actual disabled-catalogue responses. Only the installed extension
// and its 1.47 browser entry are synthetic, so no bundle needs installing.
for (const mode of ["light", "dark"] as const) {
  test(`disabled channels keep local installs and SDK 1.47 routes usable in ${mode}`, async ({ page, baseURL }, info) => {
    if (!baseURL) throw new Error("An isolated app origin is required");
    const origin = new URL(baseURL).origin;
    const unexpected: string[] = [];
    const key = "local-e2e-legacy";
    const name = "Synthetic portfolio";
    const entry = "/synthetic-legacy.js";
    const path = `/ext/${key}/portfolio`;
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (fontStylesheets.has(url.href)) return route.abort("blockedbyclient");
      if (url.origin !== origin || (url.pathname.startsWith("/api/v1/admin/extensions") && request.method() !== "GET")) {
        unexpected.push(`${request.method()} ${url.pathname}`);
        return route.abort();
      }
      if (url.pathname === "/api/v1/admin/extensions") {
        return route.fulfill({ json: [{
          key, name, version: "1.0.0", origin: "local", enabled: true, status: "loaded",
          capabilities: [], entitlement: { state: "free" },
        }] });
      }
      if (url.pathname === "/api/v1/extensions/ui-manifest") {
        return route.fulfill({ json: [{ key, name, entry }] });
      }
      if (url.pathname === entry) {
        return route.fulfill({ contentType: "text/javascript", body: `
          const { React, useExtensionAuth } = window.TurboEA.sdk;
          function Portfolio() {
            const { actor } = useExtensionAuth();
            return actor && React.createElement("h1", null, "${name}");
          }
          window.TurboEA.register("${key}", {
            key: "${key}", sdkVersion: "1.47",
            routes: [{ id: "portfolio", path: "${path}", navGroup: "app_data",
              label: "${name}", icon: "folder", component: Portfolio }],
          });
        ` });
      }
      return route.continue();
    });

    const store = page.waitForResponse("**/api/v1/admin/extensions/store/catalog");
    const community = page.waitForResponse("**/api/v1/admin/extensions/community/catalog");
    await gotoApp(page, "/admin/extensions?tab=store");
    expect(await (await store).json()).toMatchObject({ configured: false, items: [] });
    expect(await (await community).json()).toMatchObject({ enabled: false, items: [] });
    await expect(page.getByRole("tab", { name: t("admin:extensions.tabs.installed") })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tab", { name: t("admin:extensions.tabs.store"), exact: true })).toHaveCount(0);
    await expect(page.getByRole("region", { name: t("admin:extensions.community.title") })).toHaveCount(0);
    await expect(page.getByText(t("admin:extensions.store.notConfigured"), { exact: true })).toBeVisible();
    const install = page.getByRole("button", { name: t("admin:extensions.store.installFromFile") });
    await expect(install).toBeEnabled();
    const local = page.getByRole("row").filter({ hasText: name }).getByText(t("admin:extensions.origin.local"), { exact: true });
    await expect(local).toBeVisible();
    await captureProfile(page, info, `extensions-off-${mode}`, install);
    await captureProfile(page, info, `extension-origin-${mode}`, local, { reveal: () => local.scrollIntoViewIfNeeded() });

    // Reach the registered 1.47 route through its legacy app_data group.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "menu", exact: true }).click();
    const drawer = page.getByRole("presentation");
    await drawer.getByRole("button", { name: t("nav:architecture") }).click();
    await drawer.getByRole("button", { name: t("nav:app_data") }).click();
    const portfolio = drawer.getByRole("link", { name });
    await expect(portfolio).toHaveAttribute("href", path);
    await portfolio.click({ trial: true });
    await expect(portfolio).toBeInViewport();
    await page.screenshot({ path: info.outputPath(`sdk-legacy-navigation-${mode}-390x844.png`), animations: "disabled" });
    await portfolio.click();
    await expect(page).toHaveURL(path);
    await expect(drawer).toBeHidden();
    await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
    const sdk = await page.evaluate(() => {
      const host = (window as Window & { TurboEA: { sdk: Record<string, unknown> } }).TurboEA.sdk;
      return { version: host.uiSdkVersion, exports: Object.keys(host).filter((key) => host[key] != null) };
    });
    expect(sdk.version).toBe("1.48");
    expect(sdk.exports).toEqual(expect.arrayContaining([
      "DependencyGraph", "DiagramViewer", "ProcessDetailSidePanel", "ProcessFlowPreview",
      "useExtensionAuth", "loadHtmlToImage", "loadBpmnViewer", "loadDocx",
      "FieldValue", "FieldEditor", "isWriteLockedField", "isEnforcedRequiredField",
      "isEmptyAttrValue", "requiredFieldState", "missingRequiredFields", "isValidUrl",
    ]));
    expect(unexpected).toEqual([]);
  });
}
