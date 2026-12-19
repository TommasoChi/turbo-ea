/**
 * The Building cost report: the first tab of `/ppm` and the same page at
 * `/reports/build-cost`. KPI tiles (Total ERP among them) plus the earned-value row
 * (CPI, EAC, Variance at completion, each with an (i)), the Provider and per-initiative
 * charts, an initiative list that a chart click filters, the Radar and Table views, a
 * fiscal-year Time Travel, an "All cards" scope, field filters and the empty message.
 *
 * The demo seed holds Initiatives with lines of its own, so a test scopes the
 * report to its throwaway Initiatives (through "All cards") before it reads a
 * tile. Needs an isolated demo stack (`scripts/e2e/docker-e2e.sh`): it creates
 * cards and edits the PML financial fields for the Provider donut test.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { captureProfile } from "./archimate-profile-support";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import {
  apiBase,
  chartTexts,
  clickChartText,
  installChartTextProbe,
  json,
  precedes,
  requireDisposableStack,
  Scratch,
  SEED_DATES,
  type SeededInitiative,
  warmUp,
} from "./ppm-support";

const BUSINESS_VALUE = "Business Value";
const HIGH = "High";

let api: APIRequestContext;
let scratch: Scratch;
let current: number;
let previous: number;
let a: SeededInitiative;
let b: SeededInitiative;
let empty: SeededInitiative;

/** A date inside fiscal year `fy`, whatever month the workspace's fiscal year starts in. */
const dateIn = (fy: number, startMonth: number) =>
  startMonth === 1 ? `${fy}-06-15` : `${fy - 1}-${String(startMonth).padStart(2, "0")}-15`;

test.beforeAll(async ({ playwright, browser }) => {
  test.setTimeout(180_000);
  requireDisposableStack();
  api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  scratch = new Scratch(api);
  const served = await json<{ current_fiscal_year: number; fiscal_year_start: number }>(
    await api.get("/api/v1/reports/ppm/build-cost?page_size=1"),
  );
  current = served.current_fiscal_year;
  previous = current - 1;
  const now = dateIn(current, served.fiscal_year_start);
  const before = dateIn(previous, served.fiscal_year_start);

  a = await scratch.initiative("Build cost A", {
    attributes: { ...SEED_DATES, businessValue: "high", projectID: "E2E-BC-A" },
    budgets: [
      { fiscal_year: current, category: "capex", description: "Platform", amount: 40000 },
      { fiscal_year: previous, category: "capex", description: "Old build", amount: 6000 },
    ],
    costs: [
      { budget: 0, description: "Run", category: "capex", actual: 6000, erp: 5000, date: now },
      { budget: 0, description: "Run two", category: "capex", actual: 4000, erp: 1000, date: now },
      { budget: 1, description: "Old", category: "capex", actual: 2000, erp: 500, date: before },
    ],
  });
  b = await scratch.initiative("Build cost B", {
    attributes: { ...SEED_DATES, businessValue: "low" },
    budgets: [{ fiscal_year: current, category: "capex", description: "Side", amount: 8000 }],
  });
  empty = await scratch.initiative("Build cost empty");
  await warmUp(browser, "/ppm", t("ppm:buildCost.toolbar.scopeAll"));
});

test.afterAll(async () => {
  await scratch.dispose();
  await api.dispose();
});

const heading = (page: Page) => page.getByRole("heading", { name: t("ppm:buildCost.title") });

/** The KPI tile titled `label`: its Paper, which holds the figure. */
const tile = (page: Page, label: string) =>
  page
    .getByText(label, { exact: true })
    .locator(
      "xpath=ancestor::div[contains(concat(' ', normalize-space(@class), ' '), ' MuiPaper-root ')][1]",
    );

async function openReport(page: Page, path = "/ppm") {
  await gotoApp(page, path);
  await expect(heading(page)).toBeVisible();
  await expect(
    page.getByRole("button", { name: t("ppm:buildCost.toolbar.scopeAll") }),
  ).toBeVisible();
}

