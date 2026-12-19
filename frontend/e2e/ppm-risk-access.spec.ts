import type { APIRequestContext, BrowserContext, Page } from "@playwright/test";

import { BASE_URL, STORAGE_STATE, expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { Scratch, apiBase, json, requireDisposableStack, type SeededInitiative } from "./ppm-support";

const PREFS_KEY = "turboea.ppmRisks.prefs";
const COLUMNS = [
  ["risk", "riskGridColumnRisk"],
  ["probability", "probability"],
  ["impact", "impact"],
  ["risk_score", "riskScore"],
  ["status", "riskStatus"],
  ["owner_name", "riskOwner"],
  ["mitigation", "mitigation"],
  ["actions", "riskGridColumnActions"],
] as const;
const DEFAULT_COLUMNS = ["risk", "risk_score", "status", "owner_name", "mitigation", "actions"];
const VIEWPORTS = [{ width: 1600, height: 1000 }, { width: 390, height: 844 }];

type Prefs = {
  visibleColumns: string[];
  columnWidths: Record<string, number>;
  frozenColumns: string[];
  columnOrder: string[];
  sortModel: { colId: string; sort: "asc" | "desc" }[];
  groupBy: string | null;
};
let api: APIRequestContext;
let scratch: Scratch;
let reader: SeededInitiative;
let editor: SeededInitiative;
let cookies: Awaited<ReturnType<BrowserContext["cookies"]>>;

// One disposable account has ppm.manage but card.edit only on the second Initiative.
// Permission responses and risk endpoints are real: the spec never mocks authorization.
test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  scratch = new Scratch(api);
  reader = await scratch.initiative("Risk reader", {
    risks: [{ title: "Synthetic reader risk", probability: 4, impact: 5 }],
  });
  editor = await scratch.initiative("Risk editor", {
    risks: [{ title: "Synthetic editor risk", probability: 3, impact: 4 }],
  });
  const account = await scratch.user("ppm_manager");
  await json(await api.post(`/api/v1/cards/${editor.id}/stakeholders`, {
    data: { user_id: account.id, role: "responsible" },
  }));
  const session = await playwright.request.newContext({ baseURL: BASE_URL });
  try {
    await json(await session.post("/api/v1/auth/login", {
      data: { email: account.email, password: account.password },
    }));
    const me = await json<{ id: string; permissions: Record<string, boolean> }>(
      await session.get("/api/v1/auth/me"),
    );
    expect(me.id).toBe(account.id);
    expect(me.permissions["ppm.manage"]).toBe(true);
    for (const [initiative, canEdit] of [[reader, false], [editor, true]] as const) {
      const permissions = await json<{ effective: { can_edit: boolean } }>(
        await session.get(`/api/v1/cards/${initiative.id}/my-permissions`),
      );
      expect(permissions.effective.can_edit).toBe(canEdit);
    }
    cookies = (await session.storageState()).cookies;
  } finally {
    await session.dispose();
  }
});

test.beforeEach(async ({ page }) => {
  requireDisposableStack();
  await page.context().addCookies(cookies);
  await page.setViewportSize(VIEWPORTS[0]);
});

test.afterAll(async () => {
  try {
    await scratch?.dispose();
  } finally {
    await api?.dispose();
  }
});

async function openRisks(page: Page, initiative: SeededInitiative) {
  await gotoApp(page, `/ppm/${initiative.id}?tab=risks`);
  await expect(page.getByRole("heading", { name: initiative.name, exact: true })).toBeVisible();
  await expect(page.getByRole("grid")).toBeVisible();
  await expect(page.getByRole("gridcell").filter({ hasText: /Synthetic (reader|editor) risk/ })).toHaveCount(1);
}

async function columns(page: Page) {
  const tab = page.getByRole("tab", { name: t("ppm:riskFilterTabColumns"), exact: true });
  if (!(await tab.isVisible())) {
    await page.getByRole("button", { name: t("ppm:riskGridShowFilters"), exact: true }).click();
  }
  await tab.click();
}

const checkbox = (page: Page, key: string) =>
  page.getByRole("checkbox", { name: t(`ppm:${key}`), exact: true });
const header = (page: Page, key: string) =>
  page.getByRole("columnheader").filter({ has: page.getByText(t(`ppm:${key}`), { exact: true }) });
const count = (page: Page, selected: number) =>
  page.getByText(t("ppm:riskGridColumnsSelected", { count: selected }), { exact: true });
const reset = (page: Page) => page.getByTestId("columns-reset-menu-button");
const textButton = (page: Page, label: string) =>
  page.getByRole("button").filter({ hasText: new RegExp(`${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`) });

async function expectColumns(page: Page, readOnly: boolean, selected: number) {
  await expect(count(page, selected)).toBeVisible();
  for (const [id, key] of COLUMNS) {
    await expect(checkbox(page, key)).toHaveCount(readOnly && id === "actions" ? 0 : 1);
  }
  const chooser = page.getByRole("list").filter({ has: checkbox(page, "riskGridColumnRisk") });
  await expect(chooser.getByRole("checkbox")).toHaveCount(readOnly ? 8 : 9); // Includes Select all.
}

