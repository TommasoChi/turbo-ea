import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test.use({ storageState: { cookies: [], origins: [] } });

for (const [action, kind] of [["set", "setup"], ["reset", "reset"]]) {
  const path = `/auth/${action}-password`;
  const endpoint = `/api/v1/auth/validate-${kind}-token`;
  const token = `synthetic-${kind}-token`;
  const invalid = t(`auth:${action}Password.invalidLink.title`);

  test(`${kind} validates the fragment once and forgets it on reload`, async ({ page }) => {
    const calls: unknown[] = [];
    await page.route((url) => url.pathname === endpoint, async (route) => {
      const request = route.request();
      calls.push({
        method: request.method(),
        search: new URL(request.url()).search,
        body: request.postDataJSON(),
      });
      await route.fulfill({ json: { email: "user@example.test" } });
    });

    await gotoApp(page, `${path}#token=${token}`);
    const submit = page.getByRole("button", { name: t(`auth:${action}Password.button`) });
    await expect(submit).toBeVisible();
    await expect(page).toHaveURL(path);
    expect(calls).toEqual([{ method: "POST", search: "", body: { token } }]);

    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: invalid })).toBeVisible();
    await expect(submit).toBeHidden();
    expect(calls).toHaveLength(1);
  });

  test(`${kind} clears a rejected link and shows the invalid state`, async ({ page }) => {
    await page.route(`**${endpoint}`, (route) => route.fulfill({ status: 404, json: {} }));
    const response = page.waitForResponse(`**${endpoint}`);
    await gotoApp(page, `${path}#token=${token}`);
    expect((await response).status()).toBe(404);
    await expect(page.getByRole("heading", { name: invalid })).toBeVisible();
    await expect(page).toHaveURL(path);
  });
}
