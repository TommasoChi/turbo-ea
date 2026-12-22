import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { captureProfile } from "./archimate-profile-support";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test as base, VIEWER, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

type Card = { id: string; approval_status: string; approval_actions: string[]; data_quality: number };
const cardPath = (id: string) => `/api/v1/cards/${id}`;
const statusPath = (id: string) => `${cardPath(id)}/approval-status?action=approve`;
const readCard = async (api: APIRequestContext, id: string) => json<Card>(await api.get(cardPath(id)));

// Reuse the two setup sessions. Only the isolated admin request provisions and cleans up the test data.
const test = base.extend<{ admin: APIRequestContext; viewerId: string }>({
  admin: async ({ playwright }, run) => {
    const api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    try { await run(api); } finally { await api.dispose(); }
  },
  viewerId: async ({ page }, run) => {
    const viewer = await json<{ id: string; email: string; role: string }>(await page.request.get("/api/v1/auth/me"));
    expect(viewer).toMatchObject({ email: VIEWER.email, role: "viewer" });
    await run(viewer.id);
  },
});

test.use({ storageState: VIEWER_STORAGE_STATE });

async function assign(api: APIRequestContext, id: string, user: string) {
  return json<{ id: string }>(await api.post(`${cardPath(id)}/stakeholders`, {
    data: { user_id: user, role: "responsible" },
  }));
}

async function openApproval(page: Page, id: string, name: string) {
  await gotoApp(page, `/cards/${id}`);
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: t("cards:approval.organizationResponsible") })).toBeVisible();
  await page.getByRole("button").filter({ hasText: t("common:status.draft") }).click();
  const approve = page.getByRole("menuitem").filter({ hasText: t("common:actions.approve") });
  await expect(approve).toBeEnabled();
  return approve;
}

async function mixedCards(request: APIRequestContext, scratch: Scratch, key: string, prefix: string, userId: string) {
  const ids: string[] = [];
  const names: string[] = [];
  let revokeHolder = "";
  for (let i = 0; i < 10; i++) {
    const name = `${prefix} ${String(i).padStart(2, "0")}`;
    const id = await scratch.card(key, name, { attributes: i === 9 ? { base: "Synthetic" } : { base: "Synthetic", extra: "Synthetic" } });
    ids.push(id);
    names.push(name);
    if (i < 7 || i === 9) {
      const holder = await assign(request, id, userId);
      if (i === 6) revokeHolder = holder.id;
    }
  }
  return { ids, names, revokeHolder };
}

async function expectMixedStatuses(request: APIRequestContext, ids: string[]) {
  for (let i = 0; i < ids.length; i++) {
    expect((await readCard(request, ids[i])).approval_status).toBe(i < 6 ? "APPROVED" : "DRAFT");
  }
}

async function assertHeaderContentInViewport(header: Locator) {
  await expect.poll(() => header.evaluate((element) => {
    // The collapsed table border may extend a fraction of a pixel; verify all actual header content.
    const range = document.createRange();
    range.selectNodeContents(element);
    const content = range.getBoundingClientRect();
    const viewport = element.closest('[role="region"]')!.getBoundingClientRect();
    return content.left >= Math.max(0, viewport.left) && content.right <= Math.min(innerWidth, viewport.right) &&
      content.top >= Math.max(0, viewport.top) && content.bottom <= Math.min(innerHeight, viewport.bottom);
  })).toBe(true);
}

async function assertBulkLayout(page: Page, dialog: Locator) {
  for (const action of await dialog.getByRole("button").all()) await expect(action).toBeInViewport({ ratio: 1 });
  if (page.viewportSize()?.width !== 390) return;
  const region = dialog.getByRole("region", { name: t("inventory:massApproval.review"), exact: true });
  await expect(region).toHaveAttribute("tabindex", "0");
  await region.focus();
  await expect(region).toBeFocused();
  await expect.poll(() => region.evaluate((node) => node.scrollWidth > node.clientWidth)).toBe(true);
  for (let i = 0; i < 15; i++) await region.press("ArrowRight");
  await expect.poll(() => region.evaluate((node) => node.scrollLeft)).toBeGreaterThan(0);
  await assertHeaderContentInViewport(region.getByRole("columnheader").last());
  for (let i = 0; i < 15; i++) await region.press("ArrowLeft");
  await expect.poll(() => region.evaluate((node) => node.scrollLeft)).toBe(0);
  await assertHeaderContentInViewport(region.getByRole("columnheader").first());
}

