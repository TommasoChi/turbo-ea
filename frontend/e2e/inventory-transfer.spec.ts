import { randomUUID } from "node:crypto";
import type { Page, Request, TestInfo } from "@playwright/test";
import * as XLSX from "xlsx";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

// Existing MaterialSymbol spans contribute their glyph text to button names.
const uploadName = (label: string) =>
  new RegExp(`^(?:upload\\s*)?${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`);
function isMutation(request: Request) {
  return ["POST", "PATCH", "PUT", "DELETE"].includes(request.method()) &&
    !(request.method() === "POST" && new URL(request.url()).pathname === "/api/v1/cards/resolve-refs");
}
function workbook(rows: Record<string, unknown>[]): Buffer {
  const book = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(book, XLSX.utils.json_to_sheet(rows), "Application");
  return XLSX.write(book, { type: "buffer", bookType: "xlsx" });
}

async function upload(page: Page, rows: Record<string, unknown>[]) {
  await gotoApp(page, "/inventory?type=Application");
  await page.getByRole("button", { name: uploadName(t("common:actions.import")) }).click();
  const dialog = page.getByRole("dialog", { name: t("inventory:import.title") });
  await expect(dialog).toBeVisible();
  const choosing = page.waitForEvent("filechooser");
  // The existing drop zone has no control role; use its translated visible text.
  await dialog.getByText(t("inventory:import.dropOrBrowse"), { exact: true }).click();
  await (await choosing).setFiles({
    name: "synthetic-inventory.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: workbook(rows),
  });
  return dialog;
}

async function capture(page: Page, testInfo: TestInfo, state: string) {
  for (const viewport of [
    { width: 1600, height: 1000 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(page.getByRole("dialog", { name: t("inventory:import.title") })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`${state}-${viewport.width}.png`) });
  }
}

for (const variant of ["id", "parent_id", "parent_id-with-path"] as const) {
  test(`Excel blocks the entire workbook on withheld ${variant}`, async ({ page }, testInfo) => {
    requireDisposableStack();
    const deniedId = randomUUID();
    const hiddenName = `Synthetic confidential ${randomUUID()}`;
    const hiddenPath = `Synthetic restricted path ${randomUUID()}`;
    const column = variant === "id" ? "id" : "parent_id";
    const writes: string[] = [];
    let denialLookups = 0;
    await page.route("**/api/v1/cards?**", async (route) => {
      const ids = new URL(route.request().url()).searchParams.get("ids")?.split(",") ?? [];
      if (!ids.includes(deniedId)) return route.continue();
      denialLookups++;
      // Synthetic permission denial: no hidden card, type, name or path is returned.
      await route.fulfill({
        json: { items: [], total: 0, page: 1, page_size: ids.length, withheld_ids: [deniedId] },
      });
    });
    await page.route(/\/api\/v1\/(cards|relations|stakeholders)(?:[/?]|$)/, async (route) => {
      if (isMutation(route.request())) {
        writes.push(`${route.request().method()} ${new URL(route.request().url()).pathname}`);
        await route.fulfill({ status: 500, json: { detail: "Unexpected workbook write" } });
      } else await route.fallback();
    });
    const badRow: Record<string, unknown> = { name: hiddenName, [column]: deniedId };
    if (variant === "parent_id-with-path") badRow.parent_path = hiddenPath;
    const dialog = await upload(page, [badRow, { name: `Synthetic valid ${randomUUID()}` }]);
    const message = `Application: ${t("inventory:import.errors.referenceUnavailable", { row: 2, column })}`;
    await expect(dialog.getByRole("listitem")).toHaveText([message]);
    await expect(
      dialog.getByRole("button", {
        name: uploadName(t("inventory:import.importRows", { count: 0 })),
      }),
    ).toBeDisabled();
    for (const sensitive of [deniedId, hiddenName, hiddenPath])
      await expect(dialog).not.toContainText(sensitive);
    expect(denialLookups).toBeGreaterThan(0);
    await capture(page, testInfo, `denied-${variant}`);
    await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
    await expect(dialog).toBeHidden();
    expect(writes).toEqual([]);
  });
}

