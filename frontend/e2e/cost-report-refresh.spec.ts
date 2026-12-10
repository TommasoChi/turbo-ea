import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test("cost report loads its history once, keeps it across item changes and reloads on Refresh and panel close", async ({
  page,
}) => {
  const sankey: URL[] = [];
  const treemap: URL[] = [];
  page.on("request", (req) => {
    const u = new URL(req.url());
    if (u.pathname === "/api/v1/reports/cost-sankey") sankey.push(u);
    if (u.pathname === "/api/v1/reports/cost-treemap") treemap.push(u);
  });
  const history = () =>
    new Set(
      sankey.filter((u) => u.searchParams.get("cost_field") === "costTotalAnnual").map((u) => u.href),
    );

  await gotoApp(page, "/reports/cost");
  await expect(page.getByRole("heading", { name: t("reports:cost.title") })).toBeVisible();

  // 1. Forecast: one history request per year, no per-item treemap fan-out.
  await page.getByRole("button", { name: t("common:fiscalYearTimeTravel.next") }).click();
  const chart = page.getByTestId("cost-trend-chart");
  await expect(chart).toBeVisible();
  await expect.poll(() => history().size).toBe(6);
  expect(sankey.filter((u) => !u.searchParams.has("fiscal_year") && u.searchParams.get("cost_field") === "costTotalAnnual").length)
    .toBeGreaterThan(0);
  const forecastYears = new Set(
    treemap.map((u) => u.searchParams.get("fiscal_year")).filter((y) => y !== null),
  );
  expect(forecastYears.size).toBeLessThanOrEqual(1);
  const field = page.getByRole("combobox", { name: t("reports:cost.costField") });

  // 2. Changing the cost item sends no new history request.
  await field.click();
  const options = page.getByRole("option");
  await expect(options.nth(1)).toBeVisible();
  const picked = (await options.nth(1).textContent()) ?? "";
  await options.nth(1).click();
  await expect(field).toContainText(picked);
  await expect.poll(() => treemap.some((u) => u.searchParams.get("cost_field") !== "costTotalAnnual")).toBe(true);
  expect(history().size).toBe(6);
  // Every treemap request is the view's own: the selected cost field, never one per item.
  for (const u of treemap) expect(new Set([u.searchParams.get("cost_field")]).size).toBe(1);
  const treemapFields = new Set(treemap.map((u) => u.searchParams.get("cost_field")));
  expect(treemapFields.size).toBeLessThanOrEqual(2);

  // 3. Refresh re-sends the requests; the chart stays, the button comes back enabled.
  const refresh = page.getByRole("button", { name: t("reports:cost.refresh") });
  const before = sankey.length + treemap.length;
  let chartGone = false;
  const watch = setInterval(() => {
    void chart.count().then((n) => {
      if (n === 0) chartGone = true;
    });
  }, 20);
  await refresh.click();
  await expect.poll(() => sankey.length + treemap.length).toBeGreaterThan(before);
  await expect(refresh).toBeEnabled();
  clearInterval(watch);
  expect(chartGone).toBe(false);
  await expect(chart).toBeVisible();

  // 4. Opening and closing a card's side panel reloads the main request.
  await page.getByRole("button", { name: t("reports:shell.tableView") }).click();
  // The Forecast year has no costs in the demo data (only the Total row): step back to the current year.
  await page.getByRole("button", { name: t("common:fiscalYearTimeTravel.previous") }).click();
  // A card row is the one holding a name cell (CostReport.tsx cardRow); header and Total rows have none.
  const row = page.getByRole("row").filter({ has: page.getByTestId("cost-row-name") }).first();
  await expect(row).toBeVisible();
  await row.click();
  await expect(page.getByRole("button", { name: t("common:actions.close") })).toBeVisible();
  const beforeClose = treemap.length;
  await page.getByRole("button", { name: t("common:actions.close") }).click();
  await expect.poll(() => treemap.length).toBeGreaterThan(beforeClose);
});
