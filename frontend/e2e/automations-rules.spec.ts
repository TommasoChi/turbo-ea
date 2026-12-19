import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { clickMenuItem } from "./menu-support";
import { json, requireDisposableStack } from "./ppm-support";

/** The Rules tab and the rule editor of Automations (`/admin/automations`). */
const RULES = "/admin/automations";
const RULE_URL = /\/admin\/automations\/rules\/([0-9a-f-]{36})$/;
// The names the demo seed gives its five paused rules (`seed_demo_automations.py`).
const DEMO_RULES = [
  "New application without a business capability",
  "End of life within 180 days",
  "Application without a technical owner",
  "Application entered phase-out",
  "Interface added to an approved application",
];
const TYPE = "Application";

const esc = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// A MUI select is a combobox named by its label and the value it shows, so the label opens the name.
const combo = (scope: Page | Locator, label: string) =>
  scope.getByRole("combobox", { name: new RegExp(`^${esc(label)}`) });
const pick = async (page: Page, scope: Page | Locator, label: string, option: string) => {
  await combo(scope, label).click();
  await page.getByRole("option", { name: option, exact: true }).click();
};

/** Stands in for the problem text, so the card's own wording is read from its translation in any language. */
const PROBLEM_MARK = "\u2063";
const nameBox = (page: Page) => page.getByRole("textbox", { name: t("automations:editor.name") });
const conditions = (page: Page) =>
  page.getByRole("group", { name: t("automations:conditions.root"), exact: true });
const todoCard = (page: Page) =>
  page.getByRole("listitem", {
    name: t("automations:actions.card", { n: 1, name: t("automations:act.create_todo") }),
  });
const panel = (page: Page) => page.getByRole("region", { name: t("automations:panel.title") });
const ruleCard = (page: Page, name: string) =>
  page.getByTestId("automation-rule-card").filter({ has: page.getByRole("link", { name, exact: true }) });
const fixCount = (count: number) => t("automations:panel.fix", { count });

interface Spec {
  name: string;
  stamp: string;
  /** Leave the condition without a value: the rule then has one thing to fix. */
  noValue?: boolean;
}

/** Fills a new rule: Application, when updated (the default), name contains <stamp>, one to-do for the person who triggered it. */
async function fillNewRule(page: Page, { name, stamp, noValue }: Spec) {
  await gotoApp(page, `${RULES}/rules/new`);
  await expect(page.getByRole("heading", { name: t("automations:editor.newTitle") })).toBeVisible();
  await nameBox(page).fill(name);
  await pick(page, page, t("automations:when.cardType"), TYPE);
  await expect(combo(page, t("automations:when.starts"))).toContainText(t("automations:trigger.card_updated"));

  const group = conditions(page);
  await group.getByRole("button", { name: t("automations:conditions.add"), exact: true }).click();
  await pick(page, group, t("automations:conditions.field"), t("automations:field.name"));
  await pick(page, group, t("automations:conditions.operator"), t("automations:operator.contains"));
  if (!noValue) await group.getByRole("textbox", { name: t("automations:value.value") }).fill(stamp);

  await page.getByRole("button", { name: t("automations:actions.add"), exact: true }).click();
  await clickMenuItem(page, t("automations:act.create_todo"));
  const todo = todoCard(page);
  await todo.getByRole("textbox", { name: t("automations:actions.todoText") }).fill("E2E check {{card.name}}");
  await pick(page, todo, t("automations:refs.who"), t("automations:refs.person.actor"));
}

/** What the saved form must hold, right after Save and again after a reload. */
async function expectRuleForm(page: Page, { name, stamp }: Spec) {
  await expect(page.getByRole("heading", { name: t("automations:editor.editTitle") })).toBeVisible();
  await expect(nameBox(page)).toHaveValue(name);
  await expect(combo(page, t("automations:when.cardType"))).toContainText(TYPE);
  await expect(combo(page, t("automations:when.starts"))).toContainText(t("automations:trigger.card_updated"));
  const group = conditions(page);
  await expect(combo(group, t("automations:conditions.field"))).toContainText(t("automations:field.name"));
  await expect(combo(group, t("automations:conditions.operator"))).toContainText(t("automations:operator.contains"));
  await expect(group.getByRole("textbox", { name: t("automations:value.value") })).toHaveValue(stamp);
  const todo = todoCard(page);
  await expect(todo.getByRole("textbox", { name: t("automations:actions.todoText") })).toHaveValue(
    "E2E check {{card.name}}",
  );
  await expect(combo(todo, t("automations:refs.who"))).toContainText(t("automations:refs.person.actor"));
}

const ruleIdOf = (page: Page) => RULE_URL.exec(page.url())![1];

async function dropRule(api: APIRequestContext, id: string | undefined) {
  if (id) await api.delete(`/api/v1/automations/rules/${id}`); // a 404 means the test already deleted it
}

test.beforeEach(() => requireDisposableStack());