/** Narrow the report to the Initiatives `names` through the "All cards" picker. */
async function scopeTo(page: Page, names: string[], search: string) {
  await page.getByRole("button", { name: t("ppm:buildCost.toolbar.scopeAll") }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByPlaceholder(t("common:cardScope.searchPlaceholder")).fill(search);
  for (const name of names) await dialog.getByRole("checkbox", { name }).click();
  await dialog
    .getByRole("button", { name: t("common:cardScope.apply", { count: names.length }) })
    .click();
  await expect(dialog).toBeHidden();
  await expect(
    page.getByRole("button", {
      name: t("ppm:buildCost.toolbar.scopeCount", { count: names.length }),
    }),
  ).toBeVisible();
}

test("opens on Building cost at /ppm and /ppm?tab=ea-delivery, and Portfolio writes tab=portfolio", async ({
  page,
}) => {
  const buildCostTab = page.getByRole("tab", { name: t("ppm:tabs.buildCost") });
  await openReport(page, "/ppm");
  await expect(buildCostTab).toHaveAttribute("aria-selected", "true");
  await openReport(page, "/ppm?tab=ea-delivery");
  await expect(buildCostTab).toHaveAttribute("aria-selected", "true");

  await page.getByRole("tab", { name: t("ppm:tabs.portfolio") }).click();
  await expect(page).toHaveURL(/[?&]tab=portfolio/);
  await expect(page.getByText(t("ppm:totalInitiatives"), { exact: true })).toBeVisible();
  await expect(heading(page)).toHaveCount(0);

  await page.reload();
  await expect(page.getByText(t("ppm:totalInitiatives"), { exact: true })).toBeVisible();
  await buildCostTab.click();
  await expect(page).not.toHaveURL(/tab=/);
  await expect(heading(page)).toBeVisible();
});

for (const mode of ["light", "dark"] as const) {
  test(`lists Building Cost then Running Cost under Reports Cost & Licensing, and Building Cost opens its report in ${mode}`, async ({
    page,
  }, info) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await gotoApp(page, "/");
    await page
      .getByRole("button", { name: t("nav:reports") })
      .first()
      .click();
    await page.getByRole("menuitem", { name: t("nav:reports.costLicensing") }).click();
    const running = page.getByRole("menuitem", { name: t("nav:reports.cost") });
    const build = page.getByRole("menuitem", { name: t("nav:reports.buildCost") });
    await expect(running).toBeVisible();
    await expect(build).toBeVisible();
    expect(await precedes(build, running)).toBe(true);
    await page.screenshot({ path: info.outputPath(`reports-cost-licensing-menu-${mode}-desktop.png`) });
    await build.click();
    await expect(page).toHaveURL(/\/reports\/build-cost$/);
    await expect(heading(page)).toBeVisible();
    await expect(
      page.getByRole("button", { name: t("ppm:buildCost.toolbar.scopeAll") }),
    ).toBeVisible();
  });
}

test("shows the tiles of a scoped Initiative as its lines add up", async ({ page }) => {
  await openReport(page);
  await scopeTo(page, [a.name], a.name);
  await expect(tile(page, t("ppm:buildCost.tiles.initiatives"))).toContainText("1");
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/40k/);
  await expect(tile(page, t("ppm:buildCost.tiles.cost"))).toContainText(/10k/);
  await expect(tile(page, t("ppm:buildCost.tiles.erp"))).toContainText(/6k/);
  await expect(tile(page, t("ppm:buildCost.tiles.budgetUsed"))).toContainText("25%");
  await expect(tile(page, t("ppm:buildCost.tiles.remainingBudget"))).toContainText(/30k/);
  await expect(tile(page, t("ppm:buildCost.tiles.overBudget"))).toContainText("0");
  // The Initiative's line of the previous year is not in this year's figures.
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).not.toContainText(/46k/);
  await expect(tile(page, t("ppm:buildCost.tiles.erp"))).not.toContainText(/6[.,]5k/);
});

test("narrows the tiles with a field filter", async ({ page }) => {
  await openReport(page);
  await scopeTo(page, [a.name, b.name], "E2E Build cost");
  await expect(tile(page, t("ppm:buildCost.tiles.initiatives"))).toContainText("2");
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/48k/);

  await page
    .getByRole("button", { name: t("reports:portfolio.typeFilters", { type: "Initiative" }) })
    .click();
  await page.getByRole("combobox", { name: BUSINESS_VALUE }).click();
  await page.getByRole("option", { name: HIGH, exact: true }).click();
  await expect(tile(page, t("ppm:buildCost.tiles.initiatives"))).toContainText("1");
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/40k/);
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).not.toContainText(/48k/);
});

