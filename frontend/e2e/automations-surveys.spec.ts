import { randomUUID } from "node:crypto";
import type { APIRequestContext, BrowserContext, Page } from "@playwright/test";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { clickMenuItem } from "./menu-support";
import { contextAs, json, requireDisposableStack, Scratch } from "./ppm-support";

/**
 * Rules and surveys (`/admin/automations`): a scheduled rule that sends one survey (test run,
 * Run now, results, My Surveys, Rollback) and a rule about surveys that reminds people.
 */
const RULES = "/admin/automations";
const RULE_URL = /\/admin\/automations\/rules\/([0-9a-f-]{36})$/;
const ROLE_KEY = "technicalApplicationOwner";
// Metamodel labels of the demo seed, not translation keys.
const ROLE = "Technical Application Owner";
const FIELD = "Business Criticality";
// Wide enough that AG Grid draws the Audit Log column (it only renders visible columns).
test.use({ viewport: { width: 1600, height: 900 } });

const esc = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const combo = (page: Page, label: string) =>
  page.getByRole("combobox", { name: new RegExp(`^${esc(label)}`) });
const pick = async (page: Page, label: string, option: string) => {
  await combo(page, label).click();
  await page.getByRole("option", { name: option, exact: true }).click();
};
const textbox = (page: Page, key: string) =>
  page.getByRole("textbox", { name: t(`automations:${key}`), exact: true });
const people = (count: number) => t("automations:activity.people", { count });
const cardsWord = (count: number) => t("automations:activity.cards", { count });

interface Survey {
  id: string;
  name: string;
  status: string;
}
const surveysNamed = async (api: APIRequestContext, stamp: string) =>
  (await json<Survey[]>(await api.get("/api/v1/surveys"))).filter((s) => s.name.includes(stamp));

/** A throwaway Application whose Technical Application Owner is the stored admin. */
async function ownedCard(api: APIRequestContext, scratch: Scratch, name: string) {
  const me = await json<{ id: string }>(await api.get("/api/v1/auth/me"));
  const id = await scratch.card("Application", name);
  await json(await api.post(`/api/v1/cards/${id}/stakeholders`, { data: { user_id: me.id, role: ROLE_KEY } }));
  return id;
}

/** Opens a new rule, names it and picks what it is about; a schedule is chosen for a card type. */
async function newRule(page: Page, name: string, about: string) {
  await gotoApp(page, `${RULES}/rules/new`);
  await expect(page.getByRole("heading", { name: t("automations:editor.newTitle") })).toBeVisible();
  await textbox(page, "editor.name").fill(name);
  await pick(page, t("automations:when.cardType"), about);
}

async function nameContains(page: Page, fieldLabel: string, value: string) {
  const group = page.getByRole("group", { name: t("automations:conditions.root"), exact: true });
  await group.getByRole("button", { name: t("automations:conditions.add"), exact: true }).click();
  await pick(page, t("automations:conditions.field"), fieldLabel);
  await pick(page, t("automations:conditions.operator"), t("automations:operator.contains"));
  await group.getByRole("textbox", { name: t("automations:value.value") }).fill(value);
}

async function addAction(page: Page, kind: string) {
  await page.getByRole("button", { name: t("automations:actions.add"), exact: true }).click();
  await clickMenuItem(page, new RegExp(`${esc(t(`automations:act.${kind}`))}$`));
}

/** Saves the new rule and returns its id. */
async function saveRule(page: Page) {
  await page.getByRole("button", { name: t("common:actions.save") }).click();
  await expect(page).toHaveURL(RULE_URL);
  await expect(page.getByText(t("automations:notice.saved"))).toBeVisible();
  return RULE_URL.exec(page.url())![1];
}

async function turnOn(page: Page) {
  await page.getByRole("button", { name: t("automations:editor.turnOn") }).click();
  await expect(page.getByRole("button", { name: t("automations:editor.pause") })).toBeVisible();
}

/** Run now from the rule's card in the list; returns the dialog holding the result. */
async function runNow(page: Page, ruleName: string) {
  await gotoApp(page, RULES);
  await page.getByRole("searchbox", { name: t("automations:list.search") }).fill(ruleName);
  const card = page
    .getByTestId("automation-rule-card")
    .filter({ has: page.getByRole("link", { name: ruleName, exact: true }) });
  await card.getByRole("button", { name: t("automations:card.moreActions") }).click();
  await clickMenuItem(page, t("automations:menu.run"));
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: t("automations:run.confirm") }).click();
  await expect(dialog.getByRole("link", { name: t("automations:run.activity") })).toBeVisible();
  return dialog;
}

