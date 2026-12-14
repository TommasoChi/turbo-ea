import { test, expect, gotoApp, VIEWER_STORAGE_STATE } from "./fixtures";
import { type Page } from "@playwright/test";

import { t } from "./i18n";
import { isDisposableTarget } from "../scripts/disposable-target";

const usersHeading = (page: Page) =>
  page.getByRole("heading", { name: t("admin:users.title") });

test.describe("viewer role", () => {
  test.beforeAll(() => {
    const { ok, reason } = isDisposableTarget(process.env);
    expect(ok, reason).toBe(true);
  });

  test("an admin page works for the admin", async ({ page }) => {
    await gotoApp(page, "/admin/users");
    await expect(usersHeading(page)).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/users$/);
  });

  test.describe("signed in as the viewer", () => {
    test.use({ storageState: VIEWER_STORAGE_STATE });

    test("sees the access-denied page instead of an admin page", async ({ page }) => {
      await gotoApp(page, "/admin/users");
      await expect(page.getByRole("heading", { name: t("common:accessDenied.title") })).toBeVisible();
      await expect(usersHeading(page)).toHaveCount(0);
    });

    test("the API refuses to create a user", async ({ request }) => {
      const res = await request.post("/api/v1/users", {
        data: { email: "e2e-denied@turboea.demo", display_name: "Denied", role: "viewer" },
      });
      expect(res.status()).toBe(403);
    });
  });
});
