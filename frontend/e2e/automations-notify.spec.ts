import { randomUUID } from "node:crypto";
import path from "node:path";
import type { APIRequestContext, Page } from "@playwright/test";
import { E2E_DIR, expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

/**
 * Rule notifications (`/admin/automations`): a template that notifies, turned on and fired by a
 * card change; a Run now over two cards that arrives as one summary; and the runs chip on a card.
 */
const RULES = "/admin/automations";
const RULE_URL = /\/admin\/automations\/rules\/([0-9a-f-]{36})$/;
const TEMPLATE = "templates.initiative-kickoff";

/** For the owner's visual check; taken only after the screen's assertion passed. */
const shot = (page: Page, name: string) =>
  page.screenshot({ path: path.join(E2E_DIR, "..", "test-results", "visual-pr2", `${name}.png`) });

const ruleIds: string[] = [];
const decisionTitles: string[] = [];
let scratch: Scratch;

const me = async (api: APIRequestContext) =>
  (await json<{ id: string }>(await api.get("/api/v1/auth/me"))).id;

interface Notice {
  title: string;
  data?: { rule_id?: string };
}
const noticesOf = async (api: APIRequestContext, ruleId: string) =>
  (await json<{ items: Notice[] }>(await api.get("/api/v1/notifications?page_size=100"))).items.filter(
    (n) => n.data?.rule_id === ruleId,
  );

async function openBell(page: Page) {
  await gotoApp(page, "/");
  // The Dashboard rewrites the address with its resolved tab; a click before that is overridden.
  await expect(page).toHaveURL(/[?&]tab=/);
  await page.getByRole("button", { name: t("notifications:title") }).click();
}

/** An enabled notify rule over two throwaway Applications, started with Run now. */
async function runNotifyRule(api: APIRequestContext, label: string) {
  const stamp = randomUUID().slice(0, 8);
  const cards = [`E2E ${label} one ${stamp}`, `E2E ${label} two ${stamp}`];
  const ids: string[] = [];
  for (const name of cards) ids.push(await scratch.card("Application", name));
  const name = `E2E ${label} rule ${stamp}`;
  const rule = await json<{ id: string }>(
    await api.post("/api/v1/automations/rules", {
      data: {
        name,
        subject_type: "Application",
        trigger: { kind: "card.updated" },
        conditions: { mode: "all", members: [{ field: "name", op: "contains", value: stamp }] },
        actions: [
          {
            kind: "notify",
            recipients: [{ kind: "user", user_id: await me(api) }],
            title_template: "{{card.name}} needs a look",
            message_template: "Please review {{card.name}}.",
            summary_title_template: "{{rule.name}}: {{count}} cards",
          },
        ],
        options: { once_per_subject: true, reconcile: false },
        enabled: true,
      },
    }),
  );
  ruleIds.push(rule.id);
  await json(await api.post(`/api/v1/automations/rules/${rule.id}/run`));
  await expect.poll(async () => (await noticesOf(api, rule.id)).length).toBeGreaterThan(0);
  return { ruleId: rule.id, name, cards, ids };
}

test.beforeEach(({ page }) => {
  requireDisposableStack();
  scratch = new Scratch(page.request);
});

test.afterEach(async ({ page }) => {
  for (const id of ruleIds.splice(0)) await page.request.delete(`/api/v1/automations/rules/${id}`);
  const titles = decisionTitles.splice(0);
  if (titles.length) {
    const adrs = await json<{ id: string; title: string }[]>(await page.request.get("/api/v1/adr"));
    for (const adr of adrs.filter((a) => titles.includes(a.title))) {
      expect((await page.request.delete(`/api/v1/adr/${adr.id}`)).ok()).toBeTruthy();
    }
  }
  await scratch.dispose();
});

test("a template that notifies becomes a paused rule, is turned on and notifies the responsible person", async ({
  page,
}) => {
  const stamp = randomUUID().slice(0, 8);
  const cardName = `E2E kickoff ${stamp}`;
  const templateName = t(`automations:${TEMPLATE}.name`);
  let ruleId = "";

  const cardId = await scratch.card("Initiative", cardName, { lifecycle: { plan: "2020-01-01" } });
  await json(
    await page.request.post(`/api/v1/cards/${cardId}/stakeholders`, {
      data: { user_id: await me(page.request), role: "responsible" },
    }),
  );

  await test.step("Use this template opens the editor on a new paused rule", async () => {
    await gotoApp(page, `${RULES}/templates`);
    const card = page.getByRole("article", { name: templateName, exact: true });
    await expect(card).toContainText(t(`automations:${TEMPLATE}.description`));
    await shot(page, "templates-page");
    await card.getByRole("button", { name: t("automations:templates.use") }).click();
    await expect(page).toHaveURL(RULE_URL);
    ruleId = RULE_URL.exec(page.url())![1];
    ruleIds.push(ruleId);
    await expect(page.getByRole("textbox", { name: t("automations:editor.name") })).toHaveValue(templateName);
    const notify = page.getByRole("listitem", {
      name: t("automations:actions.card", { n: 2, name: t("automations:act.notify") }),
    });
    await expect(notify.getByRole("textbox", { name: t("automations:actions.notifyTitle"), exact: true })).toHaveValue(
      "{{card.name}} is now active",
    );
    await notify.scrollIntoViewIfNeeded();
    await shot(page, "editor-notify-action");
    const stored = await json<{ enabled: boolean }>(await page.request.get(`/api/v1/automations/rules/${ruleId}`));
    expect(stored.enabled).toBe(false);
  });

  await test.step("the editor turns it on, and it stays on after a reload", async () => {
    await page.getByRole("button", { name: t("automations:editor.turnOn") }).click();
    await expect(page.getByText(t("automations:notice.turnedOn"))).toBeVisible();
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: t("automations:editor.pause") })).toBeVisible();
  });

  await test.step("the Initiative entering its active phase reaches the bell", async () => {
    decisionTitles.push(`Kick-off of ${cardName}`);
    await json(
      await page.request.patch(`/api/v1/cards/${cardId}`, {
        data: { lifecycle: { plan: "2020-01-01", active: "2021-01-01" } },
      }),
    );
    await expect
      .poll(async () => (await noticesOf(page.request, ruleId)).map((n) => n.title))
      .toEqual([`${cardName} is now active`]);
    await openBell(page);
    await page.getByRole("button", { name: new RegExp(`${cardName} is now active`) }).click();
    await expect(page).toHaveURL(new RegExp(`/cards/${cardId}`));
  });
});

