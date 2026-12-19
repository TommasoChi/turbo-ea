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

import type { CalculationRunReport } from "../src/types";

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

test("Run tells how many cards the fill rules filled", async ({ page }, testInfo) => {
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
  const runResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/calculations/recalculate/Initiative") && response.request().method() === "POST",
  );
  await page.getByRole("row").filter({ hasText: name })
    .getByRole("button", { name: t("admin:calculations.recalculateTooltip") }).click();
  await expect(page.getByText(/Processed \d+ cards/)).toBeVisible();
  const response = await runResponse;
  expect(response.ok()).toBeTruthy();
  const report = await response.json() as CalculationRunReport;
  expect(report.cards_filled).toBeGreaterThan(0);
  const banner = page.getByRole("alert").filter({ hasText: t("admin:calculations.recalcResult", {
    cards: report.cards_processed, succeeded: report.calculations_succeeded, failed: report.calculations_failed,
  }) });
  await expect(banner.getByText(t("admin:calculations.runCardsFilled", { count: report.cards_filled ?? 0 }))).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("fill-run-result-desktop.png"), fullPage: true });
});

// Synthetic run responses exercise feedback without changing the shared seeded cards or rules.
const outcomes: { name: string; report: CalculationRunReport | null; message: string }[] = [
  {
    name: "no accessible active cards",
    report: { cards_processed: 0, calculations_succeeded: 0, calculations_failed: 0, cards_filled: 0, calculations: [] },
    message: "admin:calculations.recalcNoCards",
  },
  {
    name: "populated fill targets with no evaluations",
    report: { cards_processed: 2, calculations_succeeded: 0, calculations_failed: 0, cards_filled: 0, calculations: [] },
    message: "admin:calculations.recalcNoActive",
  },
  {
    name: "fill-only success",
    report: { cards_processed: 2, calculations_succeeded: 0, calculations_failed: 0, cards_filled: 1, calculations: [] },
    message: "admin:calculations.recalcResult",
  },
  {
    name: "partial errors alongside a fill",
    report: {
      cards_processed: 2, calculations_succeeded: 1, calculations_failed: 1, cards_filled: 1,
      calculations: [{
        calculation_id: "e2e-outcome", name: "E2E outcome", target_field: FIELD, succeeded: 1, failed: 1,
        failures: [{ error: "E2E synthetic formula error", count: 1,
          cards: [{ id: "e2e-card", name: "E2E synthetic card" }], cards_truncated: false }],
      }],
    },
    message: "admin:calculations.recalcResult",
  },
  { name: "request failure without a report", report: null, message: "E2E synthetic request failure" },
];

for (const outcome of outcomes) {
  test(`Run feedback: ${outcome.name}`, async ({ page }, testInfo) => {
    await page.route("**/api/v1/calculations", (route) => route.fulfill({ json: [{
      id: "e2e-outcome", name: "E2E outcome", target_type_key: "Initiative", target_field_key: FIELD,
      formula: '"low"', is_active: true, execution_order: 0, only_when_empty: true,
    }] }));
    await page.route("**/api/v1/calculations/recalculate/Initiative", (route) => route.fulfill(
      outcome.report ? { json: outcome.report } : { status: 500, json: { detail: outcome.message } },
    ));
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
        writeText: async (value: string) => { (window as Window & { e2eCopiedReport?: string }).e2eCopiedReport = value; },
      } });
    });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("tab", { name: t("admin:metamodel.tabs.calculations") }).click();
    await page.getByRole("row").filter({ hasText: "E2E outcome" })
      .getByRole("button", { name: t("admin:calculations.recalculateTooltip") }).click();
    const report = outcome.report;
    const message = report ? t(outcome.message, {
      cards: report.cards_processed, succeeded: report.calculations_succeeded, failed: report.calculations_failed,
    }) : outcome.message;
    const banner = page.getByRole("alert").filter({ hasText: message });
    await expect(banner).toBeVisible();
    if (report?.cards_filled) {
      await expect(banner).toContainText(t("admin:calculations.runCardsFilled", { count: report.cards_filled }));
    }
    if (!report) {
      await expect(banner).not.toContainText(t("admin:calculations.recalcNoCards"));
      await expect(banner).not.toContainText(t("admin:calculations.recalcNoActive"));
      await expect(banner.getByRole("button", { name: t("admin:calculations.recalcViewDetails") })).toHaveCount(0);
    }
    for (const viewport of [{ name: "desktop", width: 1600, height: 1000 }, { name: "mobile", width: 390, height: 844 }]) {
      await page.setViewportSize(viewport);
      await expect(banner).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath(`run-${viewport.name}.png`), fullPage: true });
    }
    if (report?.calculations.length) {
      await banner.getByRole("button", { name: t("admin:calculations.recalcViewDetails") }).click();
      const dialog = page.getByRole("dialog", { name: t("admin:calculations.recalcDialogTitle", { type: "Initiative" }) });
      await expect(dialog.getByText("E2E synthetic formula error", { exact: true })).toBeVisible();
      await expect(dialog.getByText("E2E synthetic card", { exact: true })).toBeVisible();
      await dialog.getByRole("button", { name: t("admin:calculations.recalcCopy") }).click();
      await expect(dialog.getByRole("button", { name: t("admin:calculations.recalcCopied") })).toBeVisible();
      const copied = await page.evaluate(() => (window as Window & { e2eCopiedReport?: string }).e2eCopiedReport);
      expect(copied).toContain("1 card filled by fill-when-empty rules");
      expect(copied).toContain("1 succeeded, 1 failed");
      expect(copied).toContain("E2E synthetic formula error");
      expect(copied).toContain("E2E synthetic card");
      await page.screenshot({ path: testInfo.outputPath("partial-run-details-mobile.png"), fullPage: true });
    }
  });
}

test("an inactive rule explains why Run is disabled", async ({ page }, testInfo) => {
  await page.route("**/api/v1/calculations", (route) => route.fulfill({ json: [{
    id: "e2e-inactive", name: "E2E inactive outcome", target_type_key: "Initiative", target_field_key: FIELD,
    formula: '"low"', is_active: false, execution_order: 0, only_when_empty: true,
  }] }));
  await page.setViewportSize({ width: 1600, height: 1000 });
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.calculations") }).click();
  const row = page.getByRole("row").filter({ hasText: "E2E inactive outcome" });
  const button = row.getByRole("button", { name: t("admin:calculations.recalculateInactiveTooltip") });
  await expect(button).toBeDisabled();
  // MUI attaches the tooltip to the span because disabled buttons receive no pointer events.
  await button.locator("..").hover();
  await expect(page.getByRole("tooltip")).toHaveText(t("admin:calculations.recalculateInactiveTooltip"));
  await page.screenshot({ path: testInfo.outputPath("inactive-run-tooltip-desktop.png"), fullPage: true });
});
