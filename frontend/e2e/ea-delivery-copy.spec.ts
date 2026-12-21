import { randomUUID } from "node:crypto";
import type { APIRequestContext, Page } from "@playwright/test";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test as base, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

type Document = {
  id: string;
  name: string;
  initiative_id: string;
  status: string;
  revision_number: number;
  parent_id: string | null;
  sections: Record<string, unknown>;
  document_info: Record<string, unknown>;
  signatories: unknown[];
  signed_at: string | null;
};
type CopyFixture = { api: APIRequestContext; initiative: string; source: Document };

const test = base.extend<{ copy: CopyFixture }>({
  copy: async ({ playwright }, run) => {
    requireDisposableStack();
    const api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    const scratch = new Scratch(api);
    let initiative: Awaited<ReturnType<Scratch["initiative"]>> | undefined;
    let source: Document | undefined;
    try {
      initiative = await scratch.initiative("SoAW copy");
      source = await json<Document>(await api.post("/api/v1/soaw", {
        data: {
          name: `E2E SoAW ${randomUUID().slice(0, 8)}`,
          initiative_id: initiative.id,
          document_info: { prepared_by: "Synthetic architect" },
          sections: { purpose: { content: "<p>Synthetic source content</p>", hidden: false } },
        },
      }));
      await run({ api, initiative: initiative.id, source });
    } finally {
      try {
        // Find copies too, including a copy made before a failed navigation assertion.
        if (initiative) {
          const initiativeId = initiative.id;
          const documents = await json<Document[]>(await api.get("/api/v1/soaw"));
          for (const document of documents.filter((item) => item.initiative_id === initiativeId)) {
            expect((await api.delete(`/api/v1/soaw/${document.id}`)).status()).toBe(204);
          }
        }
      } finally {
        try {
          await scratch.dispose();
        } finally {
          await api.dispose();
        }
      }
    }
  },
});

async function openWorkspace(page: Page, fixture: CopyFixture) {
  await gotoApp(page, `/reports/ea-delivery?initiative=${fixture.initiative}`);
  await expect(page.getByRole("heading", { name: t("delivery:workspace.section.deliverables") })).toBeVisible();
  const button = page.getByRole("button", {
    name: t("delivery:soaw.actions", { name: fixture.source.name }), exact: true,
  });
  await expect(button).toHaveCount(1);
  return button;
}

for (const viewport of [{ width: 1600, height: 1000 }, { width: 390, height: 844 }]) {
  test(`duplicates independently with anchored menu at ${viewport.width}px`, async ({ page, copy }, testInfo) => {
    await page.setViewportSize(viewport);
    const before = await json<Document>(await copy.api.get(`/api/v1/soaw/${copy.source.id}`));
    const button = await openWorkspace(page, copy);
    const anchor = await button.elementHandle();
    expect(anchor).not.toBeNull();
    await button.click();
    const menu = page.getByRole("menu");
    const duplicate = menu.getByRole("menuitem", { name: t("delivery:menu.duplicate") });
    await expect(duplicate).toBeVisible();
    // Hold the original element: finding a replacement would miss the remount bug.
    expect(await anchor!.evaluate((element) => element.isConnected)).toBe(true);
    const anchorBox = await anchor!.boundingBox();
    const menuBox = await menu.boundingBox();
    expect(anchorBox).not.toBeNull();
    expect(menuBox).not.toBeNull();
    expect(Math.abs(menuBox!.y - (anchorBox!.y + anchorBox!.height))).toBeLessThan(80);
    expect(menuBox!.x).toBeLessThan(anchorBox!.x + anchorBox!.width);
    expect(menuBox!.x + menuBox!.width).toBeGreaterThan(anchorBox!.x);
    await page.screenshot({ path: testInfo.outputPath(`soaw-menu-${viewport.width}.png`) });

    const responsePromise = page.waitForResponse((response) =>
      response.url().endsWith(`/api/v1/soaw/${copy.source.id}/duplicate`) && response.request().method() === "POST");
    await duplicate.click();
    const response = await responsePromise;
    expect(response.status()).toBe(201);
    const created = await response.json() as Document;
    expect(created.id).not.toBe(copy.source.id);
    expect(created).toMatchObject({
      name: `${copy.source.name} (copy)`, status: "draft", revision_number: 1,
      parent_id: null, initiative_id: copy.initiative, signatories: [], signed_at: null,
      sections: before.sections, document_info: before.document_info,
    });
    await expect(page).toHaveURL(new RegExp(`/ea-delivery/soaw/${created.id}$`));
    const name = page.getByRole("textbox", { name: t("delivery:editor.documentName") });
    await expect(name).toHaveValue(created.name);
    await page.screenshot({ path: testInfo.outputPath(`soaw-copy-editor-${viewport.width}.png`) });
    await name.fill(`${created.name} edited`);
    const saved = page.waitForResponse((reply) =>
      reply.url().endsWith(`/api/v1/soaw/${created.id}`) && reply.request().method() === "PATCH");
    // The editor deliberately provides the same save action at its top and bottom.
    await page.getByRole("button", { name: t("delivery:editor.save") }).first().click();
    expect((await saved).ok()).toBe(true);
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(name).toHaveValue(`${created.name} edited`);
    expect(await json<Document>(await copy.api.get(`/api/v1/soaw/${copy.source.id}`))).toEqual(before);
  });
}

test("failed duplicate keeps the source and permits another attempt", async ({ page, copy }) => {
  await openWorkspace(page, copy);
  const endpoint = `**/api/v1/soaw/${copy.source.id}/duplicate`;
  await page.route(endpoint, (route) => route.fulfill({ status: 500, json: { detail: "Synthetic duplication failure" } }));
  await page.getByRole("button", { name: t("delivery:soaw.actions", { name: copy.source.name }), exact: true }).click();
  await page.getByRole("menuitem", { name: t("delivery:menu.duplicate") }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Synthetic duplication failure" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/reports/ea-delivery\\?initiative=${copy.initiative}$`));
  expect((await json<Document>(await copy.api.get(`/api/v1/soaw/${copy.source.id}`))).name).toBe(copy.source.name);
  await page.unroute(endpoint);
  await page.getByRole("button", { name: t("delivery:soaw.actions", { name: copy.source.name }), exact: true }).click();
  const response = page.waitForResponse((reply) => reply.url().endsWith(`/soaw/${copy.source.id}/duplicate`));
  await page.getByRole("menuitem", { name: t("delivery:menu.duplicate") }).click();
  expect((await response).status()).toBe(201);
  await expect(page.getByRole("textbox", { name: t("delivery:editor.documentName") })).toHaveValue(`${copy.source.name} (copy)`);
});

test.describe("view-only access", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });
  test("offers preview but no duplicate and refuses the API mutation", async ({ page, copy }) => {
    const button = await openWorkspace(page, copy);
    await button.click();
    await expect(page.getByRole("menuitem", { name: t("delivery:menu.preview") })).toBeVisible();
    await expect(page.getByRole("menuitem", { name: t("delivery:menu.duplicate") })).toHaveCount(0);
    expect((await page.request.post(`/api/v1/soaw/${copy.source.id}/duplicate`)).status()).toBe(403);
  });
});