test.beforeEach(() => requireDisposableStack());

for (const mode of ["light", "dark"] as const) {
  for (const viewport of [{ width: 1600, height: 1000 }, { width: 390, height: 844 }]) {
    test(`Organization Responsible can only approve, at ${viewport.width}px in ${mode}`, async ({ page, admin: request, viewerId }, testInfo) => {
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
      await page.setViewportSize(viewport);
      const scratch = new Scratch(request);
      try {
        const name = `E2E approval organization ${randomUUID()}`;
        const id = await scratch.card("Organization", name, { description: "Synthetic organizational unit" });
        await assign(request, id, viewerId);
        expect((await readCard(page.request, id)).approval_actions).toEqual(["approve"]);
        expect((await json<{ can_approve: boolean }>(await page.request.get(`${cardPath(id)}/approval-readiness`))).can_approve).toBe(true);
        const approve = await openApproval(page, id, name);
        await expect(page.getByRole("menu")).toBeVisible();
        await expect(page.getByRole("menu").getByRole("menuitem")).toHaveCount(1);
        await expect(page.getByRole("menuitem").filter({ hasText: t("common:actions.reject") })).toHaveCount(0);
        await expect(page.getByRole("menuitem").filter({ hasText: t("common:actions.resetToDraft") })).toHaveCount(0);
        await page.screenshot({ path: testInfo.outputPath(`organization-approve-only-${mode}-${viewport.width}.png`) });
        const saved = page.waitForResponse((response) => response.url().endsWith(statusPath(id)) && response.request().method() === "POST");
        await approve.click();
        expect((await saved).status()).toBe(200);
        await page.reload({ waitUntil: "domcontentloaded" });
        await expect(page.getByRole("button").filter({ hasText: t("common:status.approved") })).toBeVisible();
        expect((await readCard(request, id)).approval_status).toBe("APPROVED");
        for (const action of ["reject", "reset"]) {
          expect((await page.request.post(`${cardPath(id)}/approval-status?action=${action}`)).status()).toBe(403);
        }
        expect((await page.request.patch(cardPath(id), { data: { name: "Forbidden change" } })).status()).toBe(403);
        expect((await readCard(request, id)).approval_status).toBe("APPROVED");
        await page.screenshot({ path: testInfo.outputPath(`organization-approved-${mode}-${viewport.width}.png`) });
      } finally { await scratch.dispose(); }
    });
  }
}

for (const mode of ["light", "dark"] as const) {
  test(`Organization revocation at commit returns a real 403 and makes the badge inert in ${mode}`, async ({ page, admin: request, viewerId }, testInfo) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await page.setViewportSize({ width: 1600, height: 1000 });
    const scratch = new Scratch(request);
    try {
      const name = `E2E revoked organization ${randomUUID()}`;
      const id = await scratch.card("Organization", name);
      const holder = await assign(request, id, viewerId);
      const approve = await openApproval(page, id, name);
      await page.route(`**${statusPath(id)}`, async (route) => {
        expect((await request.delete(`/api/v1/stakeholders/${holder.id}`)).status()).toBe(204);
        await route.continue();
      }, { times: 1 });
      const denied = page.waitForResponse((response) => response.url().endsWith(statusPath(id)) && response.request().method() === "POST");
      await approve.click();
      expect((await denied).status()).toBe(403);
      await expect(page.getByRole("alert").filter({ hasText: t("cards:approval.revoked") })).toBeVisible();
      await expect(page.getByRole("menu")).toHaveCount(0);
      expect((await readCard(page.request, id)).approval_actions).toEqual([]);
      await expect(page.getByRole("button", { includeHidden: true }).filter({ hasText: t("common:status.draft") })).toHaveCount(0);
      await expect(page.getByRole("button", { includeHidden: true }).filter({ hasText: t("common:status.approved") })).toHaveCount(0);
      expect((await readCard(request, id)).approval_status).toBe("DRAFT");
      await page.screenshot({ path: testInfo.outputPath(`organization-permission-revoked-${mode}-1600.png`) });
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
      await expect(page.getByRole("button", { includeHidden: true }).filter({ hasText: t("common:status.draft") })).toHaveCount(0);
    } finally { await scratch.dispose(); }
  });
}

