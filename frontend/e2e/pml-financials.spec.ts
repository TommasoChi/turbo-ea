import { randomUUID } from "node:crypto";
import type { APIRequestContext, APIResponse, Page } from "@playwright/test";

import { BASE_URL, expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
import { t } from "./i18n";
import {
  chartTexts,
  clickChartText,
  installChartTextProbe,
  requireDisposableStack,
  Scratch,
} from "./ppm-support";

async function json<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), "API " + response.url() + ": " + (await response.text())).toBeTruthy();
  return (await response.json()) as T;
}

async function recordInvoice(page: Page, cost: string, reference: string, amount: string) {
  await page
    .getByRole("button", { name: t("ppm:financeTree.recordInvoice", { name: cost }) })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(t("ppm:financialForm.invoiceDate")).fill("2026-11-23");
  await dialog.getByLabel(t("ppm:financialForm.invoiceId")).fill(reference);
  await dialog.getByLabel(t("ppm:financialForm.amount")).fill(amount);
  await dialog.getByRole("button", { name: t("common:actions.save") }).click();
  await expect(dialog).toBeHidden();
}

async function projection(request: APIRequestContext, initiativeId: string) {
  return json<{
    budget_totals: { total_invoiced: string; remaining_to_invoice: string };
    actual_invoiced: string;
    invoices: { id: string; invoice_id: string }[];
    card_comparison: { actual: { total: string } };
    cost_items: {
      id: string;
      description: string;
      total_invoiced: string;
      remaining_to_invoice: string;
    }[];
  }>(await request.get("/api/v1/ppm/initiatives/" + initiativeId + "/financials"));
}

