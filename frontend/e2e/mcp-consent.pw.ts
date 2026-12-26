import { readFileSync } from "node:fs";
import path from "node:path";
import { type Page, test as playwright, type TestInfo } from "@playwright/test";

import { BASE_URL, E2E_DIR, expect, gotoApp, test } from "./fixtures";
import { requireDisposableStack } from "./ppm-support";

const mode = process.env.E2E_CONSENT_MODE;
const finish = `${BASE_URL}/mcp/fixture/finish`;
const decision = `${BASE_URL}/mcp/oauth/authorize/decision`;

// These server-rendered pages use the MCP catalogues, independent of the SPA's i18n.
function catalogue(locale: "en" | "ar"): Record<string, string> {
  const file = path.join(E2E_DIR, "..", "consent_locales", `${locale}.json`);
  return JSON.parse(readFileSync(file, "utf8"));
}

async function checkLayout(page: Page) {
  // Vertical scrolling is expected on phones. Neither text nor controls may be cut off.
  const clipped = await page.evaluate(() =>
    Array.from(document.body.getElementsByTagName("*"))
      .filter(
        (el) =>
          el.clientWidth && (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight),
      )
      .map((el) => el.tagName),
  );
  expect(clipped).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

async function capture(page: Page, testInfo: TestInfo, state: string) {
  await checkLayout(page);
  const viewport = page.viewportSize();
  const filename = `${mode}-${viewport?.width}x${viewport?.height}-${state}.png`;
  await page.screenshot({ path: testInfo.outputPath(filename), animations: "disabled" });
}

async function checkConsent(page: Page, text: Record<string, string>) {
  await expect(page.getByRole("heading", { level: 1, name: text.title })).toBeVisible();
  for (const address of [new URL(BASE_URL).host, finish]) {
    const recipient = page.getByText(address, { exact: true });
    await expect(recipient).toBeVisible();
    await expect(recipient).toHaveCSS("direction", "ltr");
  }
  const grant = mode === "read" ? text.grant_read_only : text.grant;
  for (const label of [
    text.receiver_label,
    text.name_label,
    "Demo AI tool",
    text.grant_label,
    `${grant} ${text.grant_lifetime}`,
    `${text.advice_lead} ${text.advice.replace("{{cancel}}", text.cancel)}`,
  ]) {
    await expect(page.getByText(label, { exact: true })).toBeVisible();
  }
  for (const name of [text.allow, text.cancel]) {
    const button = page.getByRole("button", { name, exact: true });
    await page.keyboard.press("Tab");
    await expect(button).toBeFocused();
    await expect(button).toBeInViewport();
    await expect(button).not.toHaveCSS("outline-style", "none");
  }
}

// Configure built-in options at suite level. Every test still uses the shared page fixture.
playwright.use({ storageState: { cookies: [], origins: [] }, locale: "en-US" });
test.beforeEach(async ({ page }) => {
  requireDisposableStack();
  await gotoApp(page, "/mcp/fixture/start");
});

for (const viewport of [
  { width: 1600, height: 1000 },
  { width: 390, height: 844 },
]) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    playwright.use({ viewport });

    test("explains current permissions and connects to the displayed tool", async ({
      page,
    }, testInfo) => {
      const en = catalogue("en");
      await checkConsent(page, en);
      await page.evaluate(() => window.scrollTo(0, 0));
      await capture(page, testInfo, "consent");
      await page.getByRole("button", { name: en.allow }).click();
      await expect(
        page.getByRole("heading", { level: 1, name: "Connected", exact: true }),
      ).toBeVisible();
      // Keep the callback query out of assertion diagnostics.
      expect(await page.evaluate(() => location.origin + location.pathname)).toBe(finish);
      await capture(page, testInfo, "connected");
    });

    test("cancels locally and rejects Allow on the same form afterwards", async ({
      page,
    }, testInfo) => {
      const en = catalogue("en");
      const cancel = page.getByRole("button", { name: en.cancel });
      // Open the response in a second tab so the original one-use form stays intact.
      await cancel.evaluate((button) => button.setAttribute("formtarget", "_blank"));
      const [cancelled] = await Promise.all([page.context().waitForEvent("page"), cancel.click()]);
      await expect(
        cancelled.getByRole("heading", { level: 1, name: en.cancelled_title }),
      ).toBeVisible();
      await expect(cancelled.getByText(en.cancelled_text, { exact: true })).toBeVisible();
      await expect(cancelled).toHaveURL(decision);
      await capture(cancelled, testInfo, "cancelled");
      await cancelled.close();

      const [refusal] = await Promise.all([
        page.waitForResponse(decision),
        page.getByRole("button", { name: en.allow }).click(),
      ]);
      expect(refusal.status()).toBe(400);
      await expect(page.getByRole("heading", { level: 1, name: en.refused_title })).toBeVisible();
      await expect(page.getByText(en.refused_text, { exact: true })).toBeVisible();
      await capture(page, testInfo, "refused");
    });

    test.describe("Arabic browser", () => {
      playwright.use({ locale: "ar" });

      test("keeps the recipient readable left to right on the RTL page", async ({ page }) => {
        await expect(page.getByRole("main")).toHaveCSS("direction", "rtl");
        await checkConsent(page, catalogue("ar"));
        await checkLayout(page);
      });
    });
  });
}
