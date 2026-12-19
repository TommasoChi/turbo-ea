import type { Locator } from "@playwright/test";

import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

// Read effective, composited colours from the browser, including translucent
// avatar/chip surfaces. Captures remain the visual acceptance evidence.
async function textContrast(label: Locator): Promise<number> {
  return label.evaluate((element) => {
    const rgba = (colour: string) => {
      const numbers = colour.match(/[\d.]+/g)?.map(Number) ?? [];
      if (numbers.length < 3) throw new Error(`Unsupported computed colour: ${colour}`);
      return [numbers[0], numbers[1], numbers[2], numbers[3] ?? 1];
    };
    const over = (front: number[], back: number[]) => front.slice(0, 3).map((value, i) =>
      value * front[3] + back[i] * (1 - front[3]));
    const ancestors: Element[] = [];
    for (let node: Element | null = element; node; node = node.parentElement) ancestors.unshift(node);
    let background = [255, 255, 255];
    for (const node of ancestors) background = over(rgba(getComputedStyle(node).backgroundColor), background);
    const foreground = over(rgba(getComputedStyle(element).color), background);
    const luminance = (colour: number[]) => colour.map((channel) => {
      const value = channel / 255;
      return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    }).reduce((sum, value, i) => sum + value * [0.2126, 0.7152, 0.0722][i], 0);
    const light = luminance(foreground);
    const dark = luminance(background);
    return (Math.max(light, dark) + 0.05) / (Math.min(light, dark) + 0.05);
  });
}

for (const mode of ["light", "dark"] as const) {
  test.describe(`shared appearance — ${mode}`, () => {
    test.use({ viewport: { width: 1600, height: 1000 } });
    test.beforeAll(() => requireDisposableStack());
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    });

    for (const surface of [
      { name: "process-map", path: "/bpm?tab=reports", title: "reports:processMap.title", type: "BusinessProcess" },
      { name: "capability-map", path: "/reports/capability-map", title: "reports:capabilityMap.title", type: "BusinessCapability" },
    ]) {
      test(`${surface.name} keeps readable card labels and heat controls`, async ({ page, request }, testInfo) => {
        const cards = await json<{ items: { name: string; parent_id: string | null }[] }>(await request.get(`/api/v1/cards?type=${surface.type}&page_size=100`));
        expect(cards.items.length).toBeGreaterThan(0);
        await gotoApp(page, surface.path);
        await expect(page.getByRole("heading", { name: t(surface.title), exact: true })).toBeVisible();
        const label = page.getByText((cards.items.find((card) => !card.parent_id) ?? cards.items[0]).name, { exact: true }).first();
        await expect(label).toBeVisible();
        expect(await textContrast(label)).toBeGreaterThanOrEqual(4.5);
        await page.screenshot({ path: testInfo.outputPath(`${surface.name}-${mode}-1600.png`), fullPage: true });
      });
    }

    test("card header captures synthetic avatars and status chips", async ({ page, demo, request }, testInfo) => {
      const card = await json<{ approval_status: string }>(await request.get(`/api/v1/cards/${demo.sapId}`));
      await gotoApp(page, `/cards/${demo.sapId}`);
      await expect(page.getByRole("heading", { name: "SAP S/4HANA", exact: true })).toBeVisible();
      const status = page.getByText(t(`common:status.${card.approval_status.toLowerCase()}`), { exact: true }).first();
      await expect(status).toBeVisible();
      expect(await textContrast(status)).toBeGreaterThanOrEqual(4.5);
      await expect(page.getByRole("progressbar")).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath(`card-avatar-chips-${mode}-1600.png`), fullPage: true });
    });

    test("EOL figures and their status controls stay readable", async ({ page }, testInfo) => {
      const response = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/reports/eol" && response.ok());
      await gotoApp(page, "/reports/eol");
      const data = await (await response).json() as { summary: { supported: number } };
      await expect(page.getByRole("heading", { name: t("reports:eol.title"), exact: true })).toBeVisible();
      const statuses = page.getByRole("combobox", { name: t("reports:eol.status"), exact: true });
      await expect(statuses).toBeVisible();
      // KPI tiles have no landmark role. Scope the numeric heading's direct
      // container by its visible caption so equal counts cannot match another KPI.
      const supported = page.getByRole("heading", { name: String(data.summary.supported), exact: true })
        .locator("..")
        .filter({ has: page.getByText(t("reports:eol.statusSupported"), { exact: true }) })
        .getByRole("heading", { name: String(data.summary.supported), exact: true });
      await expect(supported).toBeVisible();
      await expect(supported).toHaveCSS("font-weight", "800");
      expect(await supported.evaluate((element) => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(24);
      await expect(page.getByRole("progressbar")).toHaveCount(0);
      expect(await textContrast(supported)).toBeGreaterThanOrEqual(3);
      await page.screenshot({ path: testInfo.outputPath(`eol-figures-${mode}-1600.png`), fullPage: true });
    });

    test("dependency labels and view controls keep their theme", async ({ page, demo }, testInfo) => {
      await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
      const node = page.getByRole("group").filter({ has: page.getByText("SAP S/4HANA", { exact: true }) });
      await expect(node).toBeVisible();
      const label = node.getByText("SAP S/4HANA", { exact: true });
      await expect(label).toBeVisible();
      expect(await textContrast(label)).toBeGreaterThanOrEqual(4.5);
      const settings = page.getByRole("button", { name: t("reports:dependency.viewSettings"), exact: true });
      await settings.focus();
      await expect(settings).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page.getByRole("group", { name: t("reports:dependency.notation") })).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath(`dependency-controls-${mode}-1600.png`), fullPage: true });
    });

    test("diagram gallery captures themed favourites and contextual controls", async ({ page }, testInfo) => {
      await gotoApp(page, "/diagrams");
      await expect(page.getByText("Application Landscape Overview", { exact: true }).first()).toBeVisible();
      const favourite = page.getByRole("button", { name: t("diagrams:gallery.favorite.add"), exact: true }).first();
      await expect(favourite).toBeVisible();
      await favourite.focus();
      await expect(favourite).toBeFocused();
      await page.screenshot({ path: testInfo.outputPath(`diagram-gallery-controls-${mode}-1600.png`), fullPage: true });
    });
  });
}
