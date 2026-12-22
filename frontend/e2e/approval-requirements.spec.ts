import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page, TestInfo } from "@playwright/test";
import { captureProfile } from "./archimate-profile-support";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

const types = "/api/v1/metamodel/types";
const choices = [{ key: "cloud", label: "Synthetic cloud" }];
const weights = { description: 1, lifecycle: 1, stakeholders: 0, relations: 0, tags: 0 };
const attributes = ["description", "lifecycle", "subtype"];

async function withType(request: APIRequestContext, run: (scratch: Scratch, key: string, label: string) => Promise<void>) {
  const scratch = new Scratch(request);
  const suffix = randomUUID().slice(0, 8);
  const key = `E2eGates${suffix}`;
  const label = `E2E portfolio ${suffix}`;
  await json(await request.post(types, { data: {
    key, label, fields_schema: [], subtypes: choices, section_config: { __dataQuality: weights },
  } }));
  try {
    await run(scratch, key, label);
  } finally {
    try { await scratch.dispose(); }
    finally { expect((await request.delete(`${types}/${key}?delete_cards=true`)).ok()).toBeTruthy(); }
  }
}

async function capture(page: Page, info: TestInfo, state: string, landmark: Locator) {
  await captureProfile(page, info, state, landmark, { reveal: () => landmark.scrollIntoViewIfNeeded() });
}

async function save(page: Page, path: string, action: () => Promise<void>) {
  const saved = page.waitForResponse((response) =>
    new URL(response.url()).pathname === path && response.request().method() === "PATCH");
  await action();
  expect((await saved).ok()).toBeTruthy();
}

async function openApproval(page: Page, card: string, ready: boolean) {
  const check = page.waitForResponse(`**${card}/approval-readiness`);
  await page.getByRole("button").filter({ hasText: t("common:status.draft") }).click();
  expect(await (await check).json()).toMatchObject({ can_approve: ready });
  const approve = page.getByRole("menuitem").filter({ hasText: t("common:actions.approve") });
  if (ready) await expect(approve).toBeEnabled();
  else await expect(approve).toBeDisabled();
  return approve;
}

async function approvalNotifications(viewer: APIRequestContext, id: string) {
  type Notice = { card_id: string | null; type: string; data: { action?: string; approval_status?: string } };
  const { items } = await json<{ items: Notice[] }>(await viewer.get("/api/v1/notifications"));
  return items.filter((item) => item.card_id === id && item.type === "approval_status_changed")
    .map((item) => item.data);
}

test.beforeEach(() => requireDisposableStack());

