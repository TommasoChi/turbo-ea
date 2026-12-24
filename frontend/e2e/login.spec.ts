/**
 * In a fresh context, sign in through the form and land on the requested URL.
 * The API logins in setup and the Mailpit test share this sign-in rate limit.
 */
// The shared `test`, not @playwright/test's: its `page` fixture is what records
// coverage. The worker's `demo` fixture is lazy, so nothing is looked up here.
import { ADMIN, expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test.use({ storageState: { cookies: [], origins: [] } });

test("signs in through the form and keeps the deep link", async ({ page }) => {
  const bootstrapPath = "/api/v1/settings/bootstrap";
  const events: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === bootstrapPath) events.push("bootstrap");
  });
  page.on("response", (response) => {
    if (
      new URL(response.url()).pathname === "/api/v1/auth/login" &&
      response.request().method() === "POST" &&
      response.status() === 200
    ) {
      events.push("signed in");
    }
  });

  const [branding] = await Promise.all([
    page.waitForResponse("/api/v1/settings/login-branding"),
    gotoApp(page, "/inventory"),
  ]);
  expect(branding.request().method()).toBe("GET");
  expect(branding.status()).toBe(200);
  expect(new Set(Object.keys(await branding.json()))).toEqual(
    new Set([
      "login_tagline",
      "login_tagline_hidden",
      "login_help_text",
      "login_help_link",
      "smtp_configured",
    ]),
  );

  // By role, not by label: MUI's required asterisk is part of the <label> text.
  const password = page.getByRole("textbox", { name: t("auth:login.password"), exact: true });
  await page.getByRole("textbox", { name: t("auth:login.email"), exact: true }).fill(ADMIN.email);
  await password.fill(ADMIN.password);
  expect(events, "Anonymous pages must not request the full bootstrap").toEqual([]);
  const [bootstrap] = await Promise.all([
    page.waitForResponse(bootstrapPath),
    page.getByRole("button", { name: t("auth:login.submitLogin"), exact: true }).click(),
  ]);
  expect(events.slice(0, 2)).toEqual(["signed in", "bootstrap"]);
  expect(bootstrap.request().method()).toBe("GET");
  expect(bootstrap.status()).toBe(200);
  await expect(page).toHaveURL(/\/inventory$/);
  await expect(password).toBeHidden();
  await expect(page.locator(".ag-root-wrapper")).toBeVisible();
});