async function expectReader(page: Page) {
  for (const name of [t("ppm:addRisk"), t("common:actions.import")]) {
    await expect(textButton(page, name)).toHaveCount(0);
  }
  for (const name of [t("common:actions.edit"), t("common:actions.delete")]) {
    await expect(page.getByRole("grid").getByRole("button", { name, exact: true })).toHaveCount(0);
  }
  // The editor's action header is deliberately blank, so a text lookup cannot prove its absence.
  await expect(page.getByRole("columnheader").filter({ hasText: /^$/ })).toHaveCount(0);
}

async function stored(page: Page): Promise<Prefs> {
  return page.evaluate((key) => JSON.parse(localStorage.getItem(key) ?? "{}"), PREFS_KEY);
}

async function seedPrefs(page: Page, initiative: SeededInitiative, prefs: Partial<Prefs>) {
  await openRisks(page, initiative);
  await page.evaluate(({ key, value }) => localStorage.setItem(key, JSON.stringify(value)), {
    key: PREFS_KEY,
    value: { visibleColumns: DEFAULT_COLUMNS, ...prefs },
  });
  await openRisks(page, initiative);
}

async function chooseReset(page: Page, key: "resetColumns" | "resetWidths") {
  await reset(page).click();
  await page.getByRole("menuitem", { name: t(`common:grid.${key}`), exact: true }).click();
  await expect(page.getByRole("menu")).toBeHidden();
}

for (const viewport of VIEWPORTS) {
  for (const readOnly of [true, false]) {
    const role = readOnly ? "reader" : "editor";
    const defaultCount = readOnly ? 5 : 6;
    const totalCount = readOnly ? 7 : 8;
    test(`${role} ${defaultCount}/${totalCount}: defaults, Select all and Reset columns at ${viewport.width}px`, async ({ page }, testInfo) => {
      await page.setViewportSize(viewport);
      await openRisks(page, readOnly ? reader : editor);
      if (readOnly) await expectReader(page);
      else {
        await expect(textButton(page, t("ppm:addRisk"))).toBeEnabled();
        await expect(textButton(page, t("common:actions.import"))).toBeEnabled();
        if (viewport.width >= 900) {
          for (const name of [t("common:actions.edit"), t("common:actions.delete")]) {
            await expect(page.getByRole("grid").getByRole("button", { name, exact: true })).toBeEnabled();
          }
        }
      }
      await expect(textButton(page, t("common:actions.export"))).toBeEnabled();
      await columns(page);
      await expectColumns(page, readOnly, defaultCount);
      await expect(reset(page)).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath(`risk-${role}-defaults-${viewport.width}.png`) });
      const selectAll = checkbox(page, "riskGridColumnsSelectAll");
      await expect(selectAll).not.toBeChecked();
      await selectAll.check();
      await expect(selectAll).toBeChecked();
      await expectColumns(page, readOnly, totalCount);
      await reset(page).click();
      await expect(page.getByRole("menuitem", { name: t("common:grid.resetWidths"), exact: true })).toBeDisabled();
      await page.screenshot({ path: testInfo.outputPath(`risk-${role}-select-all-reset-menu-${viewport.width}.png`) });
      await page.getByRole("menuitem", { name: t("common:grid.resetColumns"), exact: true }).click();
      await expectColumns(page, readOnly, defaultCount);
      await expect(reset(page)).toHaveCount(0);
      await openRisks(page, readOnly ? reader : editor);
      await columns(page);
      await expectColumns(page, readOnly, defaultCount);
    });
  }
}

test("legacy editor preferences without widths cannot expose Actions to a reader", async ({ page }) => {
  await seedPrefs(page, reader, {
    visibleColumns: DEFAULT_COLUMNS,
    frozenColumns: ["actions", "risk"],
    columnOrder: ["actions", "status", "risk"],
  });
  await expectReader(page);
  await columns(page);
  await expectColumns(page, true, 5);
  await checkbox(page, "riskGridColumnsSelectAll").check();
  await chooseReset(page, "resetColumns");
  await expectReader(page);
  await expectColumns(page, true, 5);
  expect((await stored(page)).visibleColumns).toContain("actions");
});

test("switching between initiatives keeps the editor layout and stored widths in this browser", async ({ page }) => {
  const widths = { risk: 360, status: 140, actions: 90 };
  await seedPrefs(page, editor, { visibleColumns: [...DEFAULT_COLUMNS, "probability"], columnWidths: widths });
  await columns(page);
  await expectColumns(page, false, 7);
  await openRisks(page, reader);
  await expectReader(page);
  await columns(page);
  await expectColumns(page, true, 6);
  await checkbox(page, "impact").check();
  await openRisks(page, editor);
  await columns(page);
  await expectColumns(page, false, 8);
  expect((await stored(page)).columnWidths).toEqual(widths);
  await expect(checkbox(page, "riskGridColumnActions")).toBeChecked();
});

