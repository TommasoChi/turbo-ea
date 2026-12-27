import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test.use({ storageState: { cookies: [], origins: [] } });

test("an SSO portal reveals its name only after the sign-in callback", async ({ page }, info) => {
  const slug = "e2e-sso-portal";
  const path = `/portal/${slug}`;
  const api = `/api/v1/web-portals/public/${slug}`;
  const name = "NexaTech confidential catalogue";
  const sso = { provider_name: "Demo", client_id: "demo", authorization_endpoint: "/e2e-idp" };
  const portal = {
    id: "p1",
    slug,
    name,
    card_type: "Application",
    type_info: null,
    relation_types: [],
    tag_groups: [],
  };
  let signedIn = false;

  // A legacy gate includes the private name even for anonymous visitors.
  await page.route(`**${api}/gate`, (route) =>
    route.fulfill({ json: { access_mode: "sso", name, sso } }),
  );
  await page.route(`**${api}`, (route) =>
    signedIn
      ? route.fulfill({ json: portal })
      : route.fulfill({ status: 401, json: { detail: "portal_locked" } }),
  );
  await page.route((url) => url.pathname === `${api}/cards`, (route) =>
    route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 24 } }),
  );

  // Let the real callback handle both the failed silent attempt and the interactive sign-in.
  await page.route((url) => url.pathname === sso.authorization_endpoint, async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const result = new URLSearchParams({ state: params.get("state") ?? "" });
    if (params.get("prompt") === "none") result.set("error", "login_required");
    else result.set("code", "demo-code");
    await route.fulfill({ status: 302, headers: { location: `/auth/callback?${result}` } });
  });
  await page.route(`**${api}/sso/callback`, async (route) => {
    const request = route.request();
    expect(request.method()).toBe("POST");
    expect(request.postDataJSON()).toEqual({
      code: "demo-code",
      redirect_uri: new URL("/auth/callback", request.url()).href,
    });
    signedIn = true;
    await route.fulfill({ json: { ok: true } });
  });

  await gotoApp(page, path);
  const signIn = page.getByRole("button", {
    name: t("portal.signInButton", { provider: sso.provider_name }),
  });
  await expect(signIn).toBeVisible();
  const genericTitle = t("auth:login.proxyButton");
  await expect(page.getByRole("heading", { name: genericTitle, exact: true })).toBeVisible();
  await expect(page.getByText(name)).toHaveCount(0);
  await expect(page).not.toHaveTitle(new RegExp(name));
  await page.screenshot({ path: info.outputPath("portal-sso-locked.png") });

  await signIn.click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await expect(page).toHaveURL(path);
  await expect(page.getByRole("heading", { name: t("portal.noResults") })).toBeVisible();
  await page.screenshot({ path: info.outputPath("portal-sso-unlocked.png") });
});