test("Excel retains unmatched-ID warning and waits for explicit import confirmation", async ({
  page,
}, testInfo) => {
  requireDisposableStack();
  const absentId = randomUUID();
  const writes: string[] = [];
  await page.route(/\/api\/v1\/(cards|relations|stakeholders)(?:[/?]|$)/, async (route) => {
    if (isMutation(route.request())) {
      writes.push(route.request().url());
      await route.fulfill({ status: 500, json: { detail: "Unexpected pre-confirmation write" } });
    } else await route.continue();
  });
  const dialog = await upload(page, [
    { id: absentId, name: `Synthetic unmatched ${randomUUID()}`, attr_businessCriticality: "businessCritical", attr_timeModel: "invest" },
  ]);
  await expect(
    dialog.getByRole("button", {
      name: uploadName(t("inventory:import.importRows", { count: 1 })),
    }),
  ).toBeEnabled();
  await dialog.getByText(t("inventory:import.warningsTitle", { count: 1 })).click();
  await expect(dialog.getByRole("listitem")).toHaveText([
    `Application: ${t("inventory:import.warnings.idNotFoundCreating", { row: 2, id: absentId })}`,
  ]);
  await capture(page, testInfo, "unmatched-id-confirmation");
  await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(writes).toEqual([]);
});

test("Excel validates approval status but omits it from create and update requests", async ({
  page,
}, testInfo) => {
  requireDisposableStack();
  const scratch = new Scratch(page.request);
  const createdIds: string[] = [];
  const payloads: { path: string; body: Record<string, unknown> }[] = [];
  const prefix = `Synthetic Excel status ${randomUUID()}`;
  try {
    const existingId = await scratch.card("Application", `${prefix} existing`);
    const before = await json<{ approval_status: string }>(
      await page.request.get(`/api/v1/cards/${existingId}`),
    );
    // Observe real browser requests; setup and cleanup use the API context.
    page.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if (
        ["POST", "PATCH"].includes(request.method()) &&
        (path === "/api/v1/cards/bulk-create" || path === `/api/v1/cards/${existingId}`)
      ) {
        payloads.push({ path, body: request.postDataJSON() });
      }
    });
    const dialog = await upload(page, [
      { id: existingId, name: `${prefix} renamed`, approval_status: "APPROVED" },
      { name: `${prefix} new`, approval_status: "APPROVED" },
    ]);
    await expect(
      dialog.getByRole("button", {
        name: uploadName(t("inventory:import.importRows", { count: 2 })),
      }),
    ).toBeEnabled();
    const creating = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/cards/bulk-create") &&
        response.request().method() === "POST",
    );
    await dialog
      .getByRole("button", { name: uploadName(t("inventory:import.importRows", { count: 2 })) })
      .click();
    const response = await creating;
    expect(response.ok()).toBe(true);
    const result: { results: { id?: string; status: string }[] } = await response.json();
    for (const row of result.results) if (row.id) createdIds.push(row.id);
    expect(result.results.map((row) => row.status)).toEqual(["created"]);
    await expect(dialog.getByText(t("inventory:import.complete"), { exact: true })).toBeVisible();
    expect(payloads).toHaveLength(2);
    const cardPayloads = payloads.flatMap(({ body }) => [
      body,
      ...(Array.isArray(body.cards) ? body.cards : []),
    ]);
    for (const body of cardPayloads) {
      expect(body).not.toHaveProperty("approval_status");
      expect(body).not.toHaveProperty("status");
    }
    await capture(page, testInfo, "excel-status-imported");
    await dialog.getByRole("button", { name: t("common:actions.done"), exact: true }).click();
    await page.reload({ waitUntil: "domcontentloaded" });
    expect(await json(await page.request.get(`/api/v1/cards/${existingId}`))).toMatchObject({
      name: `${prefix} renamed`,
      approval_status: before.approval_status,
    });
    expect(await json(await page.request.get(`/api/v1/cards/${createdIds[0]}`))).toMatchObject({
      name: `${prefix} new`,
      approval_status: "DRAFT",
    });
  } finally {
    for (const id of createdIds)
      expect((await page.request.delete(`/api/v1/cards/${id}`)).ok()).toBe(true);
    await scratch.dispose();
  }
});

test("Excel refuses an invalid approval status before any write", async ({ page }) => {
  requireDisposableStack();
  const writes: string[] = [];
  await page.route(/\/api\/v1\/(cards|relations|stakeholders)(?:[/?]|$)/, async (route) => {
    if (isMutation(route.request())) {
      writes.push(route.request().url());
      await route.fulfill({ status: 500, json: { detail: "Unexpected invalid-status write" } });
    } else await route.continue();
  });
  const dialog = await upload(page, [
    { name: `Synthetic invalid status ${randomUUID()}`, approval_status: "INVALID" },
  ]);
  await expect(dialog.getByRole("listitem")).toHaveText([
    `Application: ${t("inventory:import.errors.invalidApprovalStatus", { row: 2, status: "INVALID" })}`,
  ]);
  await expect(
    dialog.getByRole("button", {
      name: uploadName(t("inventory:import.importRows", { count: 0 })),
    }),
  ).toBeDisabled();
  await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(writes).toEqual([]);
});
