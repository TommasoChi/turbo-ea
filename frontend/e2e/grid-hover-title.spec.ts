import type { Locator, Page } from "@playwright/test";

import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

const PREFS = "turboea_usersAdmin";
const EMAIL = `e2e.clipping.${Date.now()}.long-synthetic-grid-mailbox@example.com`;
const NAME = "E2E Clipping";

async function width(header: Locator): Promise<number> {
  return header.evaluate((element) => Math.round(element.getBoundingClientRect().width));
}

async function focusHeader(header: Locator) {
  // Header DOM exists before AG Grid enables keyboard focus after a reload.
  await expect(header).toHaveAttribute("tabindex", "-1");
  await header.focus();
  await expect(header).toBeFocused();
}

async function resize(page: Page, header: Locator, direction: "Left" | "Right", count: number) {
  await focusHeader(header);
  for (let i = 0; i < count; i++) await page.keyboard.press(`Alt+Arrow${direction}`);
}

async function preferences(page: Page) {
  return page.evaluate((key) => JSON.parse(localStorage.getItem(key) ?? "{}") as {
    columnWidths?: Record<string, number>;
    columns?: string[];
    frozenColumns?: string[];
    columnOrder?: string[];
  }, PREFS);
}

async function clipped(cell: Locator): Promise<boolean> {
  return cell.evaluate((element) => [element, ...element.querySelectorAll("*")].some(
    (value) => value.textContent === element.textContent && value.clientWidth > 0 && value.scrollWidth > value.clientWidth,
  ));
}

