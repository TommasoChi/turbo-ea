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
