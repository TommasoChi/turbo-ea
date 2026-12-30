import { randomUUID } from "node:crypto";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { BASE_URL, expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

// A real, disposable process: every revision has the same BPMN shape, so a
// response for the wrong revision would paint plausible but incorrect dots.
const bpmnXml = `<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
 xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
 xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" targetNamespace="urn:turboea:e2e">
 <bpmn:process id="Process_Revision" isExecutable="false">
  <bpmn:task id="Task_Revision" name="Synthetic revision step" />
 </bpmn:process>
 <bpmndi:BPMNDiagram id="Diagram_Revision"><bpmndi:BPMNPlane id="Plane_Revision" bpmnElement="Process_Revision">
  <bpmndi:BPMNShape id="Shape_Revision" bpmnElement="Task_Revision">
   <dc:Bounds x="120" y="100" width="180" height="100" />
  </bpmndi:BPMNShape>
 </bpmndi:BPMNPlane></bpmndi:BPMNDiagram>
</bpmn:definitions>`;

interface Revision {
  id: string;
  revision: number;
}

const revisionName = (revision: Revision) =>
  new RegExp(t("bpm:flowTab.revisionLabel", { revision: revision.revision }));
// bpmn-js overlays are non-semantic canvas decorations. Their public renderer
// classes and title attributes are the contract; all controls use roles.
const dots = (scope: Page | Locator) => scope.locator(".turboea-link-dot");
const dot = (scope: Page | Locator, name: string) =>
  scope.locator(".turboea-link-dots").getByTitle(name, { exact: true });

let api: APIRequestContext;
let scratch: Scratch;
let processId: string;
let archived: Revision;
let withdrawn: Revision;
let published: Revision;
let draft: Revision;
let pending: Revision;
let empty: Revision;
let base: string;
const names = {
  organizationA: `E2E revision organization A ${randomUUID().slice(0, 8)}`,
  organizationB: `E2E revision organization B ${randomUUID().slice(0, 8)}`,
  data: `E2E published data ${randomUUID().slice(0, 8)}`,
  draft: `E2E draft application ${randomUUID().slice(0, 8)}`,
  pending: `E2E pending application ${randomUUID().slice(0, 8)}`,
};

async function createRevision(
  api: APIRequestContext,
  links: Record<string, unknown> = {},
): Promise<Revision> {
  const revision = await json<Revision>(
    await api.post(`${base}/drafts`, { data: { bpmn_xml: bpmnXml } }),
  );
  if (Object.keys(links).length) {
    await json(
      await api.put(`${base}/versions/${revision.id}/draft-elements/Task_Revision`, {
        data: links,
      }),
    );
  }
  return revision;
}

async function publish(api: APIRequestContext, revision: Revision): Promise<void> {
  await json(await api.post(`${base}/versions/${revision.id}/submit`));
  await json(await api.post(`${base}/versions/${revision.id}/approve`));
}

async function openFlow(page: Page): Promise<void> {
  await gotoApp(page, `/cards/${processId}?tab=processFlow`);
  await expect(page.getByRole("button", { name: t("bpm:flowTab.viewFullSize") })).toBeVisible();
  await expect(dot(page, names.data)).toBeVisible();
}

async function openDraftFullScreen(
  page: Page,
  api: APIRequestContext,
  revision: Revision,
): Promise<Locator> {
  await page.getByRole("tab", { name: t("bpm:flowTab.drafts"), exact: true }).click();
  await expect(page.getByRole("button", { name: revisionName(revision) })).toBeVisible();
  const rows = await json<Revision[]>(await api.get(`${base}/drafts`));
  const index = rows.findIndex((row) => row.id === revision.id);
  expect(index).toBeGreaterThanOrEqual(0);
  await page
    .getByRole("button", { name: t("bpm:flowTab.viewFullScreen") })
    .nth(index)
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(revisionName(revision)).first()).toBeVisible();
  return dialog;
}