test("Run now over two cards sends one summary whose details show both", async ({ page }) => {
  const { ruleId, name, cards } = await runNotifyRule(page.request, "summary");
  const title = `${name}: 2 cards`;
  expect((await noticesOf(page.request, ruleId)).map((n) => n.title)).toEqual([title]);

  await openBell(page);
  await page.getByRole("button", { name: new RegExp(title) }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: title })).toBeVisible();
  await expect(dialog.getByText(t("notifications:detail.cards", { count: 2 }), { exact: true })).toBeVisible();
  for (const card of cards) await expect(dialog.getByRole("button", { name: card, exact: true })).toBeVisible();
  await shot(page, "summary-notification-dialog");
});

test("the runs chip on a card opens Activity filtered on that card", async ({ page }) => {
  const { cards, ids } = await runNotifyRule(page.request, "chip");
  const [cardName, otherName] = cards;

  await gotoApp(page, `/cards/${ids[0]}`);
  const chip = page.getByRole("link", { name: t("automations:chip.runs", { count: 1 }) });
  await expect(chip).toBeVisible();
  await shot(page, "card-header-chip");
  await chip.click();
  await expect(page).toHaveURL(new RegExp(`${RULES}/activity\\?card=${ids[0]}$`));
  await expect(page.getByRole("row").filter({ hasText: cardName })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: otherName })).toHaveCount(0);
});

test("the Settings tab offers the notification grouping window", async ({ page }) => {
  await gotoApp(page, `${RULES}/settings`);
  await expect(page.getByRole("textbox", { name: t("automations:settings.window.label") })).toBeVisible();
  await shot(page, "settings-tab");
});

test.describe("signed in as the viewer", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });

  test("the Templates page is closed", async ({ page }) => {
    await gotoApp(page, `${RULES}/templates`);
    await expect(page.getByRole("heading", { name: t("common:accessDenied.title") })).toBeVisible();
  });
});