test("tracks invoices through the budget hierarchy, Initiative, portfolio and print", async ({
  page,
  request,
}) => {
  requireDisposableStack();
  const name = "PML E2E " + randomUUID();
  const settings = "/api/v1/settings/pml/financial-fields";
  const configs = await json<
    Record<
      "budget" | "cost_item",
      {
        fields: Record<string, unknown>[];
        visible_columns: string[];
        provider_source: { budget_field_key: string; allow_child_selection: boolean } | null;
      }
    >
  >(await request.get(settings));
  const providerType = await json<{ has_hierarchy: boolean }>(
    await request.get("/api/v1/metamodel/types/Provider"),
  );
  const originKey = "e2eOrigin" + randomUUID().replaceAll("-", "");
  const createdIds: string[] = [];
  let budgetChanged = false;
  let costChanged = false;
  let hierarchyChanged = false;
  try {
    hierarchyChanged = true;
    await json(
      await request.patch("/api/v1/metamodel/types/Provider", { data: { has_hierarchy: true } }),
    );
    const provider = await json<{ id: string }>(
      await request.post("/api/v1/cards", {
        data: { type: "Provider", name: name + " Provider" },
      }),
    );
    createdIds.unshift(provider.id);
    const firstChild = await json<{ id: string }>(
      await request.post("/api/v1/cards", {
        data: { type: "Provider", parent_id: provider.id, name: name + " Child A" },
      }),
    );
    createdIds.unshift(firstChild.id);
    const secondChild = await json<{ id: string }>(
      await request.post("/api/v1/cards", {
        data: { type: "Provider", parent_id: provider.id, name: name + " Child B" },
      }),
    );
    createdIds.unshift(secondChild.id);
    budgetChanged = true;
    await json(
      await request.put(settings + "/budget", {
        data: {
          ...configs.budget,
          fields: [
            ...configs.budget.fields,
            {
              key: originKey,
              label: "PML E2E Provider",
              kind: "card_reference",
              card_type: "Provider",
            },
          ],
        },
      }),
    );
    costChanged = true;
    await json(
      await request.put(settings + "/cost_item", {
        data: {
          ...configs.cost_item,
          provider_source: { budget_field_key: originKey, allow_child_selection: true },
        },
      }),
    );
    await gotoApp(page, "/admin/settings?tab=pml");
    await expect(page.getByRole("tab", { name: t("admin:pml.fields.budget") })).toBeVisible();
    await expect(page.getByText("PML E2E Provider", { exact: true })).toBeVisible();
    const budgetRead = page.waitForResponse(
      (response) =>
        response.url().endsWith("/settings/pml/financial-fields/budget") &&
        response.request().method() === "PUT",
    );
    await page.getByRole("button", { name: t("admin:pml.fields.save") }).click();
    expect((await budgetRead).ok()).toBeTruthy();
    await expect(page.getByText(t("admin:pml.fields.saved"))).toBeVisible();
    const card = await json<{ id: string }>(
      await request.post("/api/v1/cards", {
        data: {
          name,
          type: "Initiative",
          attributes: {
            startDate: "2026-04-01",
            endDate: "2026-09-30",
            actualStart: "2026-05-15",
            actualEnd: "2026-11-10",
          },
        },
      }),
    );
    createdIds.unshift(card.id);
    const base = "/api/v1/ppm/initiatives/" + card.id;
    const budget = await json<{ id: string }>(
      await request.post(base + "/budgets", {
        data: {
          fiscal_year: 2026,
          category: "capex",
          description: "Platform",
          amount: 12000,
          field_values: { [originKey]: provider.id },
        },
      }),
    );
    const renewal = await json<{ id: string }>(
      await request.post(base + "/costs", {
        data: { budget_line_id: budget.id, description: "Renewal", category: "opex", actual: 8000 },
      }),
    );
    const support = await json<{ id: string }>(
      await request.post(base + "/costs", {
        data: {
          budget_line_id: budget.id,
          description: "Support",
          category: "opex",
          actual: 2000,
          provider_child_id: secondChild.id,
        },
      }),
    );
    await gotoApp(page, "/ppm/" + card.id + "?tab=cost");
    await page
      .getByRole("button", { name: t("ppm:financeTree.expand", { name: "Platform" }) })
      .click();
    await page
      .getByRole("button", { name: t("ppm:financeTree.editCost", { name: "Renewal" }) })
      .click();
    const costEditor = page.getByRole("dialog");
    await costEditor.getByRole("combobox", { name: t("ppm:financialForm.providerChild") }).click();
    await page.getByRole("option", { name: name + " Child A" }).click();
    await costEditor.getByRole("button", { name: t("common:actions.save") }).click();
    await expect(costEditor).toBeHidden();
    await expect(page.getByText(name + " Child A", { exact: true })).toBeVisible();
    await recordInvoice(page, "Renewal", "00018", "4000");
    await recordInvoice(page, "Renewal", "00051", "2500");
    await expect(page.getByText("00051", { exact: true })).toBeVisible();
    const moved = (await projection(request, card.id)).invoices.find(
      (invoice) => invoice.invoice_id === "00051",
    );
    expect(moved).toBeDefined();
    await json(
      await request.patch("/api/v1/ppm/invoices/" + moved!.id, {
        data: { cost_item_id: support.id },
      }),
    );
    await gotoApp(page, "/ppm/" + card.id + "?tab=cost");
    await expect
      .poll(async () => {
        const data = await projection(request, card.id);
        const first = data.cost_items.find((item) => item.id === renewal.id);
        const second = data.cost_items.find((item) => item.id === support.id);
        return [
          Number(first?.total_invoiced),
          Number(second?.remaining_to_invoice),
          Number(data.budget_totals.total_invoiced),
          Number(data.budget_totals.remaining_to_invoice),
          Number(data.actual_invoiced),
          Number(data.card_comparison.actual.total),
        ];
      })
      .toEqual([4000, -500, 6500, 3500, 6500, 10000]);
    const tree = page.getByRole("region", { name: t("ppm:financeTree.item") });
    await tree
      .getByRole("button", { name: t("ppm:financeTree.expand", { name: "Platform" }) })
      .click();
    const platform = tree.getByRole("row").filter({
      has: page.getByRole("button", {
        name: t("ppm:financeTree.editBudget", { name: "Platform" }),
      }),
    });
    await expect(platform).toContainText(/6[,.]500/);
    await expect(platform).toContainText(/3[,.]500/);
    const supportRow = tree.getByRole("table", { name: t("ppm:costItems") }).getByRole("row").filter({
      has: page.getByRole("button", {
        name: t("ppm:financeTree.editCost", { name: "Support" }),
      }),
    });
    await expect(supportRow).toContainText(/-.*500/);

    await gotoApp(page, "/ppm/" + card.id + "?tab=details");
    // The card page keeps one Total bar; the invoiced totals live in the Plan Budget and the report.
    await expect(page.getByText(t("ppm:budgetBarTotal"), { exact: true })).toBeVisible();
    const actualStart = /15 May 2026|2026-05-15|05\/15\/2026/;
    const actualEnd = /10 Nov 2026|2026-11-10|11\/10\/2026/;
    for (const date of [actualStart, actualEnd]) {
      await expect(page.getByText(date).filter({ visible: true }).first()).toBeVisible();
    }
    await gotoApp(page, "/ppm/" + card.id + "/report");
    await expect(page.getByText(name).first()).toBeVisible();
    await expect(page.getByText("00051", { exact: true })).toBeVisible();
    await expect(page.getByText(/6[,.]500/).first()).toBeVisible();
    for (const date of [actualStart, actualEnd]) {
      await expect(page.getByText(date).filter({ visible: true }).first()).toBeVisible();
    }
    await gotoApp(page, "/ppm?tab=portfolio");
    const row = page
      .locator("[data-export-row]")
      .filter({ has: page.getByText(name, { exact: true }) });
    await expect(row).toHaveCount(1);
    const actualTrack = row.getByRole("img", { name: /Actual:.*15 May 2026.*10 Nov 2026/ });
    await expect(actualTrack).toBeVisible();
    await expect(actualTrack.locator("[data-actual-track]")).toBeVisible();
  } finally {
    const failures: string[] = [];
    const cleanup = async (label: string, action: () => Promise<APIResponse>) => {
      try {
        const response = await action();
        if (!response.ok()) failures.push(label + ": " + (await response.text()));
      } catch (error) {
        failures.push(label + ": " + String(error));
      }
    };
    for (const id of createdIds) {
      await cleanup("delete " + id, () => request.delete("/api/v1/cards/" + id));
    }
    for (const section of ["cost_item", "budget"] as const) {
      if ((section === "cost_item" && !costChanged) || (section === "budget" && !budgetChanged))
        continue;
      await cleanup("restore " + section, () =>
        request.put(settings + "/" + section, { data: configs[section] }),
      );
    }
    if (hierarchyChanged) {
      await cleanup("restore Provider hierarchy", () =>
        request.patch("/api/v1/metamodel/types/Provider", {
          data: { has_hierarchy: providerType.has_hierarchy },
        }),
      );
    }
    expect(failures, "clean up isolated test data").toEqual([]);
  }
});