test("a survey rule tests, sends one survey once, links its results and is rolled back", async ({ page }) => {
  test.slow(); // a whole journey: eight page loads, well past one test's budget on the stack
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const stamp = randomUUID().slice(0, 8);
  const cards = [`E2E survey card A ${stamp}`, `E2E survey card B ${stamp}`];
  const ruleName = `E2E survey rule ${stamp}`;
  const surveyName = `E2E survey ${stamp}`;
  const sent = t("automations:delivery.survey_sent", { people: people(1), cards: cardsWord(2) });
  let ruleId: string | undefined;

  try {
    for (const name of cards) await ownedCard(page.request, scratch, name);

    await test.step("the editor builds a scheduled rule that sends a survey", async () => {
      await newRule(page, ruleName, "Application");
      await pick(page, t("automations:when.starts"), t("automations:trigger.schedule"));
      await nameContains(page, t("automations:field.name"), stamp);
      await addAction(page, "send_survey");
      await textbox(page, "survey.name").fill(surveyName);
      await textbox(page, "survey.message").fill("Please check your applications.");
      await combo(page, t("automations:survey.roles")).click();
      await page.getByRole("option", { name: ROLE }).click();
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: t("automations:survey.addField") }).click();
      await clickMenuItem(page, FIELD);
      ruleId = await saveRule(page);
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(textbox(page, "survey.name")).toHaveValue(surveyName);
      await expect(combo(page, t("automations:survey.roles"))).toContainText(ROLE);
      await expect(combo(page, FIELD)).toContainText(t("automations:survey.maintain"));
    });

    await test.step("the test run says one survey and one person, and creates no survey", async () => {
      await page.getByRole("button", { name: t("automations:editor.testRun") }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog).toContainText(
        t("automations:testRun.would", { list: t("automations:counts.would.surveys", { count: 1 }) }),
      );
      await expect(dialog).toContainText(
        t("automations:delivery.survey_sent_would", { people: people(1), cards: cardsWord(2) }),
      );
      expect(await surveysNamed(page.request, stamp)).toEqual([]);
      await dialog.getByRole("button", { name: t("common:actions.close") }).click();
    });

    await test.step("turned on, Run now sends the survey", async () => {
      await turnOn(page);
      const dialog = await runNow(page, ruleName);
      await expect(dialog).toContainText(
        t("automations:runResult.did", { list: t("automations:counts.did.surveys", { count: 1 }) }),
      );
      await expect(dialog).toContainText(sent);
      await expect.poll(async () => (await surveysNamed(page.request, stamp)).map((s) => s.status)).toEqual(["active"]);
    });

    await test.step("the Activity row opens the survey's results", async () => {
      const [survey] = await surveysNamed(page.request, stamp);
      await gotoApp(page, `${RULES}/activity?rule=${ruleId}`);
      const row = page.getByRole("row").filter({ hasText: sent });
      await expect(row).toContainText(t("automations:startedBy.survey"));
      await row.getByRole("link", { name: sent, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`/admin/surveys/${survey.id}/results$`));
      await expect(page.getByRole("heading", { name: survey.name })).toBeVisible();
    });

    await test.step("My Surveys lists both cards", async () => {
      await gotoApp(page, "/todos?tab=surveys");
      for (const name of cards) await expect(page.getByText(name, { exact: true })).toBeVisible();
    });

    await test.step("a second Run now sends nothing", async () => {
      const dialog = await runNow(page, ruleName);
      await expect(dialog).toContainText(t("automations:runResult.nothing"));
      await expect(dialog).toContainText(t("automations:runResult.alreadyActed", { count: 2 }));
      expect(await surveysNamed(page.request, stamp)).toHaveLength(1);
    });

    await test.step("Rollback of the batch closes the survey", async () => {
      await gotoApp(page, `${RULES}/activity?rule=${ruleId}`);
      const row = page.getByRole("row").filter({ hasText: sent });
      await row.getByRole("button", { name: t("automations:activity.auditLink") }).click();
      // The buttons carry an icon ligature ("undo Roll back"), so the name is matched by its end.
      const rollback = new RegExp(`${esc(t("admin:auditLog.batch.rollback"))}$`);
      await page.getByRole("button", { name: rollback }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: rollback }).click();
      await expect(dialog).toBeHidden();
      await expect.poll(async () => (await surveysNamed(page.request, stamp)).map((s) => s.status)).toEqual(["closed"]);
    });
  } finally {
    if (ruleId) await page.request.delete(`/api/v1/automations/rules/${ruleId}`);
    for (const s of await surveysNamed(page.request, stamp)) await page.request.delete(`/api/v1/surveys/${s.id}`);
    await scratch.dispose();
  }
});

