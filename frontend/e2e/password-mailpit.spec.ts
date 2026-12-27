import { randomUUID } from "node:crypto";
import type { APIRequestContext, Page } from "@playwright/test";
import { requireDisposableTarget } from "../scripts/disposable-target";
import { expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
import { t } from "./i18n";

const origin = requireDisposableTarget(process.env);
const host = process.env.GITHUB_ACTIONS === "true" ? "127.0.0.1" : "mailpit";
const settings = "/api/v1/settings/email";

// Real single-use links and passwords must not end up in the Playwright artifacts.
test.use({
  storageState: { cookies: [], origins: [] },
  trace: "off",
  screenshot: "off",
  video: "off",
});

async function readBaseUrl(admin: APIRequestContext): Promise<string> {
  const result = await admin.get(settings);
  expect(result.status()).toBe(200);
  const config = await result.json();
  const isolated =
    config.method === "smtp_basic" &&
    config.smtp_host === host &&
    config.smtp_port === 1025 &&
    config.smtp_tls === false &&
    config.smtp_user === "" &&
    config.smtp_password === "" &&
    config.smtp_from === "noreply@example.com";
  expect(isolated, "Only the isolated Mailpit transport may receive account emails").toBe(true);
  return config.app_base_url;
}

async function setBaseUrl(admin: APIRequestContext, url: string) {
  const response = await admin.patch(settings, { data: { app_base_url: url } });
  expect(response.status()).toBe(200);
  expect((await readBaseUrl(admin)) === url, "Application base URL saved").toBe(true);
}

type Kind = "set" | "reset";
type Message = { ID: string; To: { Address: string }[]; From: { Address: string } };

function mailHref(html: string, kind: Kind) {
  const path = `/auth/${kind}-password`;
  for (const [, href] of html.matchAll(/href=["']([^"']+)["']/gi)) {
    if (!href.includes(path)) continue;
    expect(href.startsWith(origin + path + "#token="), "Unexpected account link").toBe(true);
    expect(/^#token=[a-zA-Z0-9._-]+$/.test(new URL(href).hash)).toBe(true);
    return href;
  }
}

async function deliveredLink(inbox: APIRequestContext, email: string, kind: Kind) {
  let link = "";
  await expect
    .poll(
      async () => {
        const search = await inbox.get("search", { params: { query: `to:"${email}"` } });
        expect(search.status()).toBe(200);
        const { messages }: { messages: Message[] } = await search.json();
        for (const msg of messages) {
          if (
            msg.To.length !== 1 ||
            msg.To[0].Address !== email ||
            msg.From.Address !== "noreply@example.com"
          )
            continue;
          const response = await inbox.get("message/" + encodeURIComponent(msg.ID));
          expect(response.status()).toBe(200);
          const item = await response.json();
          expect(item.To[0].Address).toBe(email);
          const href = mailHref(item.HTML, kind);
          if (!href) continue;
          expect(item.Text.includes(href), "Plain text contains the same link as HTML").toBe(true);
          link = href;
          return true;
        }
        return false;
      },
      { message: `${kind} email delivered to the isolated Mailpit inbox` },
    )
    .toBe(true);
  return link;
}

async function post(page: Page, name: string, action: () => Promise<void>, status = 200) {
  const path = "/api/v1/auth/" + name;
  const [response] = await Promise.all([
    page.waitForResponse((r) => new URL(r.url()).pathname === path),
    action(),
  ]);
  expect(response.request().method()).toBe("POST");
  expect(response.url() === origin + path, name + " has no query string").toBe(true);
  expect(response.status(), name + " status").toBe(status);
  return response;
}

async function redeem(page: Page, kind: Kind, link: string, password: string) {
  const validate = kind === "set" ? "validate-setup-token" : "validate-reset-token";
  const prefix = `auth:${kind}Password.`;
  const open = async () => {
    try {
      await gotoApp(page, link);
    } catch {
      throw new Error("Cannot open the email link");
    }
  };
  const result = await post(page, validate, open);
  expect(result.request().postDataJSON().token === new URL(link).hash.slice(7)).toBe(true);
  await expect.poll(() => page.url() === `${origin}/auth/${kind}-password`).toBe(true);
  await page.getByLabel(t(prefix + "newPassword")).fill(password);
  await page.getByLabel(t(prefix + "confirmPassword")).fill(password);
  await post(page, kind + "-password", () =>
    page.getByRole("button", { name: t(prefix + "button") }).click(),
  );

  if (kind === "reset") {
    await expect(page.getByRole("alert")).toContainText(t(prefix + "successTitle"));
  } else {
    await expect.poll(() => new URL(page.url()).pathname !== "/auth/set-password").toBe(true);
    const me = await page.request.get("/api/v1/auth/me");
    expect(me.status()).toBe(200);
    expect((await me.json()).email).toBe((await result.json()).email);
    await page.context().clearCookies();
  }
  // Reopen from a fresh document even when the previous form was on the same route.
  await gotoApp(page, "about:blank");
  await post(page, validate, open, 404);
  await expect(page.getByRole("heading", { name: t(prefix + "invalidLink.title") })).toBeVisible();
}

async function checkLogin(page: Page, email: string, password: string, status: 200 | 401) {
  const result = await page.request.post("/api/v1/auth/login", {
    data: { email, password },
    maxRedirects: 0,
  });
  expect(result.status()).toBe(status);
  if (status === 401) {
    expect((await page.request.get("/api/v1/auth/me")).status()).toBe(401);
    return;
  }
  const [me] = await Promise.all([
    page.waitForResponse((r) => r.url() === origin + "/api/v1/auth/me"),
    gotoApp(page, "/inventory"),
  ]);
  expect(me.status()).toBe(200);
  expect((await me.json()).email).toBe(email);
}

test("Mailpit delivers single-use invitations and password resets", async ({
  page,
  playwright,
}) => {
  const admin = await playwright.request.newContext({
    baseURL: origin,
    storageState: STORAGE_STATE,
    maxRedirects: 0,
  });
  const inbox = await playwright.request.newContext({
    baseURL: `http://${host}:8025/api/v1/`,
    maxRedirects: 0,
  });
  const email = `area-e2e-${randomUUID()}@example.com`;
  const first = "Aa1!" + randomUUID();
  const second = "Bb2!" + randomUUID();
  let restore = false;
  let id: string | undefined;
  try {
    const before = await readBaseUrl(admin);
    expect(before === "" || before === origin, "Unexpected application URL").toBe(true);
    const recoveryLink = page.getByRole("link", { name: t("auth:login.forgotPassword") });
    if (before === "") {
      const [branding] = await Promise.all([
        page.waitForResponse("/api/v1/settings/login-branding"),
        gotoApp(page, "/"),
      ]);
      expect(branding.status()).toBe(200);
      expect((await branding.json()).smtp_configured).toBe(false);
      await expect(page.getByRole("button", { name: t("auth:login.submitLogin") })).toBeVisible();
      await expect(recoveryLink).toHaveCount(0);
      restore = true;
      await setBaseUrl(admin, origin);
    }
    const created = await admin.post("/api/v1/users", {
      data: {
        email,
        display_name: "Synthetic Mailpit",
        role: "member",
        auth_provider: "local",
        send_email: true,
      },
    });
    expect(created.status()).toBe(201);
    const user = await created.json();
    expect(user.email).toBe(email);
    id = user.id;
    expect(user.email_sent).toBe(true);
    await redeem(page, "set", await deliveredLink(inbox, email, "set"), first);

    await gotoApp(page, "/");
    await recoveryLink.click();
    await expect(page).toHaveURL("/auth/forgot-password");
    // The URL can change while the login form still shows the same Email label.
    await expect(page.getByRole("heading", { name: t("auth:forgotPassword.title") })).toBeVisible();
    const recoveryEmail = page.getByLabel(t("auth:forgotPassword.email"));
    await recoveryEmail.fill(email);
    await expect(recoveryEmail).toHaveValue(email);
    await post(page, "forgot-password", () =>
      page.getByRole("button", { name: t("auth:forgotPassword.submit") }).click(),
    );
    await expect(page.getByRole("alert")).toContainText(t("auth:forgotPassword.successTitle"));
    await redeem(page, "reset", await deliveredLink(inbox, email, "reset"), second);
    await checkLogin(page, email, first, 401);
    await checkLogin(page, email, second, 200);
  } finally {
    try {
      if (id) expect((await admin.delete("/api/v1/users/" + id)).status()).toBe(204);
    } finally {
      if (restore) await setBaseUrl(admin, "");
      await inbox.dispose();
      await admin.dispose();
    }
  }
});
