/**
 * A calculation with "Only fill when empty" (Admin > Metamodel > Calculations):
 * created through the dialog, listed with the "Fills empty" chip, applied by Run
 * to a card whose field is empty, and the field stays editable on the card page
 * (no "calculated" badge). Target: Initiative.Effort (single_select, low/medium/high).
 * The demo has no Initiative "Priority", Effort is the same kind of field.
 * Needs an isolated demo stack (`scripts/e2e/docker-e2e.sh`): it writes data.
 */
import { randomUUID } from "node:crypto";
import type { APIRequestContext } from "@playwright/test";

import { BASE_URL, STORAGE_STATE, expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { Scratch, requireDisposableStack } from "./ppm-support";

const FIELD = "effort";
let api: APIRequestContext;
let scratch: Scratch;
let calcName: string;

test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  scratch = new Scratch(api);
  calcName = `E2E fill ${randomUUID().slice(0, 8)}`;
});

/** Drop this spec's rules: a left-over active fill rule would fill the next test's new card on save. */
async function deleteRules(): Promise<void> {
  const rows = (await (await api.get("/api/v1/calculations")).json()) as { id: string; name: string }[];
  for (const row of rows.filter((r) => r.name.startsWith(calcName))) await api.delete(`/api/v1/calculations/${row.id}`);
}

test.afterEach(deleteRules);

test.afterAll(async () => {
  await deleteRules(); // the rules first, so nothing refills a card while it is cleaned up
  await scratch.dispose();
  await api.dispose();
});

test("a fill-when-empty rule fills an empty field on Run and leaves the field editable", async ({ page }) => {
  test.setTimeout(120_000);
  const emptyName = `E2E empty effort ${randomUUID().slice(0, 8)}`;
  const emptyId = await scratch.card("Initiative", emptyName);

  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.calculations") }).click();
  await page.getByRole("button", { name: t("admin:calculations.newCalculation") }).click();

  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox", { name: t("common:labels.name") }).fill(calcName);
  await dialog.getByRole("combobox").nth(0).click();
  await page.getByRole("option", { name: "Initiative", exact: true }).click();
  await dialog.getByRole("combobox").nth(1).click();
  await page.getByRole("option", { name: /^Effort/ }).click();
  await dialog.getByLabel(t("admin:calculations.onlyWhenEmpty")).check();
  await dialog.getByLabel(t("admin:calculations.formula").replace(" *", "")).fill('"low"');
  await dialog.getByRole("button", { name: t("common:actions.create"), exact: true }).click();
  await expect(dialog).toBeHidden();

  // The saved rule is listed with the chip (reload: it is persisted, not just shown).
  await page.reload();
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.calculations") }).click();
  const row = page.getByRole("row").filter({ hasText: calcName });
  await expect(row.getByText(t("admin:calculations.onlyWhenEmptyChip"))).toBeVisible();

  // Activate it, then Run.
  const active = row.getByRole("checkbox");
  if (!(await active.isChecked())) await active.click();
  await expect(active).toBeChecked();
  await row.getByRole("button", { name: t("admin:calculations.recalculateTooltip") }).click();
  await expect(page.getByText(/Processed \d+ cards/)).toBeVisible();

  // The card that had no Effort now shows Low, and the field is not calculated: it is editable.
  await gotoApp(page, `/cards/${emptyId}`);
  await expect(page.getByRole("heading", { name: emptyName })).toBeVisible();
  const section = page.getByRole("button", { name: /Initiative Information/ });
  await expect(section.getByText(t("cards:attributes.calculated"))).toHaveCount(0);
  await expect(page.getByText("Low", { exact: true })).toBeVisible();
  await section.getByRole("button").click();
  await expect(page.getByRole("combobox").filter({ hasText: "Low" })).toBeEnabled();
  await expect(page.getByText(t("cards:attributes.calculated"), { exact: true })).toHaveCount(0);
});

test("Run tells how many cards the fill rules filled", async ({ page }) => {
  test.setTimeout(120_000);
  await scratch.card("Initiative", `E2E empty effort ${randomUUID().slice(0, 8)}`);
  const name = `${calcName} api`;
  const created = await api.post("/api/v1/calculations", {
    data: { name, target_type_key: "Initiative", target_field_key: FIELD, formula: '"low"', only_when_empty: true },
  });
  expect(created.ok()).toBeTruthy();
  const { id } = (await created.json()) as { id: string };
  expect((await api.post(`/api/v1/calculations/${id}/activate`, { data: {} })).ok()).toBeTruthy();

  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.calculations") }).click();
  await page.getByRole("row").filter({ hasText: name })
    .getByRole("button", { name: t("admin:calculations.recalculateTooltip") }).click();
  await expect(page.getByText(/Processed \d+ cards/)).toBeVisible();
  // A run that only fills (no ordinary calculation ran) must still say how many cards it filled, in the result alert.
  // One or several cards: the count is whatever the demo's empty Initiatives add up to.
  const filled = [1, 7].map((n) => t("admin:calculations.runCardsFilled", { count: n }).replace(String(n), "\\d+"));
  await expect(page.getByText(new RegExp(filled.join("|")))).toBeVisible();
});
