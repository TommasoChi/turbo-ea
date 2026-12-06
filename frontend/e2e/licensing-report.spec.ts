import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

interface Row {
  id: string;
  name: string;
  type: string;
  logo_updated_at: string | null;
  status: string | null;
  by_metric: { metric: string; types: { key: string }[] }[];
}

/** Opens the report and returns the rows of the response the page itself asked for. */
async function openLicensing(page: Page): Promise<Row[]> {
  const served = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname === "/api/v1/reports/licensing" && r.request().method() === "GET",
  );
  await gotoApp(page, "/reports/licensing");
  const body = (await (await served).json()) as { rows: Row[] };
  await expect(page.getByRole("heading", { name: t("reports:licensing.title") })).toBeVisible();
  return body.rows;
}

const openCardButton = (page: Page, name: string) =>
  page.getByRole("button", { name: t("reports:licensing.openCard", { name }), exact: true });

test("picking a license pair shows its history inside that card's box", async ({ page }) => {
  const rows = (await openLicensing(page)).filter((r) => r.by_metric.length > 0);
  const row = rows[0];
  expect(row, "the demo lists at least one card with a license pair").toBeTruthy();
  const metric = row.by_metric[0].metric;

  await page.getByRole("button", { name: row.name, expanded: false }).first().click();
  const block = page.getByTestId(`license-block-${metric}`);
  await expect(block).toBeVisible();
  await block.getByRole("button", { pressed: false }).first().click();

  const history = page.getByTestId("license-pair-history");
  await expect(history).toBeVisible();
  await expect(history).toHaveCount(1);
  // Inside this card's expanded body (id licensing-row-<id>), not after the list.
  expect(
    await history.evaluate(
      (el, id) => !!document.getElementById(`licensing-row-${id}`)?.contains(el),
      row.id,
    ),
  ).toBe(true);
});

test("All metrics lists only cards with a license pair and the tiles count them", async ({
  page,
}) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const prefix = `E2E licensing ${randomUUID()}`;
  const report = await json<{ current_fiscal_year: number; rows: Row[] }>(
    await page.request.get("/api/v1/reports/licensing"),
  );
  const pair = report.rows.find((row) => row.by_metric.length > 0)?.by_metric[0];
  expect(pair, "the demo has a license metric and type").toBeTruthy();
  if (!pair) throw new Error("the demo has no license pair");
  try {
    const emptyId = await scratch.card("Application", `${prefix} without licenses`);
    const currentId = await scratch.card("Application", `${prefix} current zero`);
    const futureId = await scratch.card("Application", `${prefix} forecast zero`);
    const path = `/items/${encodeURIComponent(pair.metric)}/${encodeURIComponent(pair.types[0].key)}`;
    for (const [id, year] of [
      [currentId, report.current_fiscal_year],
      [futureId, report.current_fiscal_year + 1],
    ] as const) {
      await json(
        await page.request.put(`/api/v1/cards/${id}/licenses/${year}${path}`, {
          data: { licensed: 0 },
        }),
      );
    }
    const all = await openLicensing(page);
    expect(all.some((row) => row.id === emptyId)).toBe(false);
    expect(all.some((row) => row.id === currentId && row.by_metric.length > 0)).toBe(true);
    expect(all.some((row) => row.id === futureId)).toBe(false);
    const forecast = await json<{ rows: Row[] }>(
      await page.request.get(
        `/api/v1/reports/licensing?fiscal_year=${report.current_fiscal_year + 1}`,
      ),
    );
    expect(forecast.rows.some((row) => row.id === futureId && row.by_metric.length > 0)).toBe(true);
    expect(forecast.rows.some((row) => row.id === emptyId)).toBe(false);
    const listed = all.filter((r) => r.by_metric.length > 0);
    const unlisted = all.filter((r) => r.by_metric.length === 0);
    expect(listed.length).toBeGreaterThan(0);
    await expect(openCardButton(page, `${prefix} without licenses`)).toHaveCount(0);
    await expect(openCardButton(page, `${prefix} forecast zero`)).toHaveCount(0);

    for (const r of listed) await expect(openCardButton(page, r.name)).toBeVisible();
    for (const r of unlisted) await expect(openCardButton(page, r.name)).toHaveCount(0);
    // Exactly the listed cards are rendered as rows.
    await expect(page.locator("main").getByRole("button", { name: /^Open / })).toHaveCount(
      listed.length,
    );

    const expected = listed.filter((r) => r.status === "no_actual_data").length;
    const label = t("reports:licensing.statusNoActualData");
    await expect(
      page.getByRole("button", { name: `${label}: ${expected}`, exact: true }),
    ).toBeVisible();
  } finally {
    await scratch.dispose();
  }
});

test("table view Name cell shows the card logo before the name", async ({ page }) => {
  const rows = (await openLicensing(page)).filter(
    (r) => r.by_metric.length > 0 && r.logo_updated_at,
  );
  expect(rows.length, "a listed demo card has a logo").toBeGreaterThan(0);
  const row = rows[0];

  await page.getByRole("button", { name: t("reports:shell.tableView") }).click();
  const tableRow = page.getByRole("row").filter({ hasText: row.name }).first();
  await expect(tableRow).toBeVisible();
  // The logo is decorative (alt="", aria-hidden), so it has no role to query: select it by tag.
  const logo = tableRow.locator("img");
  await expect(logo).toBeVisible();
  await expect(logo).toHaveAttribute("src", new RegExp(`/api/v1/cards/${row.id}/logo`));
  const name = tableRow.getByText(row.name, { exact: true });
  const logoBox = await logo.boundingBox();
  const nameBox = await name.boundingBox();
  if (!logoBox || !nameBox) throw new Error("logo or name has no layout");
  expect(logoBox.x + logoBox.width).toBeLessThanOrEqual(nameBox.x + 1);
});
