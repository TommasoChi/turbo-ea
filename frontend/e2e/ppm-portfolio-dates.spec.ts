/**
 * The Portfolio board's desktop grid (`/ppm?tab=portfolio`): the Dates column sits
 * second, PM comes right before Report, and each row's Dates cell shows a Plan line
 * and, only when the initiative has actual dates, an Actual line, neither clipped.
 * Needs an isolated demo stack: it creates throwaway Initiatives.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
import { t } from "./i18n";
import { requireDisposableStack, Scratch, type SeededInitiative } from "./ppm-support";

let api: APIRequestContext;
let scratch: Scratch;
let full: SeededInitiative;
let planOnly: SeededInitiative;

test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  scratch = new Scratch(api);
  const plan = { startDate: "2026-04-01", endDate: "2026-09-30" };
  full = await scratch.initiative("Dates full", {
    attributes: { ...plan, actualStart: "2026-05-15", actualEnd: "2026-11-10" },
  });
  planOnly = await scratch.initiative("Dates plan only", { attributes: plan });
});

test.afterAll(async () => {
  await scratch?.dispose();
  await api?.dispose();
});

const openBoard = async (page: Page) => {
  await gotoApp(page, "/ppm?tab=portfolio");
  await expect(page.getByText(t("ppm:initiativeName"), { exact: true }).first()).toBeVisible({
    timeout: 60_000,
  });
};

/** The Dates cell of the row that names `name`: the nearest ancestor holding one. */
const datesCell = (page: Page, name: string): Locator =>
  page
    .getByText(name, { exact: true })
    .first()
    .locator("xpath=ancestor::*[.//*[@data-dates-cell]][1]")
    .locator("[data-dates-cell]");

test("Dates is the second column and PM sits right before Report", async ({ page }) => {
  await openBoard(page);
  const head = page.locator(".ppm-portfolio-head");
  const x = async (label: string) => (await head.getByText(label, { exact: true }).boundingBox())!.x;
  const [initiative, dates, onTime, capex, opex, pm, report] = await Promise.all(
    ["ppm:initiativeName", "ppm:datesColumn", "ppm:onTime", "ppm:capex", "ppm:opex", "ppm:projectManager", "ppm:lastReport"].map(
      (k) => x(t(k)),
    ),
  );
  expect(initiative).toBeLessThan(dates);
  expect(dates).toBeLessThan(onTime);
  expect(opex).toBeLessThan(pm);
  expect(capex).toBeLessThan(opex);
  expect(pm).toBeLessThan(report);
});

test("an initiative with plan and actual dates shows both lines, unclipped", async ({ page }) => {
  await openBoard(page);
  const cell = datesCell(page, full.name);
  await expect(cell).toBeVisible();
  const plan = cell.locator("[data-plan-line]");
  const actual = cell.locator("[data-actual-line]");
  await expect(plan).toContainText(t("ppm:planTrack"));
  await expect(plan).toContainText("Q2'26 – Q3'26");
  await expect(actual).toContainText(t("ppm:actualTrack"));
  await expect(actual).toContainText(/15 May 2026|2026-05-15|05\/15\/2026/);
  await expect(actual).toContainText(/10 Nov 2026|2026-11-10|11\/10\/2026/);
  await expect(plan.locator("[data-dot]")).toHaveCount(1);
  await expect(actual.locator("[data-dot]")).toHaveCount(1);
  for (const line of [plan, actual]) {
    const fits = await line.evaluate((el) =>
      [el, ...el.querySelectorAll("*")].every((n) => n.scrollWidth <= n.clientWidth),
    );
    expect(fits, "no line text is clipped").toBe(true);
  }
});

test("an initiative without actual dates shows only the Plan line", async ({ page }) => {
  await openBoard(page);
  const cell = datesCell(page, planOnly.name);
  await expect(cell.locator("[data-plan-line]")).toContainText("Q2'26 – Q3'26");
  await expect(cell.locator("[data-actual-line]")).toHaveCount(0);
});
