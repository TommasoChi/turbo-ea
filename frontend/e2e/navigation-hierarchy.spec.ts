import type { APIRequestContext, Page } from "@playwright/test";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

let settings: APIRequestContext;
let archimateWasEnabled: boolean | undefined;

test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  settings = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  const original = await json<{ enabled: boolean }>(await settings.get("/api/v1/settings/archimate-enabled"));
  archimateWasEnabled = original.enabled;
  if (!archimateWasEnabled) {
    await json(await settings.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }));
  }
  for (const module of ["bpm", "ppm", "value-chain", "grc"]) {
    const flag = await json<{ enabled: boolean }>(await settings.get(`/api/v1/settings/${module}-enabled`));
    expect(flag.enabled, `${module} is enabled in the disposable demo`).toBe(true);
  }
});

test.afterAll(async () => {
  if (!settings) return;
  try {
    if (archimateWasEnabled === false) {
      await json(await settings.patch("/api/v1/settings/archimate-enabled", { data: { enabled: false } }));
    }
  } finally {
    await settings.dispose();
  }
});

const label = (key: string) => t(`nav:${key}`);
const group = (page: Page, key: string) =>
  page.getByRole("button", { name: t(`nav:${key}`), exact: true });
const entry = (page: Page, key: string) => page.getByRole("menuitem", { name: label(key) });

async function openBranch(page: Page, top: string, child?: string) {
  await group(page, top).click();
  if (child) await entry(page, child).click();
}

test("navigation hierarchy: desktop Architecture branches reach Customer Journey and retain Diagrams", async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await gotoApp(page, "/");
  await openBranch(page, "architecture", "strategy_process");
  for (const [key, path] of [
    ["valueChain", "/value-chain"],
    ["customerJourney", "/business-architecture/customer-journey"],
    ["bpm", "/bpm"],
    ["businessDiagram", "/business-architecture/diagram"],
  ]) {
    await expect(entry(page, key)).toBeVisible();
    await expect(entry(page, key)).toHaveAttribute("href", path);
  }
  const screenshot = testInfo.outputPath("architecture-expanded.png");
  await page.screenshot({ path: screenshot, fullPage: true });
  await testInfo.attach("expanded Architecture menu", {
    path: screenshot,
    contentType: "image/png",
  });
  await entry(page, "customerJourney").click();
  await expect(page).toHaveURL(/\/business-architecture\/customer-journey$/);
  await expect(
    page.getByRole("heading", { name: t("nav:customerJourney"), exact: true }),
  ).toBeVisible();
  await expect(page.getByText(t("nav:comingSoon.underConstruction"), { exact: true })).toBeVisible();
  await expect(page.getByRole("menuitem")).toHaveCount(0);

  await openBranch(page, "architecture", "app_data");
  for (const [key, path] of [
    ["boRelationship", "/application-architecture/bo-relationship"],
    ["dataFlow", "/application-architecture/data-flow"],
    ["applicationDiagram", "/application-architecture/diagram"],
  ]) {
    await expect(entry(page, key)).toBeVisible();
    await expect(entry(page, key)).toHaveAttribute("href", path);
  }
  await page.keyboard.press("Escape");
  await openBranch(page, "architecture", "technologyArchitecture");
  await expect(entry(page, "technologyDiagram")).toHaveAttribute(
    "href",
    "/technology-architecture/diagram",
  );
  await page.keyboard.press("Escape");
  await openBranch(page, "architecture");
  await entry(page, "diagrams").click();
  await expect(page).toHaveURL(/\/diagrams$/);
  await expect(page.getByRole("menuitem")).toHaveCount(0);
});

