import { randomUUID } from "node:crypto";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

interface Metric {
  key: string;
  label: string;
  archived: boolean;
  types: { key: string; label: string; archived: boolean }[];
}

const COST_KEY = "softwareLicensingCost";
const OLD_AMOUNT = 12000;
const NEW_AMOUNT = 15000;
// The amounts as a currency string, whatever the locale's grouping separator is.
const amount = (n: number) => new RegExp(String(n).replace(/(\d)(\d{3})$/, "$1[.,\\s  ]?$2"));

test("a survey proposal of costs and licenses reaches the card only when applied", async ({
  page,
}) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const stamp = randomUUID().slice(0, 8);
  const cardName = `E2E survey costs ${stamp}`;
  const surveyName = `E2E survey ${stamp}`;
  let surveyId = "";

  try {
    // --- Data: an Application with a cost line and no license, the admin as its responsible.
    const me = await json<{ id: string }>(await page.request.get("/api/v1/auth/me"));
    const cardId = await scratch.card("Application", cardName);
    const report = await json<{ current_fiscal_year: number }>(
      await page.request.get("/api/v1/reports/licensing"),
    );
    const fy = report.current_fiscal_year;
    await json(
      await page.request.put(`/api/v1/cards/${cardId}/costs/${fy}/items/${COST_KEY}`, {
        data: { amount: OLD_AMOUNT },
      }),
    );
    const roles = await json<{ key: string; label: string }[]>(
      await page.request.get("/api/v1/metamodel/types/Application/stakeholder-roles"),
    );
    const role = roles[0];
    await json(
      await page.request.post(`/api/v1/cards/${cardId}/stakeholders`, {
        data: { user_id: me.id, role: role.key },
      }),
    );
    const metrics = await json<Metric[]>(await page.request.get("/api/v1/metamodel/license-metrics"));
    const metric = metrics.find((m) => !m.archived && m.types.some((x) => !x.archived));
    if (!metric) throw new Error("the demo has no license metric with a license type");
    const licenseType = metric.types.find((x) => !x.archived)!;

    // --- (a) The admin builds and sends the survey.
    await test.step("the builder offers Costs and Licensing and sends the survey", async () => {
      await gotoApp(page, "/admin/surveys/new");
      await page.getByLabel(t("admin:surveyBuilder.basics.name")).fill(surveyName);
      await page.getByRole("button", { name: t("common:actions.next") }).click();

      await page.getByLabel(t("common:labels.type")).click();
      await page.getByRole("option", { name: /\bApplication$/ }).click();
      await page.getByLabel(t("admin:surveyBuilder.target.searchSpecificCards")).fill(cardName);
      await page.getByRole("option", { name: cardName }).click();
      await page.getByRole("checkbox", { name: new RegExp(`^${role.label}`) }).check();
      await page.getByRole("button", { name: t("common:actions.next") }).click();

      const group = page.getByRole("table", { name: t("admin:surveyBuilder.yearly.group") });
      await group.getByRole("row", { name: new RegExp(t("common:surveyField.costItems")) }).click();
      await group.getByRole("row", { name: new RegExp(t("common:surveyField.licenses")) }).click();
      await expect(group.getByRole("checkbox", { checked: true })).toHaveCount(2);
      await page.getByRole("button", { name: t("common:actions.next") }).click();

      const send = page.getByRole("button", { name: t("admin:surveyBuilder.sendSurvey") });
      await expect(send).toBeEnabled();
      await send.click();
      await expect(page).toHaveURL(/\/admin\/surveys\/[0-9a-f-]{36}\/results$/);
      surveyId = /surveys\/([0-9a-f-]{36})/.exec(page.url())![1];
    });

    // --- (b) The respondent changes an amount and adds a license; nothing reaches the card.
    await test.step("the respond page shows the card's costs, and a change stays a proposal", async () => {
      await gotoApp(page, `/surveys/${surveyId}/respond/${cardId}`);
      await expect(page.getByText(cardName).first()).toBeVisible();
      await expect(page.getByText(amount(OLD_AMOUNT)).first()).toBeVisible();

      await page.getByTestId(`cost-tile-${COST_KEY}`).click();
      const costDialog = page.getByRole("dialog");
      await costDialog.getByLabel(/^Annual amount/).fill(String(NEW_AMOUNT));
      await costDialog.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(costDialog).toBeHidden();
      await expect(page.getByText(amount(NEW_AMOUNT)).first()).toBeVisible();
      const pending = t("admin:surveys.respond.yearly.pending", { count: 1 });
      await expect(page.getByText(pending)).toHaveCount(1);

      await page.getByRole("button", { name: `+ ${t("cards:licensing.addItem")}` }).click();
      const licenseDialog = page.getByRole("dialog");
      await licenseDialog.getByLabel(t("cards:licensing.dialog.metric")).click();
      await page.getByRole("option", { name: metric.label, exact: true }).click();
      await licenseDialog.getByLabel(t("cards:licensing.dialog.type")).click();
      await page.getByRole("option", { name: licenseType.label, exact: true }).click();
      await licenseDialog.getByRole("spinbutton", { name: t("cards:licensing.dialog.licensed") }).fill("25");
      await licenseDialog.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(licenseDialog).toBeHidden();
      await expect(page.getByText(pending)).toHaveCount(2);

      // Undo is per widget: the licence box goes, the cost box stays.
      await page.getByRole("button", { name: t("admin:surveys.respond.yearly.undo") }).nth(1).click();
      await expect(page.getByText(pending)).toHaveCount(1);
      await page.getByRole("button", { name: `+ ${t("cards:licensing.addItem")}` }).click();
      await licenseDialog.getByLabel(t("cards:licensing.dialog.metric")).click();
      await page.getByRole("option", { name: metric.label, exact: true }).click();
      await licenseDialog.getByLabel(t("cards:licensing.dialog.type")).click();
      await page.getByRole("option", { name: licenseType.label, exact: true }).click();
      await licenseDialog.getByRole("spinbutton", { name: t("cards:licensing.dialog.licensed") }).fill("25");
      await licenseDialog.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(page.getByText(pending)).toHaveCount(2);

      await page.getByRole("button", { name: t("admin:surveys.respond.submit") }).click();
      await expect(page.getByText(t("admin:surveys.respond.success"))).toBeVisible();
    });

    await test.step("the card still shows its old values", async () => {
      await gotoApp(page, `/cards/${cardId}`);
      await expect(page.getByText(amount(OLD_AMOUNT)).first()).toBeVisible();
      await expect(page.getByText(amount(NEW_AMOUNT))).toHaveCount(0);
      await expect(page.getByText(t("cards:licensing.noPairs"))).toBeVisible();
    });

    // --- (c) The admin reads the proposal in words and applies it.
    await test.step("the results page lists the two changes in words; applying changes the card", async () => {
      await gotoApp(page, `/admin/surveys/${surveyId}/results`);
      const row = page.getByRole("row", { name: new RegExp(cardName) });
      await row.getByRole("button").last().click();
      const detail = page.getByRole("dialog");
      const lines = detail.getByTestId("survey-yearly-line");
      await expect(lines).toHaveCount(2);
      await expect(lines.filter({ hasText: amount(OLD_AMOUNT) }).filter({ hasText: amount(NEW_AMOUNT) })).toHaveCount(1);
      await expect(lines.filter({ hasText: licenseType.label })).toHaveCount(1);
      await detail.getByRole("button", { name: t("admin:surveyResults.detail.applyChanges") }).click();
      await expect(detail).toBeHidden();

      await gotoApp(page, `/cards/${cardId}`);
      await expect(page.getByText(amount(NEW_AMOUNT)).first()).toBeVisible();
      await expect(page.getByText(t("cards:licensing.noPairs"))).toHaveCount(0);
      await expect(page.getByText(licenseType.label).first()).toBeVisible();
    });
  } finally {
    if (surveyId) await page.request.delete(`/api/v1/surveys/${surveyId}`);
    await scratch.dispose();
  }
});