for (const mode of ["light", "dark"] as const) {
  test(`mixed selection previews 7 eligible and preserves skipped and revoked cards in ${mode}`, async ({ page, admin: request, viewerId }, testInfo) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    test.setTimeout(180_000);
    await page.setViewportSize({ width: 1600, height: 1000 });
    const scratch = new Scratch(request);
    const key = `E2eApproval${randomUUID().replaceAll("-", "").slice(0, 8)}`;
    const prefix = `E2E mixed ${randomUUID()}`;
    let typeCreated = false;
    try {
      await json(await request.post("/api/v1/metamodel/types", { data: {
        key, label: prefix, approval_min_data_quality: 80,
        fields_schema: [{ section: "Evidence", fields: [
          { key: "base", label: "Base evidence", type: "text", weight: 74 },
          { key: "extra", label: "Additional evidence", type: "text", weight: 26 },
        ] }],
      } }));
      typeCreated = true;
      await json(await request.patch(`/api/v1/metamodel/types/${key}`, { data: {
        section_config: { __dataQuality: { description: 0, lifecycle: 0, relations: 0, tags: 0, stakeholders: 0 } },
      } }));
      // Use a card assignment, so removing one grant cannot revoke unrelated rows.
      await json(await request.patch(`/api/v1/metamodel/types/${key}/stakeholder-roles/responsible`, {
        data: { permissions: { "card.view": true, "card.approval_status": true } },
      }));
      const { ids, names, revokeHolder } = await mixedCards(request, scratch, key, prefix, viewerId);
      expect((await readCard(request, ids[9])).data_quality).toBe(74);
      const submitted: string[] = [];
      await page.route("**/api/v1/cards/*/approval-status?*", async (route) => {
        const id = new URL(route.request().url()).pathname.split("/").at(-2)!;
        submitted.push(id);
        if (id === ids[6]) expect((await request.delete(`/api/v1/stakeholders/${revokeHolder}`)).status()).toBe(204);
        await route.continue();
      });
      await gotoApp(page, `/inventory?type=${key}&search=${encodeURIComponent(prefix)}`);
      const grid = page.getByRole("grid").or(page.getByRole("treegrid"));
      for (const name of names) await expect(grid.getByRole("row").filter({ hasText: name })).toBeVisible();
      await expect(grid.getByRole("row").filter({ hasText: prefix })).toHaveCount(names.length);
      // Selection is pinned separately from the rows containing the card names.
      await grid.getByRole("columnheader").getByRole("checkbox").check();
      await page.getByRole("button").filter({ hasText: t("inventory:massEdit.title") }).click();
      const dialog = page.getByRole("dialog", { name: t("inventory:massEdit.dialogTitle", { count: 10 }) });
      await dialog.getByRole("combobox").first().click();
      await page.getByRole("option", { name: t("inventory:columns.approvalStatus"), exact: true }).click();
      await dialog.getByRole("combobox", { name: t("inventory:massEdit.value"), exact: true }).click();
      await page.getByRole("option", { name: t("common:status.approved"), exact: true }).click();
      await expect(dialog.getByRole("status")).toHaveText(t("inventory:massApproval.preview", { selected: 10, eligible: 7, skipped: 3 }));
      const table = dialog.getByRole("table", { name: t("inventory:massApproval.review") });
      for (const i of [7, 8]) await expect(table.getByRole("row").filter({ hasText: names[i] })).toContainText(t("inventory:massApproval.denied"));
      await expect(table.getByRole("row").filter({ hasText: names[9] })).toContainText(t("cards:approval.dataQualityBelow", { score: 74, minimum: 80 }));
      expect(submitted).toEqual([]);
      await captureProfile(page, testInfo, `inventory-mixed-preview-${mode}`, dialog, { reveal: () => assertBulkLayout(page, dialog) });
      await dialog.getByRole("button").filter({ hasText: t("inventory:massApproval.approve", { count: 7 }) }).click();
      await expect(dialog.getByRole("status")).toHaveText(t("inventory:massApproval.result.approve", { success: 6, skipped: 3, revoked: 1 }));
      expect([...submitted].sort()).toEqual(ids.slice(0, 7).sort());
      await expect(table.getByRole("row").filter({ hasText: names[6] })).toContainText(t("inventory:massApproval.revoked"));
      await expectMixedStatuses(request, ids);
      await captureProfile(page, testInfo, `inventory-mixed-results-${mode}`, dialog, { reveal: () => assertBulkLayout(page, dialog) });
      await dialog.getByRole("button", { name: t("common:actions.close"), exact: true }).click();
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(grid.getByRole("row").filter({ hasText: names[0] })).toContainText(t("common:status.approved"));
    } finally {
      try { await scratch.dispose(); }
      finally { if (typeCreated) expect((await request.delete(`/api/v1/metamodel/types/${key}`)).ok()).toBe(true); }
    }
  });
}