test("shows the earned-value row with its three tiles, the lifetime caption and an opening (i)", async ({
  page,
}) => {
  await openReport(page);
  await scopeTo(page, [a.name], a.name);
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/40k/);

  for (const kind of ["cpi", "eac", "vac"] as const) {
    await expect(tile(page, t(`ppm:buildCost.ev.${kind}`))).toBeVisible();
  }
  await expect(page.getByText(t("ppm:buildCost.ev.lifetime"))).toBeVisible();

  // the row does not follow the fiscal year: stepping back leaves it on screen
  await page.getByRole("button", { name: t("common:fiscalYearTimeTravel.previous") }).click();
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/6k/);
  await expect(tile(page, t("ppm:buildCost.ev.cpi"))).toBeVisible();
  await expect(page.getByText(t("ppm:buildCost.ev.lifetime"))).toBeVisible();

  const info = page.getByRole("button", { name: t("ppm:buildCost.ev.cpi") });
  await info.click();
  const dialog = page.getByRole("dialog", { name: t("ppm:buildCost.ev.cpi") });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(t("ppm:buildCost.ev.cpiHelp"))).toBeVisible();
  await expect(dialog.getByText(t("ppm:buildCost.ev.example"))).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  await page.getByRole("button", { name: t("ppm:buildCost.ev.eac") }).click();
  await expect(
    page.getByRole("dialog", { name: t("ppm:buildCost.ev.eac") }).getByText(
      t("ppm:buildCost.ev.eacHelp"),
    ),
  ).toBeVisible();
});

test("changes the figures when the fiscal year is stepped back and forward", async ({ page }) => {
  await openReport(page);
  await scopeTo(page, [a.name], a.name);
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/40k/);

  await page.getByRole("button", { name: t("common:fiscalYearTimeTravel.previous") }).click();
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/6k/);
  await expect(tile(page, t("ppm:buildCost.tiles.cost"))).toContainText(/2k/);
  await expect(tile(page, t("ppm:buildCost.tiles.erp"))).toContainText(/500/);
  await expect(tile(page, t("ppm:buildCost.tiles.budgetUsed"))).toContainText("33%");

  await page.getByRole("button", { name: t("common:fiscalYearTimeTravel.next") }).click();
  await expect(tile(page, t("ppm:buildCost.tiles.budget"))).toContainText(/40k/);
  await expect(tile(page, t("ppm:buildCost.tiles.cost"))).toContainText(/10k/);
  await expect(tile(page, t("ppm:buildCost.tiles.erp"))).toContainText(/6k/);
});