test("the Automations entry follows Surveys and lists the five demo rules, all paused", async ({ page }, testInfo) => {
  await gotoApp(page, "/");
  // The Dashboard rewrites the address with its resolved tab when /dashboards answers; a click before that is overridden.
  await expect(page).toHaveURL(/[?&]tab=/);
  await page.getByRole("button").filter({ hasText: "account_circle" }).click();
  const items = await page.getByRole("menuitem").allInnerTexts();
  const at = (key: string) => items.findIndex((text) => text.includes(t(`nav:${key}`)));
  expect(at("admin.surveys")).toBeGreaterThan(-1);
  expect(at("admin.automations")).toBe(at("admin.surveys") + 1);

  await clickMenuItem(page, t("nav:admin.automations"));
  await expect(page).toHaveURL(new RegExp(`${RULES}$`));
  await expect(page.getByRole("heading", { name: t("automations:title") })).toBeVisible();
  for (const name of DEMO_RULES) {
    const card = ruleCard(page, name);
    await expect(card).toBeVisible();
    await expect(card.getByRole("switch", { name: t("automations:card.switch", { name }) })).not.toBeChecked();
  }
  await page.screenshot({ path: testInfo.outputPath("automations-rules-list-desktop.png"), fullPage: true });
});

test("a rule built from scratch reads as a sentence, saves to its own address, survives a reload and is deleted", async ({
  page,
}, testInfo) => {
  const stamp = randomUUID().slice(0, 8);
  const spec: Spec = { name: `E2E rule ${stamp}`, stamp };
  let id: string | undefined;
  try {
    await test.step("the sentence reads the rule back in words", async () => {
      await fillNewRule(page, spec);
      const sentence = panel(page);
      await expect(sentence).toContainText(t("automations:sum.when.card_updated", { type: TYPE }));
      await expect(sentence).toContainText(`${t("automations:field.name")} ${t("automations:operator.contains")}`);
      await expect(sentence).toContainText(stamp);
      await expect(sentence).toContainText(t("automations:panel.ready"));
      await expect(page.getByRole("button", { name: t("automations:editor.turnOn") })).toBeDisabled();
      await page.screenshot({ path: testInfo.outputPath("automations-editor-new-desktop.png"), fullPage: true });
    });

    await test.step("Save moves to /rules/<id> and the form still holds the rule", async () => {
      await page.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(page).toHaveURL(RULE_URL);
      id = ruleIdOf(page);
      await expect(page.getByText(t("automations:notice.saved"))).toBeVisible();
      await expectRuleForm(page, spec);
      await page.screenshot({ path: testInfo.outputPath("automations-editor-saved-desktop.png"), fullPage: true });
    });

    await test.step("a rename saves and is there after a reload", async () => {
      spec.name = `${spec.name} renamed`;
      await nameBox(page).fill(spec.name);
      await page.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(page.getByText(t("automations:notice.saved"))).toBeVisible();
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(nameBox(page)).toHaveValue(spec.name);
      await expectRuleForm(page, spec);
    });

    await test.step("the rule is in the list, paused and with nothing to fix", async () => {
      await gotoApp(page, RULES);
      await page.getByRole("searchbox", { name: t("automations:list.search") }).fill(stamp);
      const card = ruleCard(page, spec.name);
      await expect(card).toBeVisible();
      await expect(card.getByRole("switch", { name: t("automations:card.switch", { name: spec.name }) })).not.toBeChecked();
      await expect(card).toContainText(t("automations:trigger.card_updated"));
      await expect(card).toContainText(t("automations:act.create_todo"));
      await expect(card).not.toContainText(t("automations:card.problem", { problem: PROBLEM_MARK }).split(PROBLEM_MARK)[0].trim());
    });

    await test.step("Delete removes it", async () => {
      const card = ruleCard(page, spec.name);
      await card.getByRole("button", { name: t("automations:card.moreActions") }).click();
      await clickMenuItem(page, t("automations:menu.delete"));
      const dialog = page.getByRole("dialog");
      await expect(dialog).toContainText(t("automations:delete.body", { name: spec.name }));
      await dialog.getByRole("button", { name: t("automations:delete.confirm") }).click();
      await expect(page.getByText(t("automations:notice.deleted"))).toBeVisible();
      await expect(card).toHaveCount(0);
      const gone = await page.request.get(`/api/v1/automations/rules/${id}`);
      expect(gone.status()).toBe(404);
    });
  } finally {
    await dropRule(page.request, id);
  }
});

