import type { Page, Route } from "@playwright/test";
import type { StoreItem } from "../src/features/admin/extensions/types";
import { captureProfile, iconButtonName } from "./archimate-profile-support";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { requireDisposableStack } from "./ppm-support";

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
} satisfies StoreItem;

for (const viewport of [
  { width: 1600, height: 1000 },
  { width: 390, height: 844 },
]) {
  test.describe(`extension store installed update — ${viewport.width}`, () => {
    test.use({ viewport });

    test("shows the installed version and available update together", async ({
      page,
      baseURL,
    }, testInfo) => {
      if (!baseURL) throw new Error("An isolated app origin is required");
      const origin = new URL(baseURL).origin;
      const unexpected: string[] = [];
      const mockedReads: string[] = [];
      const responses: Record<string, unknown> = {
        "/api/v1/admin/extensions": [
          {
            key: extension.key,
            name: extension.name,
            version: extension.installed_version,
            status: "installed",
            enabled: true,
            capabilities: [],
            entitlement: { state: "active" },
          },
        ],
        "/api/v1/admin/extensions/license": {
          licensee: "Synthetic customer",
          customer_id: "synthetic-store-state",
          grace_days: 0,
          entitlements: [{ extension_key: extension.key }],
        },
        "/api/v1/admin/extensions/instance": { instance_id: "synthetic-instance" },
        "/api/v1/admin/extensions/community/catalog": { enabled: false, items: [] },
        "/api/v1/admin/extensions/community/publishers": { in_app_trust: false, items: [] },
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
        const storeRequest =
          url.pathname.startsWith("/api/v1/admin/extensions") ||
          url.pathname.startsWith("/api/v1/settings/extension-store-") ||
          url.pathname.startsWith("/synthetic-store");
        if (
          request.method() === "GET" &&
          request.resourceType() === "stylesheet" &&
          fontStylesheets.has(url.href)
        ) {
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
      await expect(
        page.getByRole("tab", { name: t("admin:extensions.tabs.store"), exact: true }),
      ).toHaveAttribute("aria-selected", "true");
      const tile = page.getByRole("button", {
        name: t("admin:extensions.store.openDetails", { name: extension.name }),
        exact: true,
      });
      const state = tile.getByText(
        t("admin:extensions.store.installedUpdateChip", {
          version: extension.installed_version,
        }),
        { exact: true },
      );
      await expect(state).toBeVisible();
      await expect(
        page.getByRole("button", {
          name: `upgrade ${t("admin:extensions.store.update", { version: extension.version })}`,
          exact: true,
        }),
      ).toBeEnabled();
      await tile.focus();
      await expect(tile).toBeFocused();
      await expect(page.getByRole("progressbar")).toHaveCount(0);
      expect(mockedReads).toContain("/api/v1/admin/extensions/store/catalog");
      expect(unexpected).toEqual([]);
      await page.screenshot({
        path: testInfo.outputPath(
          `store-installed-update-${viewport.width}x${viewport.height}.png`,
        ),
        fullPage: true,
      });
    });
  });
}

// Keep the actual disabled-catalogue responses. Only the installed extension
// and its 1.47 browser entry are synthetic, so no bundle needs installing.
for (const mode of ["light", "dark"] as const) {
  test(`disabled channels keep local installs and SDK 1.47 routes usable in ${mode}`, async ({
    page,
    baseURL,
  }, info) => {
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
      if (
        url.origin !== origin ||
        (url.pathname.startsWith("/api/v1/admin/extensions") && request.method() !== "GET")
      ) {
        unexpected.push(`${request.method()} ${url.pathname}`);
        return route.abort();
      }
      if (url.pathname === "/api/v1/admin/extensions") {
        return route.fulfill({
          json: [
            {
              key,
              name,
              version: "1.0.0",
              origin: "local",
              enabled: true,
              status: "installed",
              capabilities: [],
              entitlement: { state: "free" },
            },
          ],
        });
      }
      if (url.pathname === "/api/v1/extensions/ui-manifest") {
        return route.fulfill({ json: [{ key, name, entry }] });
      }
      if (url.pathname === entry) {
        return route.fulfill({
          contentType: "text/javascript",
          body: `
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
        `,
        });
      }
      return route.continue();
    });

    const store = page.waitForResponse("**/api/v1/admin/extensions/store/catalog");
    const community = page.waitForResponse("**/api/v1/admin/extensions/community/catalog");
    await gotoApp(page, "/admin/extensions?tab=store");
    expect(await (await store).json()).toMatchObject({ configured: false, items: [] });
    expect(await (await community).json()).toMatchObject({ enabled: false, items: [] });
    await expect(
      page.getByRole("tab", { name: t("admin:extensions.tabs.installed") }),
    ).toHaveAttribute("aria-selected", "true");
    await expect(
      page.getByRole("tab", { name: t("admin:extensions.tabs.store"), exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("region", { name: t("admin:extensions.community.title") }),
    ).toHaveCount(0);
    await expect(
      page.getByText(t("admin:extensions.store.notConfigured"), { exact: true }),
    ).toBeVisible();
    const install = page.getByRole("button", { name: t("admin:extensions.store.installFromFile") });
    await expect(install).toBeEnabled();
    const local = page
      .getByRole("row")
      .filter({ hasText: name })
      .getByText(t("admin:extensions.origin.local"), { exact: true });
    await expect(local).toBeVisible();
    await expect(
      page
        .getByRole("row")
        .filter({ hasText: name })
        .getByText(t("admin:extensions.status.installed"), { exact: true }),
    ).toBeVisible();
    await captureProfile(page, info, `extensions-off-${mode}`, install);
    await captureProfile(page, info, `extension-origin-${mode}`, local, {
      reveal: () => local.scrollIntoViewIfNeeded(),
    });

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
    await page.screenshot({
      path: info.outputPath(`sdk-legacy-navigation-${mode}-390x844.png`),
      animations: "disabled",
    });
    await portfolio.click();
    await expect(page).toHaveURL(path);
    await expect(drawer).toBeHidden();
    await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
    const sdk = await page.evaluate(() => {
      const host = (window as Window & { TurboEA: { sdk: Record<string, unknown> } }).TurboEA.sdk;
      return {
        version: host.uiSdkVersion,
        exports: Object.keys(host).filter((key) => host[key] != null),
      };
    });
    expect(sdk.version).toBe("1.48");
    expect(sdk.exports).toEqual(
      expect.arrayContaining([
        "DependencyGraph",
        "DiagramViewer",
        "ProcessDetailSidePanel",
        "ProcessFlowPreview",
        "useExtensionAuth",
        "loadHtmlToImage",
        "loadBpmnViewer",
        "loadDocx",
        "FieldValue",
        "FieldEditor",
        "isWriteLockedField",
        "isEnforcedRequiredField",
        "isEmptyAttrValue",
        "requiredFieldState",
        "missingRequiredFields",
        "isValidUrl",
      ]),
    );
    expect(unexpected).toEqual([]);
  });
}

type QueueOutcome = "success" | "mixed" | "stop";

function installedQueueItem(item: StoreItem) {
  return {
    key: item.key,
    name: item.name,
    version: "1.0.0",
    status: "installed",
    enabled: true,
    origin: item.key.startsWith("local-") ? "local" : "vendor",
    capabilities: [],
    entitlement: { state: "free" },
  };
}

async function mockStoreQueue(page: Page, items: StoreItem[], outcome: QueueOutcome) {
  const base = "/api/v1/admin/extensions";
  const posted: string[] = [];
  const applied = new Set<string>();
  const unexpected: string[] = [];
  let releaseFirst!: () => void;
  const firstPending = new Promise<void>((resolve) => {
    releaseFirst = resolve;
  });
  const reject = (route: Route) => {
    unexpected.push(`${route.request().method()} ${new URL(route.request().url()).pathname}`);
    return route.abort();
  };
  const download = async (route: Route) => {
    const { key } = route.request().postDataJSON() as { key: string };
    posted.push(key);
    expect(["synthetic-alpha", "synthetic-beta"]).toContain(key);
    if (key === "synthetic-alpha") await firstPending;
    if (key === "synthetic-alpha" && outcome === "mixed")
      return route.fulfill({ status: 403, json: { detail: "Synthetic download refused" } });
    return route.fulfill({ json: { id: key, filename: `${key}.teax`, status: "verifying" } });
  };
  const uploadResponse = (route: Route, upload: RegExpMatchArray) => {
    if (route.request().method() === "POST" && upload[2]) {
      applied.add(upload[1]);
      return route.fulfill({ json: { id: upload[1], status: "applying" } });
    }
    if (route.request().method() === "GET")
      return route.fulfill({
        json: {
          id: upload[1],
          status: applied.has(upload[1]) ? "installed" : "previewed",
          diff: {},
        },
      });
    return reject(route);
  };
  const reads = (): Record<string, unknown> => ({
    [base]: items.map(installedQueueItem),
    [`${base}/store/catalog`]: {
      configured: true,
      reachable: true,
      store_url: "",
      items: items
        .filter((item) => !item.key.startsWith("local-"))
        .map((item) => ({
          ...item,
          update_available: item.update_available && !applied.has(item.key),
        })),
    },
    [`${base}/community/catalog`]: { enabled: false, items: [] },
    [`${base}/community/publishers`]: { in_app_trust: false, items: [] },
    [`${base}/license`]: null,
    [`${base}/instance`]: { instance_id: "synthetic-queue" },
  });
  await page.route("**/api/v1/admin/extensions**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === `${base}/store/install` && request.method() === "POST") return download(route);
    const upload = path.match(
      /^\/api\/v1\/admin\/extensions\/install\/(synthetic-(?:alpha|beta))(\/apply)?$/,
    );
    if (upload) return uploadResponse(route, upload);
    if (request.method() !== "GET") return reject(route);
    const responses = reads();
    if (Object.hasOwn(responses, path)) return route.fulfill({ json: responses[path] });
    return route.continue();
  });
  return { posted, unexpected, releaseFirst };
}
// The queue runs the real UI/polling against browser-local install responses.
// This catches eligibility, queue continuation and stop regressions
// without downloading a bundle or changing the server's installed extensions.
for (const mode of ["light", "dark"] as const) {
  for (const outcome of ["success", "mixed", "stop"] as const) {
    test(`Store queue reviews eligible items and reports ${outcome} in ${mode}`, async ({
      page,
    }, info) => {
      requireDisposableStack();
      // T02 removes internal keys from the catalogue response. Keep one in
      // Installed while exercising a mixed queue; backend tests cover filtering.
      const items: StoreItem[] = [
        { ...extension, key: "synthetic-alpha", name: "Synthetic Alpha", free: true },
        { ...extension, key: "synthetic-beta", name: "Synthetic Beta", free: true },
        {
          ...extension,
          key: "synthetic-expired",
          name: "Synthetic Expired",
          entitlement_state: "expired",
          free: false,
        },
        {
          ...extension,
          key: "local-synthetic-internal",
          name: "Synthetic Internal Collision",
          free: true,
          update_available: false,
        },
      ];
      const { posted, unexpected, releaseFirst } = await mockStoreQueue(page, items, outcome);
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
      await gotoApp(page, "/admin/extensions?tab=store");
      const update = page.getByRole("button", {
        name: iconButtonName(t("admin:extensions.updateAll.button", { count: 2 }), "upgrade"),
        exact: true,
      });
      await expect(update).toBeEnabled();
      await update.focus();
      await update.press("Enter");
      const review = page.getByRole("dialog", {
        name: t("admin:extensions.updateAll.titleReview", { count: 2 }),
      });
      await expect(review).toBeVisible();
      await expect(page.getByRole("dialog")).toHaveCount(1);
      await expect(review.getByText("Synthetic Alpha", { exact: true })).toBeVisible();
      await expect(
        review
          .getByRole("region", { name: t("admin:extensions.updateAll.notIncluded") })
          .getByText("Synthetic Expired", { exact: true }),
      ).toBeVisible();
      await expect(review.getByText("Synthetic Internal Collision", { exact: true })).toHaveCount(
        0,
      );
      expect(posted).toEqual([]);
      const confirm = review.getByRole("button", {
        name: iconButtonName(t("admin:extensions.updateAll.confirm", { count: 2 }), "upgrade"),
        exact: true,
      });
      await captureProfile(page, info, `store-queue-review-${outcome}-${mode}`, confirm, {
        reveal: () => confirm.scrollIntoViewIfNeeded(),
      });
      await confirm.click();
      const running = page.getByRole("dialog", {
        name: t("admin:extensions.updateAll.titleRunning"),
      });
      await expect(
        running.getByRole("progressbar", { name: t("admin:extensions.updateAll.titleRunning") }),
      ).toBeVisible();
      await expect.poll(() => posted).toEqual(["synthetic-alpha"]);
      await page.keyboard.press("Escape");
      await expect(running).toBeVisible();
      const stop = running.getByRole("button", {
        name: iconButtonName(t("admin:extensions.updateAll.stop"), "stop_circle"),
        exact: true,
      });
      await captureProfile(page, info, `store-queue-progress-${outcome}-${mode}`, stop, {
        reveal: () => stop.scrollIntoViewIfNeeded(),
      });
      if (outcome === "stop") {
        await stop.click();
        await expect(running.getByRole("status")).toHaveText(
          t("admin:extensions.updateAll.stopping"),
        );
        await expect(stop).toBeDisabled();
        await captureProfile(page, info, `store-queue-stopping-${mode}`, stop);
      }
      releaseFirst();
      const done = page.getByRole("dialog", { name: t("admin:extensions.updateAll.titleDone") });
      await expect(done).toBeVisible({ timeout: 30_000 });
      await expect(done.getByRole("progressbar")).toHaveCount(0);
      const updated = outcome === "success" ? 2 : 1;
      await expect(
        done
          .getByRole("alert")
          .filter({ hasText: t("admin:extensions.updateAll.countUpdated", { count: updated }) }),
      ).toBeVisible();
      if (outcome === "mixed") {
        await expect(done.getByText("Synthetic download refused", { exact: true })).toBeVisible();
        await expect(
          done
            .getByRole("listitem")
            .filter({ hasText: "Synthetic Alpha" })
            .getByText(t("admin:extensions.updateAll.phase.failed"), { exact: true }),
        ).toBeVisible();
        await expect(
          done
            .getByRole("listitem")
            .filter({ hasText: "Synthetic Beta" })
            .getByText(t("admin:extensions.updateAll.phase.updated"), { exact: true }),
        ).toBeVisible();
        await expect(
          done
            .getByRole("alert")
            .filter({ hasText: t("admin:extensions.updateAll.countFailed", { count: 1 }) }),
        ).toBeVisible();
      }
      if (outcome === "stop")
        await expect(
          done.getByText(t("admin:extensions.updateAll.skipped.stopped"), { exact: true }),
        ).toBeVisible();
      const close = done.getByRole("button", {
        name: t("admin:extensions.install.close"),
        exact: true,
      });
      await captureProfile(page, info, `store-queue-summary-${outcome}-${mode}`, close, {
        reveal: () => close.scrollIntoViewIfNeeded(),
      });
      expect(posted).toEqual(
        outcome === "stop" ? ["synthetic-alpha"] : ["synthetic-alpha", "synthetic-beta"],
      );
      expect(unexpected).toEqual([]);
      await close.click();
      await expect(done).toBeHidden();
    });
  }
}