for (const mode of ["light", "dark"] as const) {
  test(`changes the parent-Provider donut's centre total when a legend entry is toggled in ${mode}`, async ({
    page,
  }, info) => {
    test.setTimeout(120_000);
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    const settings = "/api/v1/settings/pml/financial-fields";
    const configs = await json<Record<"budget" | "cost_item", { fields: Record<string, unknown>[] }>>(
      await api.get(settings),
    );
    const own = new Scratch(api);
    let budgetChanged = false;
    let costChanged = false;
    try {
      const first = await own.card("Provider", "E2E Alpha");
      const second = await own.card("Provider", "E2E Beta");
      const originKey = "e2eBuildCost" + first.replaceAll("-", "");
      budgetChanged = true;
      await json(
        await api.put(`${settings}/budget`, {
          data: {
            ...configs.budget,
            fields: [
              ...configs.budget.fields,
              {
                key: originKey,
                label: "E2E Build cost Provider",
                kind: "card_reference",
                card_type: "Provider",
              },
            ],
          },
        }),
      );
      costChanged = true;
      await json(
        await api.put(`${settings}/cost_item`, {
          data: {
            ...configs.cost_item,
            provider_source: { budget_field_key: originKey, allow_child_selection: false },
          },
        }),
      );
      const served = await json<{ fiscal_year_start: number }>(
        await api.get("/api/v1/reports/ppm/build-cost?page_size=1"),
      );
      const date = dateIn(current, served.fiscal_year_start);
      const split = await own.initiative("Build cost providers");
      const lines: [string, string, number][] = [
        [first, "Alpha line", 6000],
        [second, "Beta line", 4000],
      ];
      for (const [provider, description, actual] of lines) {
        const budget = await json<{ id: string }>(
          await api.post(`${apiBase(split.id)}/budgets`, {
            data: {
              fiscal_year: current,
              category: "capex",
              description,
              amount: 9000,
              field_values: { [originKey]: provider },
            },
          }),
        );
        await json(
          await api.post(`${apiBase(split.id)}/costs`, {
            data: { budget_line_id: budget.id, description, category: "capex", actual, date },
          }),
        );
      }

      await installChartTextProbe(page);
      await openReport(page);
      await scopeTo(page, [split.name], split.name);
      const title = t("ppm:buildCost.charts.parentTitle");
      const donut = page.getByRole("img", { name: title });
      const centre = async () =>
        [...(await chartTexts(page, title))]
          .reverse()
          .find((hit) => /^[^\w\s]?\d+(\.\d+)?[kM]$/.test(hit.text))?.text;
      await expect.poll(centre).toMatch(/10k$/);
      await captureProfile(page, info, `build-cost-donut-all-${mode}`, donut, { reveal: () => donut.scrollIntoViewIfNeeded() });
      // the legend truncates a long name to 120 px, so the providers carry short names
      await clickChartText(page, donut, title, "E2E Alpha");
      await expect.poll(centre).toMatch(/4k$/);
      await captureProfile(page, info, `build-cost-donut-legend-hidden-${mode}`, donut, { reveal: () => donut.scrollIntoViewIfNeeded() });
      await clickChartText(page, donut, title, "E2E Alpha");
      await expect.poll(centre).toMatch(/10k$/);
      await captureProfile(page, info, `build-cost-donut-restored-${mode}`, donut, { reveal: () => donut.scrollIntoViewIfNeeded() });
    } finally {
      try {
        if (costChanged)
          await json(await api.put(`${settings}/cost_item`, { data: configs.cost_item }));
      } finally {
        try {
          // the budget field is populated until the scratch cards are gone, and the API refuses to drop a populated field
          await own.dispose();
        } finally {
          if (budgetChanged)
            await json(await api.put(`${settings}/budget`, { data: configs.budget }));
        }
      }
    }
  });
}

/** The Radar view of the report, scoped to the two throwaway Initiatives. */
async function openRadar(page: Page) {
  await openReport(page);
  await scopeTo(page, [a.name, b.name], "E2E Build cost");
  await page.getByRole("button", { name: t("ppm:buildCost.radar.viewLabel") }).click();
  for (const title of ["titleWhere", "titleHow"] as const) {
    await expect(page.getByRole("img", { name: t(`ppm:buildCost.radar.${title}`) })).toBeVisible();
  }
}

const radarNote = (page: Page, key: "min" | "max") =>
  page
    .getByText(t(`ppm:buildCost.radar.${key}`, { spoke: "", value: "" }).trim(), { exact: false })
    .first();

test("opens the Radar view from the toggle and both radars draw a canvas", async ({ page }) => {
  await openRadar(page);
  for (const title of ["titleWhere", "titleHow"] as const) {
    const chart = page.getByRole("img", { name: t(`ppm:buildCost.radar.${title}`) });
    await expect(chart.locator("canvas").first()).toBeVisible();
  }
  await expect(radarNote(page, "min")).toBeVisible();
  await expect(radarNote(page, "max")).toBeVisible();
  // the chart view's own charts are gone
  await expect(page.getByText(t("ppm:buildCost.charts.parentTitle"), { exact: true })).toHaveCount(
    0,
  );
});

test("changes the radar and its Min / Max text when the spoke field changes", async ({ page }) => {
  await openRadar(page);
  const spoke = page.getByRole("combobox", { name: t("ppm:buildCost.radar.spokeField") }).first();
  const notes = async () => [
    await radarNote(page, "min").innerText(),
    await radarNote(page, "max").innerText(),
  ];
  const before = await notes();
  const current = (await spoke.innerText()).trim();

  await spoke.click();
  const options = page.getByRole("option");
  const names = (await options.allInnerTexts()).map((n) => n.trim());
  const other = names.find((n) => n && n !== current);
  expect(other, "the spoke field offers a second choice").toBeDefined();
  await options.filter({ hasText: other! }).first().click();

  await expect(spoke).toHaveText(other!);
  await expect.poll(notes).not.toEqual(before);
  // the second radar follows the same spoke field
  await expect(
    page.getByRole("combobox", { name: t("ppm:buildCost.radar.spokeField") }).nth(1),
  ).toHaveText(other!);
});