test("Viewer remains protected and omitted local provisioning defaults to Viewer", async ({ admin: request }) => {
  const before = await json<unknown>(await request.get("/api/v1/roles"));
  expect((await request.post("/api/v1/roles/viewer/archive")).status()).toBe(403);
  expect((await request.delete("/api/v1/roles/viewer")).status()).toBe(405);
  expect(await json<unknown>(await request.get("/api/v1/roles"))).toEqual(before);
  let id: string | undefined;
  try {
    const user = await json<{ id: string; role: string }>(await request.post("/api/v1/users", { data: {
      email: `e2e-provision-${randomUUID()}@turboea.demo`, display_name: "E2E default provision",
      password: `E2e-${randomUUID()}!aA1`, auth_provider: "local",
    } }));
    id = user.id;
    expect(user.role).toBe("viewer");
  } finally { if (id) expect((await request.delete(`/api/v1/users/${id}`)).ok()).toBe(true); }
});


for (const mode of ["light", "dark"] as const) {
  test(`an unavailable bulk-preview row masks its name and link and cannot be submitted in ${mode}`, async ({ page, admin: request, viewerId }, testInfo) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await page.setViewportSize({ width: 1600, height: 1000 });
    const scratch = new Scratch(request);
    try {
      const name = `E2E unavailable organization ${randomUUID()}`;
      const id = await scratch.card("Organization", name);
      await assign(request, id, viewerId);
      await gotoApp(page, `/inventory?type=Organization&search=${encodeURIComponent(name)}`);
      const grid = page.getByRole("grid").or(page.getByRole("treegrid"));
      await expect(grid.getByRole("row").filter({ hasText: name })).toBeVisible();
      await grid.getByRole("columnheader").getByRole("checkbox").check();
      // Fault injection covers the masked 404 presentation; the other tests use real authorization.
      await page.route(`**${cardPath(id)}/approval-readiness`, (route) => route.fulfill({
        status: 404, json: { detail: "Card not found" },
      }));
      const submissions: string[] = [];
      page.on("request", (req) => {
        if (req.method() === "POST" && req.url().includes("/approval-status?")) submissions.push(req.url());
      });
      await page.getByRole("button").filter({ hasText: t("inventory:massEdit.title") }).click();
      const dialog = page.getByRole("dialog", { name: t("inventory:massEdit.dialogTitle", { count: 1 }) });
      await dialog.getByRole("combobox").first().click();
      await page.getByRole("option", { name: t("inventory:columns.approvalStatus"), exact: true }).click();
      await dialog.getByRole("combobox", { name: t("inventory:massEdit.value"), exact: true }).click();
      await page.getByRole("option", { name: t("common:status.approved"), exact: true }).click();
      await expect(dialog.getByRole("status")).toHaveText(t("inventory:massApproval.preview", { selected: 1, eligible: 0, skipped: 1 }));
      const table = dialog.getByRole("table", { name: t("inventory:massApproval.review") });
      await expect(table.getByRole("cell", { name: t("inventory:massApproval.unavailable"), exact: true })).toBeVisible();
      await expect(table.getByRole("link")).toHaveCount(0);
      await expect(table).not.toContainText(name);
      await expect(dialog.getByRole("button").filter({ hasText: t("inventory:massApproval.approve", { count: 0 }) })).toBeDisabled();
      expect(submissions).toEqual([]);
      await captureProfile(page, testInfo, `inventory-unavailable-masked-${mode}`, dialog, { reveal: () => assertBulkLayout(page, dialog) });
    } finally { await scratch.dispose(); }
  });
}
