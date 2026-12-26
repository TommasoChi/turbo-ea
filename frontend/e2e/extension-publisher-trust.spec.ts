import type { Page, Route } from "@playwright/test";
import type { TrustedPublisher } from "../src/features/admin/extensions/types";
import { codeItem, communityCatalog } from "../src/test/fixtures/community";
import { captureProfile, iconButtonName } from "./archimate-profile-support";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { requireDisposableStack } from "./ppm-support";

const publisher = "bob";
const item = codeItem({ installed_version: "1.2.0", update_available: false });
const grant: TrustedPublisher = {
  publisher,
  fingerprint: item.publisher_key_fingerprint!,
  source: "app",
  trusted_by: "Synthetic administrator",
  trusted_at: "2026-12-24T10:00:00Z",
  extensions: [{ key: item.key, name: item.name, version: "1.2.0" }],
};

// All writes are browser-local fixture responses. An unlisted extension write
// is refused so a new product request cannot silently mutate the demo stack.
async function mockPublishers(
  page: Page,
  options: {
    enabled?: boolean;
    readOnly?: boolean;
    mismatch?: boolean;
    refuse?: boolean;
    initiallyTrusted?: boolean;
  } = {},
) {
  requireDisposableStack();
  let trusted = options.initiallyTrusted ?? false;
  const writes: string[] = [];
  const unexpected: string[] = [];
  const base = "/api/v1/admin/extensions";
  const publisherState = (): "key_mismatch" | "trusted" | "untrusted" => {
    if (options.mismatch) return "key_mismatch";
    return trusted ? "trusted" : "untrusted";
  };
  const reads = (): Record<string, unknown> => ({
    [base]: [
      {
        key: item.key,
        name: item.name,
        version: "1.2.0",
        origin: "publisher",
        publisher,
        publisher_trusted: trusted,
        status: "installed",
        enabled: true,
        capabilities: [],
        entitlement: { state: "free" },
      },
    ],
    [`${base}/store/catalog`]: { configured: false, reachable: false, store_url: "", items: [] },
    [`${base}/community/catalog`]: communityCatalog({
      in_app_trust: options.enabled !== false,
      items: [
        {
          ...item,
          publisher_trust: publisherState(),
          publisher_trust_source: trusted ? "app" : null,
        },
      ],
    }),
    [`${base}/community/publishers`]: {
      in_app_trust: options.enabled !== false,
      items: trusted ? [grant] : [],
    },
    [`${base}/license`]: null,
    [`${base}/instance`]: { instance_id: "synthetic-trust" },
  });
  const mutations: Record<string, (route: Route) => Promise<void>> = {
    [`POST ${base}/community/publishers`]: async (route) => {
      writes.push("trust");
      expect(route.request().postDataJSON()).toEqual({
        key: item.key,
        fingerprint: grant.fingerprint,
      });
      if (options.refuse)
        return route.fulfill({ status: 409, json: { detail: { code: "fingerprint_mismatch" } } });
      expect(options.enabled !== false && !options.readOnly).toBe(true);
      trusted = true;
      return route.fulfill({ json: grant });
    },
    [`DELETE ${base}/community/publishers/${publisher}`]: async (route) => {
      writes.push("remove");
      expect(options.readOnly).not.toBe(true);
      trusted = false;
      return route.fulfill({ status: 204 });
    },
  };
  await page.route("**/api/v1/admin/extensions**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    if (method === "GET") {
      const responses = reads();
      if (Object.hasOwn(responses, path)) return route.fulfill({ json: responses[path] });
      return route.continue();
    }
    const mutation = mutations[`${method} ${path}`];
    if (mutation) return mutation(route);
    unexpected.push(`${method} ${path}`);
    return route.abort();
  });
  if (options.readOnly) {
    await page.route("**/api/v1/auth/me", async (route) => {
      const response = await route.fetch();
      return route.fulfill({
        response,
        json: {
          ...(await response.json()),
          permissions: { "admin.manage_extensions": true },
        },
      });
    });
  }
  return { writes, unexpected };
}