test("navigation hierarchy: Reports costs, Governance tabs, Project List and Todos retain their destinations", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await gotoApp(page, "/");
  await openBranch(page, "reports");
  await expect(entry(page, "reports.saved")).toHaveAttribute("href", "/reports/saved");
  await expect(entry(page, "reports.portfolio")).toHaveAttribute("href", "/reports/portfolio");
  await entry(page, "reports.costLicensing").click();
  const costPaths = ["/reports/build-cost", "/reports/cost", "/reports/licensing", "/reports/eol"];
  for (const [index, key] of [
    "reports.buildCost",
    "reports.cost",
    "reports.licensing",
    "reports.endOfLife",
  ].entries()) {
    await expect(entry(page, key)).toBeVisible();
    await expect(entry(page, key)).toHaveAttribute("href", costPaths[index]);
  }
  expect(
    await page
      .getByRole("menuitem")
      .evaluateAll((nodes) =>
        nodes
          .map((node) => node.getAttribute("href"))
          .filter((href) => href?.startsWith("/reports/")),
      ),
  ).toEqual(costPaths);
  await entry(page, "reports.cost").click();
  await expect(page).toHaveURL(/\/reports\/cost$/);
  await expect(page.getByRole("heading", { name: t("reports:cost.title"), exact: true })).toBeVisible();
  await expect(page.getByRole("menuitem")).toHaveCount(0);

  for (const [key, tab] of [
    ["risk", "risk"],
    ["compliance", "compliance"],
    ["enterpriseArchitecture", "governance"],
  ]) {
    await openBranch(page, "grc");
    await expect(entry(page, key)).toHaveAttribute("href", `/grc?tab=${tab}`);
    await entry(page, key).click();
    await expect(page).toHaveURL(new RegExp(`/grc\\?tab=${tab}$`));
    await expect(page.getByRole("tab", { name: new RegExp(t(`grc:tabs.${tab}`)) })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await expect(page.getByRole("menuitem")).toHaveCount(0);
  }
  await openBranch(page, "ppm");
  await entry(page, "projectList").click();
  await expect(page).toHaveURL(/\/ppm$/);
  await expect(page.getByRole("heading", { name: t("ppm:buildCost.title") })).toBeVisible();
  await page.getByRole("link", { name: label("todos") }).click();
  await expect(page).toHaveURL(/\/todos$/);
});

test("navigation hierarchy: mobile drawer expands nested branches and closes after choosing a leaf", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await gotoApp(page, "/");
  const hamburger = page.getByRole("button", { name: "menu", exact: true });
  await hamburger.click();
  const drawer = page.getByRole("presentation");
  await drawer.getByRole("button", { name: label("architecture") }).click();
  await drawer.getByRole("button", { name: label("strategy_process") }).click();
  await expect(drawer.getByRole("link", { name: label("dataFlow") })).toHaveCount(0);
  await drawer.getByRole("link", { name: label("customerJourney") }).click();
  await expect(page).toHaveURL(/\/business-architecture\/customer-journey$/);
  await expect(
    page.getByRole("heading", { name: t("nav:customerJourney"), exact: true }),
  ).toBeVisible();
  await expect(drawer).toBeHidden();
  await hamburger.click();
  await drawer.getByRole("button", { name: label("reports") }).click();
  await drawer.getByRole("button", { name: label("reports.costLicensing") }).click();
  await drawer.getByRole("link", { name: label("reports.licensing") }).click();
  await expect(page).toHaveURL(/\/reports\/licensing$/);
  await expect(drawer).toBeHidden();
});

test("navigation hierarchy: compact 900px keyboard reaches nested leaves and Escape restores focus", async ({
  page,
}) => {
  await page.setViewportSize({ width: 900, height: 900 });
  await gotoApp(page, "/");
  const architecture = group(page, "architecture");
  await architecture.focus();
  await page.keyboard.press("Enter");
  await entry(page, "strategy_process").focus();
  await page.keyboard.press("ArrowRight");
  await expect(entry(page, "customerJourney")).toBeVisible();
  await page.keyboard.press("ArrowLeft");
  await expect(entry(page, "strategy_process")).toBeFocused();
  await expect(entry(page, "customerJourney")).toHaveCount(0);
  await page.keyboard.press("ArrowDown");
  await expect(entry(page, "app_data")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(entry(page, "dataFlow")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menuitem")).toHaveCount(0);
  await expect(architecture).toBeFocused();
  await page.keyboard.press("Enter");
  await entry(page, "strategy_process").focus();
  await page.keyboard.press("ArrowRight");
  await entry(page, "customerJourney").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/business-architecture\/customer-journey$/);
  await expect(
    page.getByRole("heading", { name: t("nav:customerJourney"), exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("menuitem")).toHaveCount(0);
});