for (const mode of ["light", "dark"] as const) {
  test.describe(`grid clipping and widths — ${mode}`, () => {
    let userId: string | undefined;
    test.use({ viewport: { width: 1600, height: 1000 } });

    test.beforeAll(async ({ request }) => {
      requireDisposableStack();
      const user = await json<{ id: string }>(await request.post("/api/v1/users", {
        data: { email: EMAIL, display_name: NAME, role: "viewer", send_email: false },
      }));
      userId = user.id;
    });

    test.afterAll(async ({ request }) => {
      if (userId) expect((await request.delete(`/api/v1/users/${userId}`)).ok()).toBeTruthy();
    });

    test.beforeEach(async ({ page }) => {
      requireDisposableStack();
      await gotoApp(page, "/");
      await page.evaluate(({ theme, key }) => {
        localStorage.setItem("turboea-theme-mode", theme);
        localStorage.setItem(key, JSON.stringify({
          columns: ["name", "email"], frozenColumns: ["display_name"],
          columnOrder: ["display_name", "email"], columnWidths: { email: 188 }, sidebarCollapsed: false,
        }));
      }, { theme: mode, key: PREFS });
      await gotoApp(page, "/admin/users");
      await page.getByPlaceholder(t("admin:users.filter.searchPlaceholder")).fill(EMAIL);
      await expect(page.getByRole("gridcell", { name: EMAIL, exact: true })).toBeVisible();
    });

    test("a really clipped plain cell exposes full permitted text on hover", async ({ page }, testInfo) => {
      const cell = page.getByRole("gridcell", { name: EMAIL, exact: true });
      const header = page.getByRole("columnheader", { name: t("admin:users.columns.email") });
      await resize(page, header, "Left", 4);
      await expect.poll(() => clipped(cell)).toBe(true);
      await cell.hover();
      await expect.poll(() => cell.evaluate((element) => [element, ...element.querySelectorAll("[title]")]
        .some((value) => value.getAttribute("title") === element.textContent))).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`users-clipped-${mode}-1600.png`), fullPage: true });
    });

    test("a fitting value has no stale hover title after a completed resize", async ({ page }) => {
      const cell = page.getByRole("gridcell", { name: EMAIL, exact: true });
      const header = page.getByRole("columnheader", { name: t("admin:users.columns.email") });
      await resize(page, header, "Left", 4);
      await expect.poll(() => clipped(cell)).toBe(true);
      await cell.hover();
      await focusHeader(header);
      for (let i = 0; i < 350 && await clipped(cell); i++) await page.keyboard.press("Alt+ArrowRight");
      await expect.poll(() => clipped(cell)).toBe(false);
      await header.hover();
      await cell.hover();
      await expect.poll(() => cell.evaluate((element) => [element, ...element.querySelectorAll("[title]")]
        .some((value) => Boolean(value.getAttribute("title"))))).toBe(false);
    });

    test("keyboard sizing survives sorting and reload without a server preference write", async ({ page }, testInfo) => {
      const writes: string[] = [];
      page.on("request", (request) => {
        if (["POST", "PUT", "PATCH", "DELETE"].includes(request.method()) && /\/api\/v1\/(bookmarks|users)/.test(request.url())) {
          writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
        }
      });
      const header = page.getByRole("columnheader", { name: t("admin:users.columns.email") });
      await resize(page, header, "Left", 4);
      const sized = await width(header);
      await expect.poll(async () => (await preferences(page)).columnWidths?.email).toBe(sized);
      await page.keyboard.press("Enter");
      await expect(header).toHaveAttribute("aria-sort", "ascending");
      await expect.poll(() => width(header)).toBe(sized);
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(header).toBeVisible();
      await expect.poll(() => width(header)).toBe(sized);
      expect(writes).toEqual([]);
      await focusHeader(header);
      await page.screenshot({ path: testInfo.outputPath(`users-keyboard-reloaded-${mode}-1600.png`), fullPage: true });
    });

    test("column reset preserves explicit widths and keyboard scrolling keeps the frozen name aligned", async ({ page }, testInfo) => {
      const email = page.getByRole("columnheader", { name: t("admin:users.columns.email") });
      const name = page.getByRole("columnheader", { name: t("admin:users.columns.name") });
      await resize(page, email, "Right", 140);
      const sized = await width(email);
      await expect.poll(async () => (await preferences(page)).columnWidths?.email).toBe(sized);
      const before = await preferences(page);
      await page.getByRole("tab", { name: t("admin:users.columns.title") }).click();
      await page.getByRole("button", { name: t("common:actions.reset"), expanded: false }).click();
      await page.getByRole("menuitem", { name: t("common:grid.resetColumns"), exact: true }).click();
      const lastLogin = page.getByRole("columnheader", { name: t("admin:users.columns.lastLogin") });
      await expect.poll(async () => (await preferences(page)).columnWidths).toEqual(before.columnWidths);
      const frozenBefore = await name.boundingBox();
      const scrollingBefore = await email.boundingBox();
      await focusHeader(email);
      // Arrow navigation asks AG Grid to materialize each next header; an
      // off-screen header is not attached until the grid scrolls to it.
      for (const column of ["role", "auth", "status", "lastLogin"]) {
        await page.keyboard.press("ArrowRight");
        await expect(page.getByRole("columnheader", { name: t(`admin:users.columns.${column}`) })).toBeFocused();
      }
      await expect(lastLogin).toBeFocused();
      await expect(lastLogin).toBeInViewport();
      const frozenAfter = await name.boundingBox();
      const scrollingAfter = await email.boundingBox();
      expect(frozenBefore).not.toBeNull();
      expect(frozenAfter).not.toBeNull();
      expect(scrollingBefore).not.toBeNull();
      expect(scrollingAfter).not.toBeNull();
      expect(frozenAfter!.x).toBe(frozenBefore!.x);
      expect(scrollingAfter!.x).toBeLessThan(scrollingBefore!.x);
      expect(frozenAfter!.y).toBe(scrollingAfter!.y);
      await page.screenshot({ path: testInfo.outputPath(`users-columns-reset-scrolling-${mode}-1600.png`), fullPage: true });
    });

    test("width reset preserves selection, order and frozen headers through reload", async ({ page }, testInfo) => {
      const header = page.getByRole("columnheader", { name: t("admin:users.columns.email") });
      const nameHeader = page.getByRole("columnheader", { name: t("admin:users.columns.name") });
      await resize(page, header, "Left", 4);
      const before = await preferences(page);
      expect(before.columnWidths?.email).toBeGreaterThan(0);
      await page.getByRole("tab", { name: t("admin:users.columns.title") }).click();
      await page.getByRole("button", { name: t("common:actions.reset"), expanded: false }).click();
      await page.getByRole("menuitem", { name: t("common:grid.resetWidths"), exact: true }).click();
      await expect.poll(async () => Object.keys((await preferences(page)).columnWidths ?? {})).toEqual([]);
      const reset = await preferences(page);
      expect([reset.columns, reset.columnOrder, reset.frozenColumns]).toEqual([
        before.columns, before.columnOrder, before.frozenColumns,
      ]);
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(nameHeader).toBeVisible();
      await expect(header).toBeVisible();
      const frozen = await nameHeader.boundingBox();
      const scrolling = await header.boundingBox();
      expect(frozen).not.toBeNull();
      expect(scrolling).not.toBeNull();
      expect(Math.abs(frozen!.y - scrolling!.y)).toBeLessThanOrEqual(1);
      expect(Math.abs(frozen!.height - scrolling!.height)).toBeLessThanOrEqual(1);
      await page.screenshot({ path: testInfo.outputPath(`users-reset-frozen-${mode}-1600.png`), fullPage: true });
    });
  });
}
