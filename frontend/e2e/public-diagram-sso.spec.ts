import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test.use({ storageState: { cookies: [], origins: [] } });

test("an SSO diagram reveals its name only after sign-in", async ({ page }, info) => {
  const slug = "e2e-sso-diagram";
  const path = `/embed/diagram/${slug}`;
  const api = `/api/v1/diagrams/public/${slug}`;
  const name = "NexaTech confidential roadmap";
  const title = new RegExp(name);
  const sso = { provider_name: "Demo", client_id: "demo", authorization_endpoint: "/e2e-idp" };
  let signedIn = false;

  // Even a legacy gate that supplies the name must not reveal it on the locked page.
  await page.route(`**${api}/gate`, (route) =>
    route.fulfill({ json: { access_mode: "sso", name, sso } }),
  );
  await page.route(`**${api}`, (route) =>
    signedIn
      ? route.fulfill({ json: { name, xml: "" } })
      : route.fulfill({ status: 401, json: { detail: "portal_locked" } }),
  );
  // The silent attempt fails. Only an interactive visit to this local IdP succeeds.
  await page.route((url) => url.pathname === "/e2e-idp", async (route) => {
    signedIn = new URL(route.request().url()).searchParams.get("prompt") !== "none";
    await route.fulfill({ status: 302, headers: { location: path } });
  });

  await gotoApp(page, path);
  const signIn = page.getByRole("button", {
    name: t("diagrams:public.locked.signIn", { provider: sso.provider_name }),
  });
  await expect(signIn).toBeVisible();
  await expect(page.getByRole("heading", { name: t("diagrams:viewer.title") })).toBeVisible();
  await expect(page.getByText(name)).toHaveCount(0);
  await expect(page).not.toHaveTitle(title);
  await page.screenshot({ path: info.outputPath("diagram-sso-locked.png") });

  await signIn.click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page).toHaveTitle(title);
});