test("a rule about surveys is scheduled, only reminds or notifies, and reminds nobody on the first day", async ({ page }) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const stamp = randomUUID().slice(0, 8);
  const ruleName = `E2E reminder rule ${stamp}`;
  let ruleId: string | undefined;

  try {
    const cardId = await ownedCard(page.request, scratch, `E2E reminded card ${stamp}`);
    const survey = await json<Survey>(
      await page.request.post("/api/v1/surveys", {
        data: {
          name: `E2E pending survey ${stamp}`,
          target_type_key: "Application",
          target_filters: { card_ids: [cardId] },
          target_roles: [ROLE_KEY],
          fields: [{ key: "businessCriticality", action: "confirm" }],
        },
      }),
    );
    await json(await page.request.post(`/api/v1/surveys/${survey.id}/send`));

    await test.step("the editor offers only the schedule and the survey actions", async () => {
      await newRule(page, ruleName, t("automations:subject.surveys"));
      await expect(combo(page, t("automations:when.starts"))).toContainText(t("automations:trigger.schedule"));
      await combo(page, t("automations:when.starts")).click();
      await expect(page.getByRole("option")).toHaveText([t("automations:trigger.schedule")]);
      await page.keyboard.press("Escape");
      await nameContains(page, t("automations:field.name"), stamp);
      await page.getByRole("button", { name: t("automations:actions.add"), exact: true }).click();
      const offered = ["remind_survey", "notify", "stop", "webhook"];
      await expect(page.getByRole("menuitem")).toHaveCount(offered.length);
      for (const kind of offered) {
        await expect(page.getByRole("menuitem", { name: t(`automations:act.${kind}`) })).toBeVisible();
      }
      await clickMenuItem(page, new RegExp(`${esc(t("automations:act.remind_survey"))}$`));
      await textbox(page, "survey.afterDays").fill("1");
      await textbox(page, "actions.notifyTitle").fill("E2E reminder {{count}}");
      ruleId = await saveRule(page);
      await turnOn(page);
    });

    await test.step("Run now on a survey sent today reminds nobody and says so", async () => {
      const dialog = await runNow(page, ruleName);
      await expect(dialog).toContainText(t("automations:delivery.nobody_to_remind"));
      const { items } = await json<{ items: { data?: { rule_id?: string } }[] }>(
        await page.request.get("/api/v1/notifications?page_size=100"),
      );
      expect(items.filter((n) => n.data?.rule_id === ruleId)).toEqual([]);
    });

    await test.step("Activity records it as a survey reminder", async () => {
      await gotoApp(page, `${RULES}/activity?rule=${ruleId}`);
      const row = page.getByRole("row").filter({ hasText: t("automations:delivery.nobody_to_remind") });
      await expect(row).toContainText(t("automations:startedBy.survey_reminder"));
    });
  } finally {
    if (ruleId) await page.request.delete(`/api/v1/automations/rules/${ruleId}`);
    for (const s of await surveysNamed(page.request, stamp)) await page.request.delete(`/api/v1/surveys/${s.id}`);
    await scratch.dispose();
  }
});

test("without surveys.manage a rule cannot be given a survey to send", async ({ page, browser }) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const role = `e2e_rules_${randomUUID().slice(0, 8)}`;
  let roleCreated = false;
  let context: BrowserContext | undefined;

  try {
    await json(
      await page.request.post("/api/v1/roles", {
        data: {
          key: role,
          label: role,
          permissions: { "inventory.view": true, "automations.view": true, "automations.manage": true },
        },
      }),
    );
    roleCreated = true;
    context = await contextAs(browser, await scratch.user(role));
    const author = await context.newPage();

    await test.step("the template that sends a survey is disabled and says why", async () => {
      await gotoApp(author, `${RULES}/templates`);
      const card = author.getByRole("article", { name: t("automations:templates.quarterly-data-refresh.name") });
      await expect(card).toContainText(t("automations:problems.survey_permission_required"));
      await expect(card.getByRole("button", { name: t("automations:templates.use") })).toBeDisabled();
    });

    await test.step("a scheduled rule does not offer to send one", async () => {
      await newRule(author, "E2E no survey", "Application");
      await pick(author, t("automations:when.starts"), t("automations:trigger.schedule"));
      await author.getByRole("button", { name: t("automations:actions.add"), exact: true }).click();
      await expect(author.getByRole("menuitem", { name: t("automations:act.notify") })).toBeVisible();
      await expect(author.getByRole("menuitem", { name: t("automations:act.send_survey") })).toHaveCount(0);
    });

    await test.step("the API refuses the same rule", async () => {
      const res = await author.request.post("/api/v1/automations/rules", {
        data: {
          name: `E2E no survey ${role}`,
          subject_type: "Application",
          trigger: { kind: "schedule", cron: "0 7 * * 1" },
          conditions: { mode: "all", members: [] },
          actions: [
            {
              kind: "send_survey",
              name_template: "E2E refused",
              roles: [ROLE_KEY],
              fields: [{ key: "businessCriticality", action: "confirm" }],
            },
          ],
          options: { once_per_subject: true, reconcile: false },
        },
      });
      expect(res.status(), await res.text()).toBe(422);
      expect(await res.text()).toContain("survey_permission_required");
    });
  } finally {
    await context?.close();
    await scratch.dispose();
    if (roleCreated) await json(await page.request.post(`/api/v1/roles/${role}/archive`));
  }
});

test.describe("signed in as the viewer", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });

  test("the vocabulary of rules about surveys is refused", async ({ request }) => {
    const res = await request.get("/api/v1/automations/vocabulary?type=__surveys__");
    expect(res.status()).toBe(403);
  });
});