test("a rule with a missing value shows one thing to fix, can be saved and cannot be turned on", async ({ page }, testInfo) => {
  const stamp = randomUUID().slice(0, 8);
  const spec: Spec = { name: `E2E problem ${stamp}`, stamp, noValue: true };
  let id: string | undefined;
  try {
    await fillNewRule(page, spec);
    const sentence = panel(page);
    await expect(sentence).toContainText(fixCount(1));
    await expect(sentence).toContainText(t("automations:problems.condition_value_required"));
    await page.screenshot({ path: testInfo.outputPath("automations-editor-problem-desktop.png"), fullPage: true });

    await page.getByRole("button", { name: t("common:actions.save") }).click();
    await expect(page).toHaveURL(RULE_URL);
    id = ruleIdOf(page);
    await expect(panel(page)).toContainText(fixCount(1));

    const turnOn = page.getByRole("button", { name: t("automations:editor.turnOn") });
    await expect(turnOn).toBeEnabled();
    await turnOn.click();
    await expect(page.getByText(t("automations:notice.turnOnRefused", { count: 1 }))).toBeVisible();
    await expect(page.getByRole("button", { name: t("automations:editor.pause") })).toHaveCount(0);
    const stored = await json<{ enabled: boolean }>(await page.request.get(`/api/v1/automations/rules/${id}`));
    expect(stored.enabled).toBe(false);

    await gotoApp(page, RULES);
    await page.getByRole("searchbox", { name: t("automations:list.search") }).fill(stamp);
    const card = ruleCard(page, spec.name);
    await expect(card).toContainText(
      t("automations:card.problem", { problem: t("automations:problems.condition_value_required") }),
    );
    await card.getByRole("switch", { name: t("automations:card.switch", { name: spec.name }) }).click();
    await page.getByRole("button", { name: t("automations:turnOn.now") }).click();
    await expect(
      page.getByRole("alert").filter({
        hasText: t("automations:notice.turnOnFailed", { error: t("automations:problems.condition_value_required") }),
      }),
    ).toBeVisible();
    await expect(card.getByRole("switch", { name: t("automations:card.switch", { name: spec.name }) })).not.toBeChecked();
  } finally {
    await dropRule(page.request, id);
  }
});

test("a new rule with a name but no card type is refused in the editor's own words and stores nothing", async ({ page }) => {
  const rules = async () => (await json<unknown[]>(await page.request.get("/api/v1/automations/rules"))).length;
  const before = await rules();
  await gotoApp(page, `${RULES}/rules/new`);
  await expect(page.getByRole("heading", { name: t("automations:editor.newTitle") })).toBeVisible();
  await nameBox(page).fill(`E2E no type ${randomUUID().slice(0, 8)}`);
  await page.getByRole("button", { name: t("common:actions.save") }).click();
  // The editor lists the problem before Save, so wait for the server's refusal before checking that nothing was stored.
  await expect(page.getByRole("alert").filter({ hasText: t("automations:notice.saveRefused", { count: 1 }) })).toBeVisible();
  await expect(panel(page).getByText(t("automations:when.cardTypeMissing"))).toBeVisible();
  await expect(page.getByText("String should have at least 1 character")).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`${RULES}/rules/new$`));
  expect(await rules()).toBe(before);
});

test("a failed load of the rules offers Try again, and a failed save keeps the form", async ({ page }) => {
  await test.step("the list shows the error and recovers", async () => {
    let fail = true;
    await page.route("**/api/v1/automations/rules", (route) =>
      fail ? route.fulfill({ status: 500, json: { detail: "boom" } }) : route.continue(),
    );
    await gotoApp(page, RULES);
    await expect(page.getByText(t("automations:list.loadFailed"))).toBeVisible();
    fail = false;
    await page.getByRole("button", { name: t("automations:list.tryAgain") }).click();
    await expect(page.getByRole("link", { name: DEMO_RULES[0], exact: true })).toBeVisible();
    await page.unroute("**/api/v1/automations/rules");
  });

  await test.step("a refused save says so and leaves the form as it was", async () => {
    const spec: Spec = { name: `E2E failure ${randomUUID().slice(0, 8)}`, stamp: "x" };
    await fillNewRule(page, spec);
    await page.route("**/api/v1/automations/rules", (route) =>
      route.request().method() === "POST"
        ? route.fulfill({ status: 500, json: { detail: "boom" } })
        : route.continue(),
    );
    await page.getByRole("button", { name: t("common:actions.save") }).click();
    await expect(
      page.getByText(new RegExp(esc(t("automations:notice.saveFailed").split("{{")[0]))),
    ).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/automations\/rules\/new$/);
    await expect(nameBox(page)).toHaveValue(spec.name);
    await expect(page.getByRole("button", { name: t("common:actions.save") })).toBeEnabled();
    await page.unroute("**/api/v1/automations/rules");
  });
});

test.describe("signed in as the viewer", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });

  test("the Automations pages are closed and the API refuses a rule", async ({ page, request }) => {
    for (const path of [RULES, `${RULES}/rules/new`, `${RULES}/settings`]) {
      await gotoApp(page, path);
      await expect(page.getByRole("heading", { name: t("common:accessDenied.title") })).toBeVisible();
    }
    const res = await request.post("/api/v1/automations/rules", {
      data: { name: "E2E denied", subject_type: TYPE, trigger: { kind: "card.updated" } },
    });
    expect(res.status()).toBe(403);
  });
});