test.describe("process revision link dots", () => {
  test.setTimeout(60_000);
  test.use({ viewport: { width: 1600, height: 1000 } });

  test.beforeAll(async ({ playwright }) => {
    requireDisposableStack();
    api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    const request = api;
    scratch = new Scratch(api);
    processId = await scratch.card(
      "BusinessProcess",
      `E2E revision process ${randomUUID().slice(0, 8)}`,
    );
    base = `/api/v1/bpm/processes/${processId}/flow`;
    const organizationA = await scratch.card("Organization", names.organizationA);
    const organizationB = await scratch.card("Organization", names.organizationB);
    const types = await json<{ key: string; subtypes?: { key: string }[] }[]>(await api.get("/api/v1/metamodel/types"));
    const dataSubtype = types.find((type) => type.key === "DataObject")?.subtypes?.[0]?.key;
    expect(dataSubtype, "DataObject has a declared subtype for the synthetic fixture").toBeTruthy();
    const data = await scratch.card("DataObject", names.data, { subtype: dataSubtype });
    const draftApp = await scratch.card("Application", names.draft);
    const pendingApp = await scratch.card("Application", names.pending);
    const publishedLinks = {
      organization_ids: [organizationA, organizationB],
      data_object_id: data,
    };
    archived = await createRevision(request, publishedLinks);
    await publish(request, archived);
    withdrawn = await createRevision(request, publishedLinks);
    await publish(request, withdrawn);
    await json(
      await request.post(`${base}/versions/${withdrawn.id}/withdraw`, {
        data: { reason: "Synthetic revision history coverage" },
      }),
    );
    published = await createRevision(request, publishedLinks);
    await publish(request, published);
    draft = await createRevision(request, { application_id: draftApp });
    pending = await createRevision(request, { application_id: pendingApp });
    await json(await request.post(`${base}/versions/${pending.id}/submit`));
    empty = await createRevision(request);
  });

  test.afterAll(async () => {
    try {
      await scratch?.dispose();
    } finally {
      await api?.dispose();
    }
  });

  test("published inline and full screen group two organizations into one dot", async ({
    page,
  }, testInfo) => {
    await openFlow(page);
    await expect(dots(page)).toHaveCount(2);
    // The viewer can rebuild its overlays, and the API may return either organization order.
    const groupedOrganizations = (scope: Page | Locator) =>
      dots(scope).and(
        dot(scope, `${names.organizationA}, ${names.organizationB}`).or(
          dot(scope, `${names.organizationB}, ${names.organizationA}`),
        ),
      );
    await expect(groupedOrganizations(page)).toBeVisible();
    await page.screenshot({
      path: testInfo.outputPath("published-inline-desktop-1600.png"),
      fullPage: true,
    });
    await page.getByRole("button", { name: t("bpm:flowTab.viewFullSize") }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText(revisionName(published)).first()).toBeVisible();
    await expect(dots(dialog)).toHaveCount(2);
    await expect(dot(dialog, names.data)).toBeVisible();
    await expect(groupedOrganizations(dialog)).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("published-fullscreen-desktop-1600.png") });
  });

  test("test_flow_revision uses only the selected draft or pending links inline and full screen", async ({
    page,
    request,
  }, testInfo) => {
    await openFlow(page);
    await page.getByRole("tab", { name: t("bpm:flowTab.drafts"), exact: true }).click();
    for (const [revision, name] of [
      [draft, names.draft],
      [pending, names.pending],
    ] as const) {
      const preview = page.getByRole("button", { name: revisionName(revision) });
      await preview.click();
      // Collapse retains cached drafts in the DOM. Only the expanded canvas
      // is visible; assertions must ignore the retained, hidden revisions.
      const activePreview = page.locator(".djs-container:visible");
      await expect(activePreview).toHaveCount(1);
      await expect(dots(activePreview)).toHaveCount(1);
      await expect(dot(activePreview, name)).toBeVisible();
      await expect(dot(activePreview, names.data)).toHaveCount(0);
      await page.screenshot({
        path: testInfo.outputPath(`revision-${revision.revision}-inline-desktop-1600.png`),
        fullPage: true,
      });
      await preview.click();
      const dialog = await openDraftFullScreen(page, request, revision);
      await expect(dots(dialog)).toHaveCount(1);
      await expect(dot(dialog, name)).toBeVisible();
      await page.screenshot({
        path: testInfo.outputPath(`revision-${revision.revision}-fullscreen-desktop-1600.png`),
      });
      await dialog.getByRole("button", { name: "close", exact: true }).click();
    }
  });

  test("changing revision while the first link response is pending never paints stale dots", async ({
    page,
    request,
  }, testInfo) => {
    let release!: () => void;
    let started!: () => void;
    let finished!: () => void;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    const requested = new Promise<void>((resolve) => {
      started = resolve;
    });
    const answered = new Promise<void>((resolve) => {
      finished = resolve;
    });
    await page.route(`**${base}/versions/${draft.id}/draft-elements`, async (route) => {
      const response = await route.fetch();
      started();
      await held;
      try {
        await route.fulfill({ response });
      } finally {
        finished();
      }
    });
    try {
      await openFlow(page);
      const first = await openDraftFullScreen(page, request, draft);
      await requested;
      await expect(dots(first)).toHaveCount(0);
      await first.getByRole("button", { name: "close", exact: true }).click();
      const second = await openDraftFullScreen(page, request, pending);
      await expect(dot(second, names.pending)).toBeVisible();
      release();
      await answered;
      await expect(dots(second)).toHaveCount(1);
      await expect(dot(second, names.draft)).toHaveCount(0);
      await page.screenshot({
        path: testInfo.outputPath("pending-after-delayed-draft-desktop-1600.png"),
      });
    } finally {
      release();
    }
  });

  test("a failed draft link read clears dots and does not substitute published links", async ({
    page,
    request,
  }, testInfo) => {
    await page.route(`**${base}/versions/${draft.id}/draft-elements`, (route) =>
      route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Synthetic draft link failure" }),
      }),
    );
    await openFlow(page);
    const failed = page.waitForResponse(
      (response) =>
        response.url().endsWith(`/versions/${draft.id}/draft-elements`) &&
        response.status() === 500,
    );
    const dialog = await openDraftFullScreen(page, request, draft);
    await failed;
    await expect(dialog.getByText("Synthetic revision step", { exact: true })).toBeVisible();
    await expect(dots(dialog)).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath("draft-links-failed-desktop-1600.png") });
  });

  test("archived and withdrawn full screen revisions have no reconstructed links", async ({
    page,
  }, testInfo) => {
    await openFlow(page);
    await page.getByRole("tab", { name: t("common:status.archived"), exact: true }).click();
    for (const revision of [archived, withdrawn]) {
      await page.getByRole("button", { name: revisionName(revision) }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByText("Synthetic revision step", { exact: true })).toBeVisible();
      await expect(dots(dialog)).toHaveCount(0);
      await page.screenshot({
        path: testInfo.outputPath(`historical-${revision.revision}-fullscreen-desktop-1600.png`),
      });
      await dialog.getByRole("button", { name: "close", exact: true }).click();
    }
  });

  test("a draft with no links renders no dots on mobile", async ({ page, request }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openFlow(page);
    const dialog = await openDraftFullScreen(page, request, empty);
    await expect(dialog.getByText("Synthetic revision step", { exact: true })).toBeVisible();
    await expect(dots(dialog)).toHaveCount(0);
    await page.screenshot({
      path: testInfo.outputPath("unlinked-draft-fullscreen-mobile-390.png"),
    });
  });

  test("published print exports dots into the SVG and only the drawn legend kinds", async ({
    page,
  }, testInfo) => {
    await openFlow(page);
    const popup = page.waitForEvent("popup");
    await page.getByRole("button", { name: t("bpm:flowTab.printPdf") }).click();
    const print = await popup;
    try {
      await expect(
        print.getByRole("button", { name: t("bpm:flowTab.printSaveAsPdf") }),
      ).toBeVisible();
      await expect(print.locator("svg .turboea-link-dots-layer circle")).toHaveCount(2);
      await expect(print.locator("svg .turboea-link-dot-organization")).toHaveCount(1);
      await expect(print.locator("svg .turboea-link-dot-data_object")).toHaveCount(1);
      await expect(print.locator("svg .turboea-link-dot-application")).toHaveCount(0);
      await expect(print.locator(".legend-item")).toHaveCount(2);
      await expect(print.locator(".legend-item")).toHaveText([
        t("bpm:flowTab.dataObject"),
        t("bpm:flowTab.organization"),
      ]);
      await print.screenshot({
        path: testInfo.outputPath("published-print-desktop-1600.png"),
        fullPage: true,
      });
    } finally {
      await print.close();
    }
  });
});
