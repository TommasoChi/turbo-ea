import { randomBytes, randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

/**
 * The "Call another system" action (`/admin/automations`): hosts and secrets in Settings, the provider
 * template, a test run, a refused call in Activity, and a rule that may not be turned on.
 * `localhost` is loopback, so the server refuses it before connecting: nothing leaves the stack.
 */
const RULES = "/admin/automations";
const API = "/api/v1/automations";
const RULE_URL = /\/admin\/automations\/rules\/([0-9a-f-]{36})$/;
const TEMPLATE = "templates.new-provider-webhook";

const ruleIds: string[] = [];
const secretNames: string[] = [];
let scratch: Scratch;
let settingsBefore: Record<string, unknown> | undefined;

const esc = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const pick = async (page: Page, scope: Page | Locator, label: string, option: string) => {
  await scope.getByRole("combobox", { name: new RegExp(`^${esc(label)}`) }).click();
  await page.getByRole("option", { name: option, exact: true }).click();
};
const panel = (page: Page) => page.getByRole("region", { name: t("automations:panel.title") });
const webhookCard = (page: Page) =>
  page.getByRole("listitem", { name: t("automations:actions.card", { n: 1, name: t("automations:act.webhook") }) });
const enabledOf = async (api: APIRequestContext, id: string) =>
  (await json<{ enabled: boolean }>(await api.get(`${API}/rules/${id}`))).enabled;

test.beforeEach(async ({ page }) => {
  requireDisposableStack();
  scratch = new Scratch(page.request);
  settingsBefore = undefined;
});

test.afterEach(async ({ page }) => {
  for (const id of ruleIds.splice(0)) {
    expect((await page.request.delete(`${API}/rules/${id}`)).ok()).toBeTruthy();
  }
  for (const name of secretNames.splice(0)) {
    const response = await page.request.delete(`${API}/webhook-secrets/${name}`);
    expect([204, 404]).toContain(response.status());
  }
  if (settingsBefore) await json(await page.request.put(`${API}/settings`, { data: settingsBefore }));
  await scratch.dispose();
});

test("a provider webhook is set up from the template, and its refused call shows once in Activity", async ({
  page,
}, testInfo) => {
  const stamp = randomUUID().slice(0, 8);
  const secretName = `e2e-${stamp}`;
  const secretValue = randomBytes(24).toString("hex");
  const first = `E2E webhook one ${stamp}`;
  const second = `E2E webhook two ${stamp}`;
  const firstId = await scratch.card("Provider", first);
  let ruleId = "";

  await test.step("Settings takes an allowed host and a secret whose value is never shown again", async () => {
    settingsBefore = await json<Record<string, unknown>>(await page.request.get(`${API}/settings`));
    await gotoApp(page, `${RULES}/settings`);
    const hosts = page.getByRole("textbox", { name: t("automations:settings.hosts.label") });
    await hosts.fill("localhost");
    await page.getByRole("button", { name: t("common:actions.save"), exact: true }).click();
    await expect(page.getByText(t("automations:notice.settingsSaved"))).toBeVisible();

    secretNames.push(secretName);
    const name = page.getByRole("textbox", { name: t("automations:settings.secrets.name") });
    const value = page.getByLabel(t("automations:settings.secrets.value"), { exact: true });
    await name.fill(secretName);
    await value.fill(secretValue);
    await page.getByRole("button", { name: t("automations:settings.secrets.save") }).click();
    await expect(page.getByText(t("automations:settings.secrets.saved"))).toBeVisible();
    await expect(value).toHaveValue("");

    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(hosts).toHaveValue("localhost");
    await expect(
      page.getByRole("button", { name: t("automations:settings.secrets.deleteName", { name: secretName }) }),
    ).toBeVisible();
    await expect(value).toHaveValue("");
    // A boolean, so a failure never prints the secret.
    expect((await page.content()).includes(secretValue)).toBe(false);
    const listed = await (await page.request.get(`${API}/webhook-secrets`)).text();
    expect(listed.includes(secretValue)).toBe(false);
    await page.screenshot({ path: testInfo.outputPath("webhook-settings-desktop.png"), fullPage: true });
  });

  await test.step("the template opens a paused rule that names the host to fix", async () => {
    await gotoApp(page, `${RULES}/templates`);
    const card = page.getByRole("article", { name: t(`automations:${TEMPLATE}.name`), exact: true });
    await expect(card).toContainText(t(`automations:${TEMPLATE}.description`));
    // Field names arrive after the cards and move them: a click before that can miss the button.
    await expect(page.getByRole("main")).not.toContainText(t("automations:sum.unknownField"));
    await card.getByRole("button", { name: t("automations:templates.use") }).click();
    await expect(page).toHaveURL(RULE_URL);
    ruleId = RULE_URL.exec(page.url())![1];
    ruleIds.push(ruleId);
    await expect(panel(page)).toContainText(
      t("automations:problems.webhook_host_not_allowed", { host: "hooks.example.invalid" }),
    );
    expect(await enabledOf(page.request, ruleId)).toBe(false);
    await page.screenshot({ path: testInfo.outputPath("webhook-template-problem-desktop.png"), fullPage: true });
  });

  await test.step("with a listed address, a secret and a condition, the test run counts one call", async () => {
    await page.getByRole("textbox", { name: t("automations:editor.name") }).fill(`E2E webhook ${stamp}`);
    const action = webhookCard(page);
    await action.getByRole("textbox", { name: t("automations:webhook.url") }).fill("https://localhost/hook");
    await expect(action).toContainText(t("automations:webhook.hosts", { hosts: "localhost" }));
    await pick(page, action, t("automations:webhook.secret"), secretName);

    const group = page.getByRole("group", { name: t("automations:conditions.root"), exact: true });
    await group.getByRole("button", { name: t("automations:conditions.add"), exact: true }).click();
    await pick(page, group, t("automations:conditions.field"), t("automations:field.name"));
    await pick(page, group, t("automations:conditions.operator"), t("automations:operator.contains"));
    await group.getByRole("textbox", { name: t("automations:value.value") }).fill(stamp);
    await expect(panel(page)).toContainText(t("automations:panel.ready"));

    await page.getByRole("button", { name: t("automations:editor.testRun") }).click();
    const dialog = page.getByRole("dialog");
    await expect(
      dialog.getByText(
        t("automations:testRun.would", { list: t("automations:counts.would.webhooks", { count: 1 }) }),
      ),
    ).toBeVisible();
    await expect(dialog.getByRole("link", { name: first, exact: true })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("webhook-test-run-desktop.png") });
    await dialog.getByRole("button", { name: t("common:actions.close") }).click();
  });

  await test.step("on 'When updated' the rule is saved, survives a reload and is turned on", async () => {
    await pick(page, page, t("automations:when.starts"), t("automations:trigger.card_updated"));
    await page.getByRole("button", { name: t("common:actions.save") }).click();
    await expect(page.getByText(t("automations:notice.saved"))).toBeVisible();
    await page.reload({ waitUntil: "domcontentloaded" });
    const action = webhookCard(page);
    await expect(action.getByRole("textbox", { name: t("automations:webhook.url") })).toHaveValue(
      "https://localhost/hook",
    );
    await expect(
      action.getByRole("combobox", { name: new RegExp(`^${esc(t("automations:webhook.secret"))}`) }),
    ).toContainText(secretName);
    await page.getByRole("button", { name: t("automations:editor.turnOn") }).click();
    await expect(page.getByText(t("automations:notice.turnedOn"))).toBeVisible();
  });

  const rows = (cardName: string) => page.getByRole("row").filter({ hasText: cardName });
  const edit = async (id: string, description: string) =>
    json(await page.request.patch(`/api/v1/cards/${id}`, { data: { description } }));
  const activityShows = (cardName: string) =>
    expect(async () => {
      await gotoApp(page, `${RULES}/activity?rule=${ruleId}`);
      await expect(rows(cardName)).toBeVisible({ timeout: 5_000 });
    }).toPass({ timeout: 60_000 });

  await test.step("an edited Provider gives one failed row naming the refused host", async () => {
    await edit(firstId, "first edit");
    await activityShows(first);
    await expect(rows(first)).toContainText(t("automations:outcome.failed"));
    await expect(rows(first)).toContainText(
      t("automations:failure.webhook_address_refused", { host: "localhost" }),
    );
    await page.screenshot({ path: testInfo.outputPath("webhook-refused-call-desktop.png") });
  });

  await test.step("editing it again adds no row", async () => {
    await edit(firstId, "second edit");
    // Changes are taken in order: a later card's row means the second edit has been dealt with.
    const secondId = await scratch.card("Provider", second);
    await edit(secondId, "first edit");
    await activityShows(second);
    await expect(rows(first)).toHaveCount(1);
  });
});