test("hides a series of Radar 1 on a legend click and restores it on a second click", async ({
  page,
}) => {
  const own = new Scratch(api);
  try {
    const date = dateIn(current, (await json<{ fiscal_year_start: number }>(
      await api.get("/api/v1/reports/ppm/build-cost?page_size=1"),
    )).fiscal_year_start);
    const both = await own.initiative("Build cost radar both", {
      attributes: { ...SEED_DATES, businessValue: "medium" },
      budgets: [
        { fiscal_year: current, category: "capex", description: "Cap", amount: 10000 },
        { fiscal_year: current, category: "opex", description: "Op", amount: 5000 },
      ],
      costs: [
        { budget: 0, description: "Cap run", category: "capex", actual: 6000, date },
        { budget: 1, description: "Op run", category: "opex", actual: 2000, date },
      ],
    });
    await installChartTextProbe(page);
    await openReport(page);
    await scopeTo(page, [a.name, b.name, both.name], "E2E Build cost");
    await page.getByRole("button", { name: t("ppm:buildCost.radar.viewLabel") }).click();
    const title = t("ppm:buildCost.radar.titleWhere");
    const chart = page.getByRole("img", { name: title });
    await expect(chart).toBeVisible();
    await expect(page.getByText(t("ppm:buildCost.radar.fewSpokes"))).toHaveCount(0);

    const notes = async () => [
      await radarNote(page, "min").innerText(),
      await radarNote(page, "max").innerText(),
    ];
    await expect.poll(async () => (await chartTexts(page, title)).length).toBeGreaterThan(0);
    const all = await notes();

    await clickChartText(page, chart, title, t("ppm:capex"));
    await expect.poll(notes).not.toEqual(all);
    await clickChartText(page, chart, title, t("ppm:capex"));
    await expect.poll(notes).toEqual(all);
  } finally {
    await own.dispose();
  }
});

const budgetLegend = () => [
  t("ppm:buildCost.charts.budget"),
  t("ppm:buildCost.charts.cost"),
  t("ppm:buildCost.charts.erp"),
];

test("draws Budget vs Cost vs ERP per initiative, and has no Group by or invoice chart", async ({
  page,
}) => {
  await installChartTextProbe(page);
  await openReport(page);
  await scopeTo(page, [a.name, b.name], "E2E Build cost");
  const title = t("ppm:buildCost.charts.perInitiativeTitle");
  const chart = page.getByRole("img", { name: title });
  await expect(chart).toBeVisible();
  await expect(chart.locator("canvas").first()).toBeVisible();
  await expect
    .poll(async () => (await chartTexts(page, title)).map((hit) => hit.text))
    .toEqual(expect.arrayContaining(budgetLegend()));
  // full width: wider than a chart that shares its row
  const wide = (await chart.boundingBox())!;
  const parent = (await page
    .getByRole("img", { name: t("ppm:buildCost.charts.parentTitle") })
    .boundingBox())!;
  expect(wide.width).toBeGreaterThan(parent.width * 1.5);

  // retired: the Group by control and the invoice charts (their keys are gone, so the words)
  await expect(page.getByRole("combobox", { name: /group by/i })).toHaveCount(0);
  await expect(page.getByText(/invoiced/i)).toHaveCount(0);
  await expect(page.getByText(/over the fiscal year/i)).toHaveCount(0);
});