for (const mode of ["light", "dark"] as const) {
  test.describe(`required attributes and approval in ${mode}`, () => {
    // Exercise the full flows at both sizes. Each state is also captured at the other size.
    test.use({ viewport: mode === "dark" ? { width: 390, height: 844 } : { width: 1600, height: 1000 } });
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    });

    test("saves all three requirements, suspends and restores Subtype and scores the selected value", async ({ page, request }, info) => {
      test.setTimeout(150_000);
      await withType(request, async (scratch, key, label) => {
        const type = `${types}/${key}`;
        const openType = async () => {
          await gotoApp(page, "/admin/metamodel");
          // The existing metamodel tiles have no link or button role.
          await page.getByText(label, { exact: true }).click();
        };
        const dialog = page.getByRole("dialog", { name: t("admin:metamodel.builtinAttribute.title") });
        const required = dialog.getByRole("checkbox", { name: t("admin:metamodel.fieldEditor.required") });
        const edit = (name: string) => page.getByRole("button", {
          name: t("admin:metamodel.builtinAttribute.editAria", { name: t(`admin:metamodel.builtinAttribute.label.${name}`) }),
          exact: true,
        }).click();
        const commit = dialog.getByRole("button", { name: t("common:actions.save"), exact: true });
        await openType();
        for (const name of attributes) {
          await edit(name);
          await expect(required).not.toBeChecked();
          await expect(commit).toBeDisabled();
          await required.check();
          await expect(commit).toBeEnabled();
          await capture(page, info, `required-${name}-${mode}`, required);
          if (name === "description") {
            await page.route(`**${type}`, (route) => route.request().method() === "PATCH"
              ? route.fulfill({ status: 409, json: { detail: "Synthetic conflict" } })
              : route.continue());
            await commit.click();
            await capture(page, info, `required-save-error-${mode}`, dialog.getByRole("alert"));
            await expect(required).toBeChecked();
            await page.unroute(`**${type}`);
          }
          await save(page, type, () => commit.click());
          await expect(dialog).toHaveCount(0);
        }

        const quality = page.getByRole("tab", { name: t("admin:metamodel.dataQuality.title"), exact: true });
        await quality.click();
        // All the importance sliders share one accessible name. The third built-in is Subtype.
        const slider = page.getByRole("slider", { name: t("admin:metamodel.importance.label") }).nth(2);
        await expect(slider).toHaveValue("0");
        await save(page, type, () => slider.press("End"));
        await openType();
        await edit("description");
        await expect(required).toBeChecked();
        await expect(commit).toBeDisabled();
        await capture(page, info, `required-saved-${mode}`, required);
        await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
        await quality.click();
        await expect(slider).toHaveValue("3");
        // MUI clips the native range input. The tier chip displays the persisted weight.
        const tier = page.getByText(`${t("admin:metamodel.importance.critical")} (3)`, { exact: true });
        await capture(page, info, `subtype-weight-${mode}`, tier);
        expect(await json(await request.get(type))).toMatchObject({
          section_config: { __required: attributes, __dataQuality: { ...weights, subtype: 3 } },
        });

        const id = await scratch.card(key, label);
        const card = `/api/v1/cards/${id}`;
        await gotoApp(page, `/cards/${id}`);
        const reason = (name: string) => page.getByRole("menuitem").filter({
          hasText: t("cards:approval.missingRequiredField", { field: t(`cards:requiredBuiltin.${name}`) }),
        });
        await openApproval(page, card, false);
        for (const name of attributes) await expect(reason(name)).toBeVisible();
        await capture(page, info, `missing-builtins-${mode}`, reason("lifecycle"));
        const saveFields = page.getByRole("button", { name: t("common:actions.save"), exact: true });
        await reason("description").click();
        await page.getByRole("textbox", { name: t("common:labels.description"), exact: true }).fill("Synthetic scope");
        await save(page, card, () => saveFields.click());
        await expect(saveFields).toHaveCount(0);
        await openApproval(page, card, false);
        await expect(reason("description")).toHaveCount(0);
        await reason("lifecycle").click();
        const date = page.getByLabel(t("common:lifecycle.plan"), { exact: true });
        await date.fill("2025-01-01");
        await date.blur();
        await save(page, card, () => saveFields.click());
        await expect(saveFields).toHaveCount(0);
        expect(await json(await request.get(card))).toMatchObject({ data_quality: 40 });

        await json(await request.patch(type, { data: { subtypes: [] } }));
        await openType();
        await edit("subtype");
        await expect(required).toBeChecked();
        await expect(dialog.getByRole("alert")).toHaveText(t("admin:metamodel.builtinAttribute.reason.noSubtypes"));
        await capture(page, info, `subtype-suspended-${mode}`, required);
        await required.uncheck();
        await expect(required).toBeDisabled();
        await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
        expect(await json(await request.get(card))).toMatchObject({ data_quality: 100 });
        expect(await json(await request.get(`${card}/approval-readiness`))).toMatchObject({ can_approve: true });

        await json(await request.patch(type, { data: { subtypes: choices } }));
        expect(await json(await request.get(card))).toMatchObject({ data_quality: 40 });
        await gotoApp(page, `/cards/${id}`);
        const score = (value: number) => page.getByRole("button", {
          name: t("cards:dataQuality.ariaLabel", { value }), exact: true,
        });
        await score(40).click();
        const heading = { name: t("cards:utils.dataQuality", { value: 40 }), exact: true };
        const breakdown = page.getByRole("complementary", heading).or(page.getByRole("region", heading));
        const subtypeGap = breakdown.getByRole("listitem").filter({ hasText: t("cards:dataQuality.selectSubtype") });
        await expect(subtypeGap).toContainText(t("cards:dataQuality.raiseTo", { pct: 60 }));
        await captureProfile(page, info, `subtype-reactivated-${mode}`, subtypeGap, {
          // A resize replaces the mobile drawer with the docked panel or vice versa.
          reveal: async () => {
            const role = page.viewportSize()?.width === 390 ? "region" : "complementary";
            await expect(page.getByRole(role, heading)).toBeVisible();
          },
        });
        await breakdown.getByRole("button", { name: t("cards:dataQuality.closePanel"), exact: true }).click();
        await openApproval(page, card, false);
        await reason("subtype").click();
        await page.getByRole("button").filter({ hasText: t("cards:subtype.empty") }).click();
        await save(page, card, () => page.getByRole("menuitem", { name: choices[0].label }).click());
        await page.reload({ waitUntil: "domcontentloaded" });
        await expect(page.getByRole("button").filter({ hasText: choices[0].label })).toBeVisible();
        await capture(page, info, `subtype-selected-${mode}`, score(100));
        expect(await json(await request.get(card))).toMatchObject({ data_quality: 100, subtype: choices[0].key });
        await openApproval(page, card, true);
      });
    });

    test("refuses a stale approval at 100%, jumps to Stakeholders and retries after assignment", async ({ page, request, playwright, baseURL }, info) => {
      test.setTimeout(100_000);
      const viewer = await playwright.request.newContext({ baseURL, storageState: VIEWER_STORAGE_STATE });
      await withType(request, async (scratch, key, label) => {
        const user = await scratch.user("member");
        const id = await scratch.card(key, label, { description: "Synthetic scope", lifecycle: { active: "2025-01-01" } });
        const card = `/api/v1/cards/${id}`;
        // Keep a recipient throughout, including the refusal before the reviewer is assigned.
        const observer = await json<{ id: string }>(await viewer.get("/api/v1/auth/me"));
        await json(await request.post(`${card}/stakeholders`, { data: { user_id: observer.id, role: "observer" } }));
        const notices = () => approvalNotifications(viewer, id);
        const submit = `${card}/approval-status?action=approve`;
        const role = { key: "reviewer", label: "Synthetic reviewer", is_required: true };
        const message = t("cards:approval.missingRequiredRole", { role: role.label });
        await gotoApp(page, `/cards/${id}`);
        const approve = await openApproval(page, card, true);
        // The policy changes after the menu's check. The real POST must recheck it.
        await page.route(`**${submit}`, async (route) => {
          await json(await request.post(`${types}/${key}/stakeholder-roles`, { data: role }));
          await route.continue();
        }, { times: 1 });
        const refusal = page.waitForResponse(`**${submit}`);
        await approve.click();
        expect((await refusal).status()).toBe(400);
        const alert = page.getByRole("alert").filter({ hasText: t("cards:approval.blockedTitle") });
        await expect(alert).toContainText(message);
        await capture(page, info, `role-refused-${mode}`, alert);
        expect(await json(await request.get(card))).toMatchObject({ approval_status: "DRAFT", data_quality: 100 });
        expect(await notices()).toEqual([]);

        await page.reload({ waitUntil: "domcontentloaded" });
        await openApproval(page, card, false);
        const reason = page.getByRole("menuitem").filter({ hasText: message });
        await capture(page, info, `role-blocked-${mode}`, reason);
        await reason.click();
        await expect(page.getByRole("tab", { name: t("cards:tabs.stakeholders"), exact: true })).toHaveAttribute("aria-selected", "true");
        await expect(page.getByText(t("cards:stakeholders.noneAssigned", { role: role.label.toLowerCase() }), { exact: true })).toBeVisible();
        const badge = page.getByText(t("common:labels.required"), { exact: true });
        await capture(page, info, `stakeholders-missing-${mode}`, badge);
        await page.getByRole("combobox", { name: t("cards:stakeholders.role") }).fill(role.label);
        await page.getByRole("option", { name: role.label, exact: true }).click();
        await page.getByRole("combobox", { name: t("cards:stakeholders.user") }).fill(user.email);
        await page.getByRole("option").filter({ hasText: user.email }).click();
        const added = page.waitForResponse((response) =>
          response.url().endsWith(`${card}/stakeholders`) && response.request().method() === "POST");
        await page.getByRole("button", { name: t("common:actions.add"), exact: true }).click();
        expect((await added).ok()).toBeTruthy();
        await expect(badge).toHaveCount(0);
        await page.reload({ waitUntil: "domcontentloaded" });
        const retry = await openApproval(page, card, true);
        await expect(reason).toHaveCount(0);
        expect(await notices()).toEqual([]);
        const accepted = page.waitForResponse(`**${submit}`);
        await retry.click();
        expect((await accepted).status()).toBe(200);
        // Delivery runs in a background task after the successful commit.
        await expect.poll(notices).toEqual([{ action: "approve", approval_status: "APPROVED" }]);
        await page.reload({ waitUntil: "domcontentloaded" });
        const approved = page.getByRole("button").filter({ hasText: t("common:status.approved") });
        await capture(page, info, `role-approved-${mode}`, approved);
        expect(await json(await request.get(card))).toMatchObject({ approval_status: "APPROVED", data_quality: 100 });
      }).finally(() => viewer.dispose());
    });
  });
}