const legacyId = process.env.E2E_PML_LEGACY_ID;
if (legacyId) {
  test("keeps legacy invoices separate from linked budget totals", async ({ page, request }) => {
    const data = await projection(request, legacyId);
    expect(Number(data.actual_invoiced)).toBe(6800);
    expect(Number(data.budget_totals.total_invoiced)).toBe(6500);
    await gotoApp(page, "/ppm/" + legacyId + "?tab=cost");
    await page
      .getByRole("button", {
        name: t("ppm:financeTree.expand", { name: t("ppm:financeTree.unassigned") }),
      })
      .click();
    await page
      .getByRole("button", { name: t("ppm:financeTree.expand", { name: "Legacy 300" }) })
      .click();
    await expect(page.getByText("LEGACY-00003", { exact: true })).toBeVisible();
    await gotoApp(page, "/ppm/" + legacyId + "/report");
    await expect(page.getByText("LEGACY-00003", { exact: true })).toBeVisible();
    await expect(page.getByText(/6[,.]800/).first()).toBeVisible();
  });
}

test("keeps the module navigation and multi-year timeline labels readable", async ({
  page,
  demo,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await gotoApp(page, "/ppm/" + demo.migrationId);
  const moduleLink = page.getByRole("button", { name: t("nav:ppm"), exact: true });
  await expect(moduleLink).toBeVisible();
  const labelFits = await moduleLink.evaluate((link) => link.scrollWidth <= link.clientWidth);
  expect(labelFits).toBe(true);

  const timeline = page.getByRole("region", { name: t("ppm:summaryTimeline") });
  await expect(timeline.getByTestId("plan-bar")).toBeVisible();
  const labels = timeline.getByText(/^Q[1-4]'[0-9]{2}$/);
  expect(await labels.count()).toBeGreaterThan(8);
  const nonOverlapping = await labels.evaluateAll((nodes) => {
    const boxes = nodes.map((node) => node.getBoundingClientRect());
    return boxes.slice(1).every((box, index) => boxes[index].right <= box.left);
  });
  expect(nonOverlapping).toBe(true);
});

test("the earned-value info tooltips print amounts with at most one decimal", async ({ page, request }) => {
  requireDisposableStack();
  const scratch = new Scratch(request);
  try {
    // one of three work packages done, budget 100000, cost 30000: earned value 33333.33...
    const own = await scratch.initiative("EV decimals", {
      budgets: [{ fiscal_year: 2026, category: "capex", description: "EV", amount: 100000 }],
      costs: [{ budget: 0, description: "EV spend", category: "capex", actual: 30000 }],
    });
    for (const [i, completion] of [100, 0, 0].entries()) {
      await json(
        await request.post("/api/v1/ppm/initiatives/" + own.id + "/wbs", {
          data: { title: "WP " + i, completion, sort_order: i },
        }),
      );
    }
    await gotoApp(page, "/ppm/" + own.id + "?tab=cost");
    for (const kind of ["cpi", "eac", "vac"] as const) {
      await page.getByRole("button", { name: t("ppm:" + kind), exact: true }).click();
      const dialog = page.getByRole("dialog", { name: t("ppm:" + kind), exact: true });
      await expect(dialog).toBeVisible();
      await expect(dialog.getByText(/earned value/i).first()).toBeVisible();
      const numbers = ((await dialog.innerText()).match(/\d[\d.,]*\d/g) ?? []).filter(
        (n) => /[.,]\d{2}$/.test(n) || /[.,]\d{4,}$/.test(n),
      );
      expect(numbers, kind + " tooltip shows more than one decimal").toEqual([]);
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
    }
  } finally {
    await scratch.dispose();
  }
});

test.describe("ERP value of a cost line", () => {
  const costRow = (page: Page, description: string) =>
    page
      .getByRole("table", { name: t("ppm:costItems") })
      .getByRole("row")
      .filter({
        has: page.getByRole("button", { name: t("ppm:financeTree.editCost", { name: description }) }),
      });

  async function openCosts(page: Page, id: string) {
    await gotoApp(page, "/ppm/" + id + "?tab=cost");
    await page
      .getByRole("button", { name: t("ppm:financeTree.expand", { name: "Platform" }) })
      .click();
  }

  test("shows the ERP column, saves an edited ERP, keeps invoices, and survives a reload", async ({
    page,
    request,
  }) => {
    requireDisposableStack();
    const scratch = new Scratch(request);
    try {
      const own = await scratch.initiative("ERP edit", {
        budgets: [{ fiscal_year: 2026, category: "capex", description: "Platform", amount: 9000 }],
        costs: [{ budget: 0, description: "Renewal", category: "capex", actual: 3000, erp: 800 }],
      });
      await openCosts(page, own.id);
      const costs = page.getByRole("table", { name: t("ppm:costItems") });
      await expect(costs.getByRole("columnheader", { name: t("ppm:erp"), exact: true })).toBeVisible();
      await expect(costRow(page, "Renewal")).toContainText(/800/);
      // invoices still live on this tab
      await expect(
        page.getByRole("button", { name: t("ppm:financeTree.recordInvoice", { name: "Renewal" }) }),
      ).toBeVisible();

      await page
        .getByRole("button", { name: t("ppm:financeTree.editCost", { name: "Renewal" }) })
        .click();
      const dialog = page.getByRole("dialog");
      const erp = dialog.getByLabel(t("ppm:erp"), { exact: true });
      await expect(erp).toHaveValue(/^800(\.0+)?$/);
      await erp.fill("1250");
      await dialog.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(dialog).toBeHidden();
      await expect(costRow(page, "Renewal")).toContainText(/1[,.\s]?250/);

      await page.reload();
      await page
        .getByRole("button", { name: t("ppm:financeTree.expand", { name: "Platform" }) })
        .click();
      await expect(costRow(page, "Renewal")).toContainText(/1[,.\s]?250/);
      const saved = await json<{ id: string; erp?: number | string }[]>(
        await request.get("/api/v1/ppm/initiatives/" + own.id + "/costs"),
      );
      expect(Number(saved.find((c) => c.id === own.costIds[0])?.erp)).toBe(1250);
      // the Initiative's own Cost ERP follows its lines
      await expect
        .poll(async () => {
          const card = await json<{ attributes: Record<string, unknown> }>(
            await request.get("/api/v1/cards/" + own.id),
          );
          return Number(card.attributes.costErp);
        })
        .toBe(1250);
    } finally {
      await scratch.dispose();
    }
  });

  test("keeps the dialog open when the API refuses the ERP value", async ({ page, request }) => {
    requireDisposableStack();
    const scratch = new Scratch(request);
    try {
      const own = await scratch.initiative("ERP refused", {
        budgets: [{ fiscal_year: 2026, category: "capex", description: "Platform", amount: 9000 }],
        costs: [{ budget: 0, description: "Renewal", category: "capex", actual: 3000, erp: 800 }],
      });
      await openCosts(page, own.id);
      await page.route("**/api/v1/ppm/costs/*", (route) =>
        route.request().method() === "PATCH"
          ? route.fulfill({ status: 422, json: { detail: "erp must be a number" } })
          : route.continue(),
      );
      await page
        .getByRole("button", { name: t("ppm:financeTree.editCost", { name: "Renewal" }) })
        .click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel(t("ppm:erp"), { exact: true }).fill("9999");
      await dialog.getByRole("button", { name: t("common:actions.save") }).click();
      await expect(dialog).toBeVisible();
      await page.unroute("**/api/v1/ppm/costs/*");
      const saved = await json<{ id: string; erp?: number | string }[]>(
        await request.get("/api/v1/ppm/initiatives/" + own.id + "/costs"),
      );
      expect(Number(saved.find((c) => c.id === own.costIds[0])?.erp)).toBe(800);
    } finally {
      await scratch.dispose();
    }
  });
});

test.describe("Budget & Costs strip and Provider charts", () => {
  const settings = "/api/v1/settings/pml/financial-fields";
  type Section = { fields: Record<string, unknown>[]; visible_columns: string[] };
  let scratch: Scratch;
  let originals: Record<"budget" | "cost_item", Section>;
  let budgetChanged = false;
  let costChanged = false;
  let providerA = "";
  let providerB = "";
  let parent = { id: "", name: "" };
  let child = { id: "", name: "" };
  let apiContext: APIRequestContext;

  const donutTitle = t("ppm:chartCostByParentProvider");
  const barsTitle = t("ppm:chartCostByProvider");
  const columnsTitle = t("ppm:chartCostVsInvoiced");
  const invoicedAndPercent = (page: Page) =>
    page
      .getByRole("heading", { level: 5 })
      .filter({ hasText: t("ppm:ofTotalCost", { pct: "37.5%" }) });

  // The centre total is drawn as a formatted amount (a currency symbol, decimals): read its number.
  const donutTotal = async (page: Page) => {
    const hit = [...(await chartTexts(page, donutTitle))]
      .reverse()
      .find(
        (entry) =>
          entry.text !== providerA &&
          entry.text !== providerB &&
          /^\D*\d[\d.,]*\D*$/.test(entry.text),
      );
    return hit ? Number.parseFloat(hit.text.replace(/[^0-9.]/g, "")) : undefined;
  };

  test.beforeAll(async ({ playwright }) => {
    test.setTimeout(120_000);
    requireDisposableStack();
    apiContext = await playwright.request.newContext({
      baseURL: BASE_URL,
      storageState: STORAGE_STATE,
    });
    scratch = new Scratch(apiContext);
    originals = await json(await apiContext.get(settings));
    const suffix = randomUUID().slice(0, 8);
    providerA = "PCA " + suffix;
    providerB = "PCB " + suffix;
    const idA = await scratch.card("Provider", providerA);
    const idB = await scratch.card("Provider", providerB);
    const originKey = "e2eChartOrigin" + randomUUID().replaceAll("-", "");
    budgetChanged = true;
    await json(
      await apiContext.put(settings + "/budget", {
        data: {
          ...originals.budget,
          fields: [
            ...originals.budget.fields,
            {
              key: originKey,
              label: "PML E2E chart",
              kind: "card_reference",
              card_type: "Provider",
            },
          ],
        },
      }),
    );
    costChanged = true;
    await json(
      await apiContext.put(settings + "/cost_item", {
        data: {
          ...originals.cost_item,
          provider_source: { budget_field_key: originKey, allow_child_selection: false },
        },
      }),
    );
    parent = await scratch.initiative("PML chart parent");
    child = await scratch.initiative("PML chart child");
    const base = "/api/v1/ppm/initiatives/" + child.id;
    for (const [description, provider, actual, invoice] of [
      ["Hosting", idA, 100, 150],
      ["Licences", idB, 300, 0],
    ] as const) {
      const budget = await json<{ id: string }>(
        await apiContext.post(base + "/budgets", {
          data: {
            fiscal_year: 2026,
            category: "opex",
            description,
            amount: 500,
            field_values: { [originKey]: provider },
          },
        }),
      );
      const cost = await json<{ id: string }>(
        await apiContext.post(base + "/costs", {
          data: { budget_line_id: budget.id, description, category: "opex", actual },
        }),
      );
      if (invoice > 0) {
        await json(
          await apiContext.post(base + "/invoices", {
            data: {
              cost_item_id: cost.id,
              invoice_date: "2026-11-23",
              invoice_id: "CHART-" + suffix,
              amount: invoice,
            },
          }),
        );
      }
    }
  });

  test.afterAll(async () => {
    const failures: string[] = [];
    const attempt = async (label: string, action: () => Promise<unknown>) => {
      try {
        await action();
      } catch (error) {
        failures.push(label + ": " + String(error));
      }
    };
    if (costChanged) {
      await attempt("restore cost_item", async () =>
        json(await apiContext.put(settings + "/cost_item", { data: originals.cost_item })),
      );
    }
    // the budget field is populated until the scratch cards are gone, and the API refuses to drop a populated field
    await attempt("dispose", () => scratch.dispose());
    if (budgetChanged) {
      await attempt("restore budget", async () =>
        json(await apiContext.put(settings + "/budget", { data: originals.budget })),
      );
    }
    await apiContext.dispose();
    expect(failures, "clean up isolated test data").toEqual([]);
  });

  test("the strip shows Total Invoiced with its share of the cost", async ({ page }) => {
    await gotoApp(page, "/ppm/" + child.id + "?tab=cost");
    await expect(page.getByText(t("ppm:totalInvoiced"), { exact: true })).toBeVisible();
    const invoiced = invoicedAndPercent(page);
    await expect(invoiced).toHaveCount(1);
    await expect(invoiced).toContainText(/150/);
    const remaining = page
      .getByRole("heading", { level: 5 })
      .filter({ hasText: t("ppm:ofTotalCost", { pct: "62.5%" }) });
    await expect(remaining).toContainText(/250/);
    await expect(page.getByText(t("ppm:remainingToInvoice"), { exact: true })).toBeVisible();
  });

  test("the Total Budget tile opens the CapEx / OpEx split", async ({ page }) => {
    await gotoApp(page, "/ppm/" + child.id + "?tab=cost");
    await page.getByRole("button", { name: new RegExp(t("ppm:totalBudget")) }).click();
    const popover = page.getByRole("dialog", { name: t("ppm:capexOpexTitle") });
    await expect(popover.getByRole("cell", { name: t("ppm:opex"), exact: true })).toBeVisible();
    await expect(popover.getByRole("cell", { name: t("ppm:capex"), exact: true })).toBeVisible();
  });

  test("the donut and the bars draw, with a legend entry per Provider", async ({ page }) => {
    await installChartTextProbe(page);
    await gotoApp(page, "/ppm/" + child.id + "?tab=cost");
    for (const title of [donutTitle, barsTitle, columnsTitle]) {
      const chart = page.getByRole("img", { name: title });
      await expect(chart).toBeVisible();
      await expect(chart.locator("canvas").first()).toBeVisible();
      await expect
        .poll(async () => (await chartTexts(page, title)).map((hit) => hit.text))
        .toEqual(expect.arrayContaining([providerA, providerB]));
    }
    await expect.poll(() => donutTotal(page)).toBe(400);
  });

  test("a legend click hides a Provider from the donut and a second click brings it back", async ({
    page,
  }) => {
    await installChartTextProbe(page);
    await gotoApp(page, "/ppm/" + child.id + "?tab=cost");
    const donut = page.getByRole("img", { name: donutTitle });
    await expect.poll(() => donutTotal(page)).toBe(400);
    await clickChartText(page, donut, donutTitle, providerA);
    await expect.poll(() => donutTotal(page)).toBe(300);
    await clickChartText(page, donut, donutTitle, providerA);
    await expect.poll(() => donutTotal(page)).toBe(400);
  });

  test("a parent Initiative shows the invoiced total and Providers of its child", async ({
    page,
    request,
  }) => {
    await json(
      await request.patch("/api/v1/cards/" + child.id, { data: { parent_id: parent.id } }),
    );
    await expect
      .poll(async () => {
        const rollup = await json<{ total_invoiced?: number | null }>(
          await request.get("/api/v1/ppm/initiatives/" + parent.id + "/rollup"),
        );
        return Number(rollup.total_invoiced);
      })
      .toBe(150);
    await installChartTextProbe(page);
    await gotoApp(page, "/ppm/" + parent.id + "?tab=cost");
    const invoiced = invoicedAndPercent(page);
    await expect(invoiced).toHaveCount(1);
    await expect(invoiced).toContainText(/150/);
    await expect
      .poll(async () => (await chartTexts(page, donutTitle)).map((hit) => hit.text))
      .toEqual(expect.arrayContaining([providerA, providerB]));
    await expect.poll(() => donutTotal(page)).toBe(400);
  });

  test("the printable report shows the strip, the CapEx / OpEx table and the three charts", async ({
    page,
  }) => {
    await installChartTextProbe(page);
    await gotoApp(page, "/ppm/" + child.id + "/report");
    await expect(page.getByText(t("ppm:totalInvoiced"), { exact: true })).toBeVisible();
    await expect(invoicedAndPercent(page)).toContainText(/150/);
    await expect(
      page.getByRole("button", { name: new RegExp(t("ppm:totalBudget")) }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("cell", { name: t("ppm:capex"), exact: true }).first(),
    ).toBeVisible();
    for (const title of [donutTitle, barsTitle, columnsTitle]) {
      const chart = page.getByRole("img", { name: title });
      await expect(chart).toBeVisible();
      await expect(chart.locator("canvas").first()).toBeVisible();
    }
    await expect
      .poll(async () => (await chartTexts(page, donutTitle)).map((hit) => hit.text))
      .toEqual(expect.arrayContaining([providerA, providerB]));
  });
});
