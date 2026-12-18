import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

/**
 * A rule's whole life on real data: test run, "Test it first", turn on, Run now, Activity,
 * the card's History, and a rollback of the run's Audit Log batch. The rule is a throwaway one
 * that matches only the throwaway card (name contains a stamp), so no demo card is touched.
 */
const RULES = "/admin/automations";
const esc = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// Wide enough that AG Grid draws the Audit Log and row-menu columns (it only renders visible columns).
test.use({ viewport: { width: 1600, height: 900 } });

interface Todo {
  id: string;
  description: string;
}

const todosOf = async (page: Page, cardId: string) =>
  json<Todo[]>(await page.request.get(`/api/v1/cards/${cardId}/todos`));

test("test run, turn on, Run now, Activity, History and Rollback remove the to-do", async ({ page }, testInfo) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const stamp = randomUUID().slice(0, 8);
  const cardName = `E2E automation card ${stamp}`;
  const ruleName = `E2E run rule ${stamp}`;
  const todoText = `E2E to-do ${stamp}`;
  let ruleId: string | undefined;

  try {
    const me = await json<{ id: string }>(await page.request.get("/api/v1/auth/me"));
    const cardId = await scratch.card("Application", cardName);
    const rule = await json<{ id: string }>(
      await page.request.post("/api/v1/automations/rules", {
        data: {
          name: ruleName,
          subject_type: "Application",
          trigger: { kind: "card.updated" },
          conditions: { mode: "all", members: [{ field: "name", op: "contains", value: stamp }] },
          actions: [
            {
              kind: "create_todo",
              description_template: todoText,
              assignee: { kind: "user", user_id: me.id },
              due: { kind: "today_plus", days: 14 },
            },
          ],
          options: { once_per_subject: true, reconcile: false },
          enabled: false,
        },
      }),
    );
    ruleId = rule.id;
    const card = () =>
      page
        .getByTestId("automation-rule-card")
        .filter({ has: page.getByRole("link", { name: ruleName, exact: true }) });
    const toggle = () => card().getByRole("switch", { name: t("automations:card.switch", { name: ruleName }) });

    await test.step("turning the paused rule on offers Test it first, which runs a test run that changes nothing", async () => {
      await gotoApp(page, RULES);
      await page.getByRole("searchbox", { name: t("automations:list.search") }).fill(stamp);
      await expect(toggle()).not.toBeChecked();
      await toggle().click();
      await expect(page.getByRole("dialog")).toContainText(t("automations:turnOn.title"));
      await page.getByRole("button", { name: t("automations:turnOn.test") }).click();

      await expect(page).toHaveURL(new RegExp(`/admin/automations/rules/${ruleId}$`));
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("heading", { name: t("automations:testRun.title") })).toBeVisible();
      await expect(dialog.getByText(t("automations:testRun.would", { list: t("automations:counts.would.todos_created", { count: 1 }) }))).toBeVisible();
      // "Checked N cards, 1 matching the rule.": N is every Application of the demo.
      const checked = esc(t("automations:testRun.checked", { count: 7, matched: 1 })).replace("7", "\\d+");
      await expect(dialog.getByText(new RegExp(checked))).toBeVisible();
      await expect(dialog.getByRole("link", { name: cardName, exact: true })).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath("automations-test-run-desktop.png") });
      expect(await todosOf(page, cardId)).toHaveLength(0);
      await dialog.getByRole("button", { name: t("common:actions.close") }).click();
    });

    await test.step("the editor turns the rule on", async () => {
      await page.getByRole("button", { name: t("automations:editor.turnOn") }).click();
      await expect(page.getByText(t("automations:notice.turnedOn"))).toBeVisible();
      await expect(page.getByRole("button", { name: t("automations:editor.pause") })).toBeVisible();
    });

    await test.step("Run now creates the to-do and says so", async () => {
      await gotoApp(page, RULES);
      await page.getByRole("searchbox", { name: t("automations:list.search") }).fill(stamp);
      await expect(toggle()).toBeChecked();
      await card().getByRole("button", { name: t("automations:card.moreActions") }).click();
      await page.getByRole("menuitem", { name: t("automations:menu.run") }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog).toContainText(t("automations:run.body", { name: ruleName }));
      await dialog.getByRole("button", { name: t("automations:run.confirm") }).click();
      await expect(
        dialog.getByText(t("automations:runResult.did", { list: t("automations:counts.did.todos_created", { count: 1 }) })),
      ).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath("automations-run-now-desktop.png") });
      await expect.poll(async () => (await todosOf(page, cardId)).map((x) => x.description)).toEqual([todoText]);
      await dialog.getByRole("link", { name: t("automations:run.activity") }).click();
      await expect(page).toHaveURL(new RegExp(`/admin/automations/activity\\?rule=${ruleId}$`));
    });

    await test.step("Activity lists the run, card by card, with its details", async () => {
      const auditRow = page.getByRole("row").filter({ hasText: cardName });
      await expect(auditRow).toBeVisible();
      await expect(auditRow).toContainText(t("automations:outcome.done"));
      await expect(auditRow.getByRole("link", { name: cardName, exact: true })).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath("automations-activity-desktop.png") });
      await auditRow.getByRole("button", { name: t("automations:activity.rowMenu") }).click();
      await page.getByRole("menuitem", { name: t("automations:activity.menu.details") }).click();
      const detail = page.getByRole("dialog");
      await expect(detail.getByRole("heading", { name: t("automations:runDetail.title") })).toBeVisible();
      await expect(detail.getByText(t("automations:action.todos_created", { count: 1 }))).toBeVisible();
      await detail.getByRole("button", { name: t("common:actions.close") }).click();
    });

    await test.step("the card's History names the rule", async () => {
      await gotoApp(page, `/cards/${cardId}?tab=history`);
      await expect(page.getByText(t("cards:history.byAutomation", { rule: ruleName })).first()).toBeVisible();
    });

    await test.step("Rollback of the Audit Log batch removes the to-do", async () => {
      await gotoApp(page, `${RULES}/activity?rule=${ruleId}`);
      const row = page.getByRole("row").filter({ hasText: cardName });
      await row.getByRole("button", { name: t("automations:activity.auditLink") }).click();
      // The buttons carry an icon ligature ("undo Roll back"), so the name is matched by its end.
      const rollback = new RegExp(`${esc(t("admin:auditLog.batch.rollback"))}$`);
      await page.getByRole("button", { name: rollback }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("button", { name: rollback })).toBeEnabled();
      await dialog.getByRole("button", { name: rollback }).click();
      const done = t("admin:auditLog.rollback.committed", { count: 1 }).split(".")[0];
      await expect(dialog.getByText(new RegExp(esc(done)))).toBeVisible();
      await page.screenshot({ path: testInfo.outputPath("automations-rollback-desktop.png") });
      await expect.poll(async () => todosOf(page, cardId)).toEqual([]);
    });
  } finally {
    if (ruleId) await page.request.delete(`/api/v1/automations/rules/${ruleId}`);
    await scratch.dispose();
  }
});