test("a rule calling a host that is not listed cannot be turned on and says why", async ({ page }, testInfo) => {
  const stamp = randomUUID().slice(0, 8);
  const host = "not-listed.example.invalid";
  const rule = await json<{ id: string }>(
    await page.request.post(`${API}/rules`, {
      data: {
        name: `E2E webhook unlisted ${stamp}`,
        subject_type: "Provider",
        trigger: { kind: "card.updated" },
        conditions: { mode: "all", members: [{ field: "name", op: "contains", value: stamp }] },
        actions: [{ kind: "webhook", url: `https://${host}/hook` }],
        options: { once_per_subject: true, reconcile: false },
        enabled: false,
      },
    }),
  );
  ruleIds.push(rule.id);
  const why = t("automations:problems.webhook_host_not_allowed", { host });

  await gotoApp(page, `${RULES}/rules/${rule.id}`);
  await expect(panel(page)).toContainText(why);
  await page.getByRole("button", { name: t("automations:editor.turnOn") }).click();
  await expect(page.getByText(t("automations:notice.turnOnRefused", { count: 1 }))).toBeVisible();
  await expect(panel(page)).toContainText(why);
  await page.screenshot({ path: testInfo.outputPath("webhook-turn-on-refused-desktop.png"), fullPage: true });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: t("automations:editor.turnOn") })).toBeVisible();
  expect(await enabledOf(page.request, rule.id)).toBe(false);
});

test.describe("signed in as the viewer", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });

  test("the signing secret names are refused", async ({ page }) => {
    expect((await page.request.get(`${API}/webhook-secrets`)).status()).toBe(403);
  });
});