const trustAction = (page: Page) =>
  page.getByRole("button", {
    name: iconButtonName(t("admin:extensions.community.trustPublisher"), "key"),
  });
const trustDialog = (page: Page) =>
  page.getByRole("dialog", { name: t("admin:extensions.community.trustTitle", { publisher }) });
const installed = (page: Page) =>
  page.getByRole("tab", { name: t("admin:extensions.tabs.installed"), exact: true });

for (const mode of ["light", "dark"] as const) {
  test.describe(`publisher trust ${mode}`, () => {
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    });

    test("a saved Store link reaches Community, grants trust, persists and removes it on Installed", async ({
      page,
    }, info) => {
      const fixture = await mockPublishers(page);
      await gotoApp(page, "/admin/extensions?tab=store");
      await expect(installed(page)).toHaveAttribute("aria-selected", "true");
      await expect(
        page.getByRole("tab", { name: t("admin:extensions.tabs.store"), exact: true }),
      ).toHaveCount(0);
      await trustAction(page).scrollIntoViewIfNeeded();
      await trustAction(page).focus();
      await expect(trustAction(page)).toBeFocused();
      await captureProfile(page, info, `publisher-untrusted-${mode}`, trustAction(page), {
        reveal: () => trustAction(page).scrollIntoViewIfNeeded(),
      });
      await trustAction(page).press("Enter");
      const dialog = trustDialog(page);
      await expect(dialog).toBeVisible();
      await expect(page.getByRole("dialog")).toHaveCount(1);
      await expect(dialog.getByText(grant.fingerprint, { exact: true })).toBeVisible();
      const confirm = dialog.getByRole("button", {
        name: iconButtonName(t("admin:extensions.community.trustOnly"), "key"),
        exact: true,
      });
      await captureProfile(page, info, `publisher-confirm-${mode}`, confirm, {
        reveal: () => confirm.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual([]);
      await confirm.click();
      await expect(dialog).toBeHidden();
      const list = page.getByRole("region", {
        name: t("admin:extensions.trustedPublishers.title"),
      });
      await expect(list.getByText(grant.fingerprint, { exact: true })).toBeVisible();
      await page.reload({ waitUntil: "domcontentloaded" });
      const remove = list.getByRole("button", {
        name: t("admin:extensions.trustedPublishers.removeNamed", { publisher }),
      });
      await expect(remove).toBeVisible();
      await captureProfile(page, info, `publisher-list-${mode}`, remove, {
        reveal: () => remove.scrollIntoViewIfNeeded(),
      });
      await remove.click();
      const removal = page.getByRole("dialog", {
        name: t("admin:extensions.trustedPublishers.removeTitle", { publisher }),
      });
      await expect(removal).toBeVisible();
      const removeConfirm = removal.getByRole("button", {
        name: iconButtonName(t("admin:extensions.trustedPublishers.remove"), "key_off"),
        exact: true,
      });
      await captureProfile(page, info, `publisher-remove-confirm-${mode}`, removeConfirm, {
        reveal: () => removeConfirm.scrollIntoViewIfNeeded(),
      });
      await removeConfirm.click();
      await expect(removal).toBeHidden();
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(list).toHaveCount(0);
      await expect(trustAction(page)).toBeVisible();
      await captureProfile(page, info, `publisher-removed-${mode}`, trustAction(page), {
        reveal: () => trustAction(page).scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual(["trust", "remove"]);
      expect(fixture.unexpected).toEqual([]);
    });

    test("a changed fingerprint refuses the grant and never starts an install", async ({
      page,
    }, info) => {
      const fixture = await mockPublishers(page, { refuse: true });
      await gotoApp(page, "/admin/extensions");
      await trustAction(page).click();
      const dialog = trustDialog(page);
      await dialog
        .getByRole("button", {
          name: iconButtonName(t("admin:extensions.community.trustOnly"), "key"),
          exact: true,
        })
        .click();
      const refusal = dialog.getByText(
        t("admin:extensions.community.trustRefused.fingerprintMismatch"),
        { exact: true },
      );
      await expect(refusal).toBeVisible();
      await captureProfile(page, info, `publisher-fingerprint-refused-${mode}`, refusal, {
        reveal: () => refusal.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual(["trust"]);
      expect(fixture.unexpected).toEqual([]);
    });

    test("the server switch explains operator configuration without offering an in-app grant", async ({
      page,
    }, info) => {
      const fixture = await mockPublishers(page, { enabled: false });
      await gotoApp(page, "/admin/extensions");
      await trustAction(page).click();
      const dialog = trustDialog(page);
      const hint = dialog.getByText(t("admin:extensions.community.trustWho"), { exact: true });
      await expect(hint).toBeVisible();
      await expect(
        dialog.getByRole("button", {
          name: iconButtonName(t("admin:extensions.community.trustOnly"), "key"),
          exact: true,
        }),
      ).toHaveCount(0);
      await captureProfile(page, info, `publisher-server-disabled-${mode}`, hint, {
        reveal: () => hint.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual([]);
      expect(fixture.unexpected).toEqual([]);
    });

    test("a mismatched publisher key is blocked", async ({ page }, info) => {
      const fixture = await mockPublishers(page, { mismatch: true });
      await gotoApp(page, "/admin/extensions");
      const blocked = page.getByRole("button", {
        name: iconButtonName(t("admin:extensions.community.keyMismatchShort"), "key_off"),
      });
      await expect(blocked).toBeDisabled();
      await captureProfile(page, info, `publisher-key-mismatch-${mode}`, blocked, {
        reveal: () => blocked.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual([]);
      expect(fixture.unexpected).toEqual([]);
    });

    test("an extension administrator without the trust grant can only read the publisher list", async ({
      page,
    }, info) => {
      const fixture = await mockPublishers(page, { readOnly: true, initiallyTrusted: true });
      await gotoApp(page, "/admin/extensions");
      const list = page.getByRole("region", {
        name: t("admin:extensions.trustedPublishers.title"),
      });
      const fingerprint = list.getByText(grant.fingerprint, { exact: true });
      await expect(fingerprint).toBeVisible();
      await expect(list.getByRole("button")).toHaveCount(0);
      await captureProfile(page, info, `publisher-readonly-${mode}`, fingerprint, {
        reveal: () => fingerprint.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual([]);
      expect(fixture.unexpected).toEqual([]);
    });

    test("an administrator without the trust grant is directed to a permitted administrator", async ({
      page,
    }, info) => {
      const fixture = await mockPublishers(page, { readOnly: true });
      await gotoApp(page, "/admin/extensions");
      await trustAction(page).click();
      const dialog = trustDialog(page);
      const hint = dialog.getByText(t("admin:extensions.community.trustAskAdmin"), { exact: true });
      await expect(hint).toBeVisible();
      await expect(
        dialog.getByRole("button", {
          name: iconButtonName(t("admin:extensions.community.trustOnly"), "key"),
          exact: true,
        }),
      ).toHaveCount(0);
      await captureProfile(page, info, `publisher-ask-admin-${mode}`, hint, {
        reveal: () => hint.scrollIntoViewIfNeeded(),
      });
      expect(fixture.writes).toEqual([]);
      expect(fixture.unexpected).toEqual([]);
    });
  });
}

test.describe("publisher trust restricted route", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });
  test("a viewer cannot reach extension administration", async ({ page }) => {
    await gotoApp(page, "/admin/extensions");
    await expect(
      page.getByRole("tab", { name: t("admin:extensions.tabs.installed"), exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", {
        name: iconButtonName(t("admin:extensions.community.trustPublisher"), "key"),
      }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: t("common:accessDenied.title"), exact: true }),
    ).toBeVisible();
  });
});