test("filters the initiative list on a bar click and clears it with the chip", async ({ page }) => {
  await installChartTextProbe(page);
  await openReport(page);
  await scopeTo(page, [a.name, b.name], "E2E Build cost");
  const list = page.getByRole("region", { name: t("ppm:buildCost.list.title"), exact: true });
  await expect(list.getByRole("link", { name: a.name })).toBeVisible();
  await expect(list.getByRole("link", { name: b.name })).toBeVisible();
  await expect(list.getByRole("columnheader", { name: t("ppm:buildCost.charts.erp") })).toBeVisible();

  // A holds the cost, so its bars come first. The chart is a canvas: read where it drew
  // A's name (the bars are centred on it) and its $0 tick (the bars stand on that line).
  const title = t("ppm:buildCost.charts.perInitiativeTitle");
  const chart = page.getByRole("img", { name: title });
  const suffix = a.name.split(" ").pop()!;
  const layout = async () => {
    const hits = [...(await chartTexts(page, title))].reverse();
    const label = hits.find((hit) => hit.text.includes(suffix));
    const zero = hits.find((hit) => /^\D{0,2}0$/.test(hit.text));
    return label && zero ? { x: label.x, y: zero.y } : undefined;
  };
  await expect.poll(layout).toBeDefined();
  const chip = list.getByRole("button", {
    name: t("ppm:buildCost.list.filteredBy", { label: a.name }),
  });
  // The Cost bar stands left of its category's centre. A click that misses selects
  // nothing, so read the layout afresh and try a few heights until the list is filtered.
  await expect(async () => {
    const at = (await layout())!;
    for (const [dx, dy] of [
      [-14, 15],
      [-14, 25],
      [-12, 10],
    ]) {
      const position = { x: at.x + dx, y: at.y - dy };
      await chart.hover({ position });
      await chart.click({ position });
      // a second click on the same bar would clear the selection, so wait for the chip
      if (await chip.waitFor({ timeout: 1500 }).then(() => true, () => false)) return;
    }
    await expect(chip).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 30_000 });

  await expect(chip).toBeVisible();
  await expect(list.getByRole("link", { name: a.name })).toBeVisible();
  await expect(list.getByRole("link", { name: b.name })).toHaveCount(0);

  await chip.getByTestId("CancelIcon").click();
  await expect(chip).toHaveCount(0);
  await expect(list.getByRole("link", { name: b.name })).toBeVisible();
});

test("keeps Radial axes and Measure in step on both radars, with Series and Scale of their own", async ({
  page,
}) => {
  await openRadar(page);
  const field = (name: string, n: number) =>
    page.getByRole("combobox", { name: new RegExp(`^${name}`) }).nth(n);
  const spoke = (n: number) => field(t("ppm:buildCost.radar.spokeField"), n);
  const measure = (n: number) => field(t("ppm:buildCost.radar.measure"), n);
  const series = (n: number) => field(t("ppm:buildCost.radar.series"), n);
  const scale = (n: number) => field(t("ppm:buildCost.radar.scale"), n);

  // Measure, changed on Radar 2, reaches Radar 1 ...
  await measure(1).click();
  await page.getByRole("option", { name: t("ppm:buildCost.charts.budget"), exact: true }).click();
  await expect(measure(1)).toHaveText(t("ppm:buildCost.charts.budget"));
  await expect(measure(0)).toHaveText(t("ppm:buildCost.charts.budget"));
  // ... and changed on Radar 1, reaches Radar 2
  await measure(0).click();
  await page.getByRole("option", { name: t("ppm:buildCost.charts.erp"), exact: true }).click();
  await expect(measure(0)).toHaveText(t("ppm:buildCost.charts.erp"));
  await expect(measure(1)).toHaveText(t("ppm:buildCost.charts.erp"));

  const pick = async (box: Locator) => {
    const current = (await box.innerText()).trim();
    await box.click();
    const options = page.getByRole("option");
    const other = (await options.allInnerTexts())
      .map((n) => n.trim())
      .find((n) => n && n !== current);
    expect(other, "a second choice").toBeDefined();
    await options.filter({ hasText: other! }).first().click();
    return other!;
  };
  // Radial axes, both ways
  const viaTwo = await pick(spoke(1));
  await expect(spoke(1)).toHaveText(viaTwo);
  await expect(spoke(0)).toHaveText(viaTwo);
  const viaOne = await pick(spoke(0));
  await expect(spoke(0)).toHaveText(viaOne);
  await expect(spoke(1)).toHaveText(viaOne);

  // Series and Scale belong to one radar each
  const seriesOne = (await series(0).innerText()).trim();
  const seriesTwo = await pick(series(1));
  await expect(series(1)).toHaveText(seriesTwo);
  await expect(series(0)).toHaveText(seriesOne);
  await scale(1).click();
  await page
    .getByRole("option", { name: t("ppm:buildCost.radar.scaleSubtotal"), exact: true })
    .click();
  await expect(scale(1)).toHaveText(t("ppm:buildCost.radar.scaleSubtotal"));
  await expect(scale(0)).toHaveText(t("ppm:buildCost.radar.scaleTotal"));
  // the shared selectors did not move
  await expect(measure(0)).toHaveText(t("ppm:buildCost.charts.erp"));
  await expect(spoke(1)).toHaveText(viaOne);
});