for (const [readOnly, gesture] of [[true, "drag"], [false, "double-click"]] as const) {
  test(`${readOnly ? "reader" : "editor"} ${gesture} sizing persists after reload`, async ({ page }) => {
    const initiative = readOnly ? reader : editor;
    await openRisks(page, initiative);
    const riskHeader = header(page, "riskGridColumnRisk");
    await expect(riskHeader).toBeVisible();
    const box = await riskHeader.boundingBox();
    expect(box).not.toBeNull();
    const edge = { x: box!.x + box!.width - 2, y: box!.y + box!.height / 2 };
    if (gesture === "drag") {
      await page.mouse.move(edge.x, edge.y);
      await page.mouse.down();
      await page.mouse.move(edge.x + 80, edge.y, { steps: 8 });
      await page.mouse.up();
    } else await page.mouse.dblclick(edge.x, edge.y);
    await expect.poll(async () => (await stored(page)).columnWidths?.risk ?? 0).toBeGreaterThan(0);
    const width = (await stored(page)).columnWidths.risk;
    expect(width).not.toBe(Math.round(box!.width));
    await openRisks(page, initiative);
    await expect.poll(async () => Math.round((await riskHeader.boundingBox())?.width ?? 0)).toBe(width);
    if (readOnly) await expectReader(page);
  });
}

for (const key of ["resetWidths", "resetColumns"] as const) {
  test(`${key} preserves the independent layout, filters, sorting, grouping and frozen columns`, async ({ page }, testInfo) => {
    const layout = {
      visibleColumns: [...DEFAULT_COLUMNS, "probability"],
      columnWidths: { risk: 360, status: 140 },
      frozenColumns: ["risk"],
      columnOrder: ["risk", "status", "risk_score", "owner_name", "mitigation", "probability", "impact"],
      sortModel: [{ colId: "status", sort: "asc" as const }],
      groupBy: "status",
    };
    await seedPrefs(page, reader, layout);
    await page.getByRole("textbox", { name: t("ppm:riskFilterSectionSearch"), exact: true }).fill("Synthetic reader");
    await columns(page);
    await reset(page).click();
    await expect(page.getByRole("menuitem", { name: t("common:grid.resetColumns"), exact: true })).toBeEnabled();
    await expect(page.getByRole("menuitem", { name: t("common:grid.resetWidths"), exact: true })).toBeEnabled();
    await page.screenshot({ path: testInfo.outputPath(`risk-reader-${key}-desktop-1600.png`) });
    await page.getByRole("menuitem", { name: t(`common:grid.${key}`), exact: true }).click();
    const prefs = await stored(page);
    expect(prefs.columnWidths).toEqual(key === "resetWidths" ? {} : layout.columnWidths);
    expect(new Set(prefs.visibleColumns)).toEqual(new Set(key === "resetColumns" ? DEFAULT_COLUMNS : layout.visibleColumns));
    for (const field of ["frozenColumns", "columnOrder", "sortModel", "groupBy"] as const) {
      expect(prefs[field]).toEqual(layout[field]);
    }
    await expectColumns(page, true, key === "resetColumns" ? 5 : 6);
    await reset(page).click();
    await expect(page.getByRole("menuitem", { name: t(`common:grid.${key}`), exact: true })).toBeDisabled();
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: t("ppm:riskFilterTabFilters"), exact: true }).click();
    await expect(page.getByRole("textbox", { name: t("ppm:riskFilterSectionSearch"), exact: true })).toHaveValue("Synthetic reader");
    await expectReader(page);
    await openRisks(page, reader);
    expect((await stored(page)).columnWidths).toEqual(prefs.columnWidths);
    expect((await stored(page)).visibleColumns).toEqual(prefs.visibleColumns);
  });
}

test("reader can export but risk writes are refused by the actual API", async ({ page }) => {
  await openRisks(page, reader);
  await expectReader(page);
  const download = page.waitForEvent("download");
  await textButton(page, t("common:actions.export")).click();
  expect((await download).suggestedFilename()).toMatch(/\.xlsx$/);
  const risks = await json<{ id: string; title: string }[]>(await page.request.get(`${apiBase(reader.id)}/risks`));
  expect(risks).toHaveLength(1);
  const risk = risks[0];
  expect((await page.request.post(`${apiBase(reader.id)}/risks`, {
    data: { title: "Unauthorized synthetic risk", probability: 1, impact: 1 },
  })).status()).toBe(403);
  expect((await page.request.patch(`/api/v1/ppm/risks/${risk.id}`, { data: { title: "Unauthorized edit" } })).status()).toBe(403);
  expect((await page.request.delete(`/api/v1/ppm/risks/${risk.id}`)).status()).toBe(403);
  const unchanged = await json<{ id: string; title: string }[]>(await page.request.get(`${apiBase(reader.id)}/risks`));
  expect(unchanged.map(({ id, title }) => ({ id, title }))).toEqual([{ id: risk.id, title: risk.title }]);
});