test("lists the initiatives with Name, ID and every Initiative field in the Table view", async ({
  page,
}) => {
  await openReport(page);
  await scopeTo(page, [a.name, b.name], "E2E Build cost");
  await page.getByRole("button", { name: t("reports:shell.tableView") }).click();

  const table = page.getByRole("region", { name: t("ppm:buildCost.list.title"), exact: true });
  await expect(table).toBeVisible();
  for (const name of [
    t("ppm:buildCost.list.name"),
    t("ppm:buildCost.table.id"),
    BUSINESS_VALUE,
    new RegExp(t("ppm:erp")),
  ]) {
    await expect(table.getByRole("columnheader", { name }).first()).toBeVisible();
  }
  // more than Name, ID and one field: the whole Initiative type
  expect(await table.getByRole("columnheader").count()).toBeGreaterThan(6);

  const rowA = table.getByRole("row").filter({ has: page.getByRole("link", { name: a.name }) });
  await expect(rowA).toHaveCount(1);
  await expect(rowA).toContainText("E2E-BC-A");
  await expect(rowA).toContainText(HIGH);
  await expect(rowA).toContainText(/6[,.\s]?500/);
  await expect(
    table.getByRole("row").filter({ has: page.getByRole("link", { name: b.name }) }),
  ).toHaveCount(1);
  // the charts give way to the table
  await expect(
    page.getByText(t("ppm:buildCost.charts.perInitiativeTitle"), { exact: true }),
  ).toHaveCount(0);

  await rowA.getByRole("link", { name: a.name }).click();
  await expect(page).toHaveURL(/\/cards\//);
});

test("shows the empty message for a scope with no line", async ({ page }) => {
  await openReport(page);
  await scopeTo(page, [empty.name], empty.name);
  await expect(page.getByText(t("ppm:buildCost.empty"))).toBeVisible();
  await expect(page.getByText(t("ppm:buildCost.tiles.budget"), { exact: true })).toHaveCount(0);
  await expect(page.getByText(t("ppm:buildCost.charts.parentTitle"), { exact: true })).toHaveCount(
    0,
  );
});

test("offers a retry when the report cannot be loaded", async ({ page }) => {
  const pattern = "**/api/v1/reports/ppm/build-cost*";
  await page.route(pattern, (route) => route.fulfill({ status: 500, json: { detail: "boom" } }));
  await gotoApp(page, "/ppm");
  await expect(page.getByText(t("ppm:buildCost.loadError"))).toBeVisible();
  await expect(page.getByText(t("ppm:buildCost.tiles.budget"), { exact: true })).toHaveCount(0);

  await page.unroute(pattern);
  await page.getByRole("button", { name: t("common:actions.retry") }).click();
  await expect(page.getByText(t("ppm:buildCost.loadError"))).toHaveCount(0);
  await expect(page.getByText(t("ppm:buildCost.tiles.budget"), { exact: true })).toBeVisible();
});

test.describe("signed in as the viewer", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });

  test("sees the empty message and no amount, and the API returns no line", async ({
    page,
    request,
  }) => {
    await openReport(page);
    await expect(page.getByText(t("ppm:buildCost.empty"))).toBeVisible();
    await expect(page.getByText(t("ppm:buildCost.tiles.budget"), { exact: true })).toHaveCount(0);

    const body = await json<{ rows: unknown[]; initiatives: unknown[] }>(
      await request.get("/api/v1/reports/ppm/build-cost"),
    );
    expect(body.rows).toEqual([]);
    expect(body.initiatives).toEqual([]);
  });
});
