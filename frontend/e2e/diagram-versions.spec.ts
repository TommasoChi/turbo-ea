/**
 * Draw.io history across the editor and viewer, including a local draft
 * and a restored pending card that still needs explicit Sync.
 */
import { randomUUID } from "node:crypto";

import { request, type APIRequestContext, type Frame, type Page } from "@playwright/test";

import { captureProfile } from "./archimate-profile-support";
import { drawio, expect, gotoApp, test, waitForDrawio, BASE_URL, STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

const twoPageXml = (pendingName: string) =>
  '<mxfile host="Embed"><diagram id="e2e-v-page-1" name="Page-1"><mxGraphModel><root>' +
  '<mxCell id="0"/><mxCell id="1" parent="0"/>' +
  '<mxCell id="first-shape" value="On page one" style="rounded=1;" vertex="1" parent="1">' +
  '<mxGeometry x="40" y="40" width="120" height="60" as="geometry"/></mxCell>' +
  `<object id="pending" label="${pendingName}" cardName="${pendingName}" cardId="pending-version-test" ` +
  'cardType="Application" pending="1"><mxCell style="rounded=1;dashed=1;" vertex="1" parent="1">' +
  '<mxGeometry x="40" y="130" width="160" height="60" as="geometry"/></mxCell></object>' +
  '</root></mxGraphModel></diagram><diagram id="e2e-v-page-2" name="Page-2"><mxGraphModel><root>' +
  '<mxCell id="0"/><mxCell id="1" parent="0"/>' +
  '<mxCell id="second-shape" value="On page two" style="ellipse;" vertex="1" parent="1">' +
  '<mxGeometry x="200" y="120" width="120" height="60" as="geometry"/></mxCell>' +
  '</root></mxGraphModel></diagram></mxfile>';

interface VersionRow {
  id: string;
  version_no: number;
  kind: string;
  restored_from: number | null;
  page_count: number;
  notation: "archimate" | "standard";
  is_current: boolean;
}

function pageNames(xml: string): string[] {
  return [...xml.matchAll(/<diagram\b[^>]*\bname="([^"]*)"/g)].map((m) => m[1]);
}

async function withApi<T>(fn: (api: APIRequestContext) => Promise<T>): Promise<T> {
  const api = await request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  try {
    return await fn(api);
  } finally {
    await api.dispose();
  }
}

interface DiagramData {
  xml: string;
  notation: "archimate" | "standard";
}

function storedData(id: string): Promise<DiagramData> {
  return withApi(async (api) => {
    const { data } = await json<{ data: DiagramData }>(await api.get(`/api/v1/diagrams/${id}`));
    return data;
  });
}

async function readDraft(page: Page, id: string): Promise<string | null> {
  const user = await json<{ id: string }>(await page.request.get("/api/v1/auth/me"));
  expect(user.id).toBeTruthy();
  const key = `turbo-ea-diagram-draft-v2-${encodeURIComponent(user.id)}:${encodeURIComponent(id)}`;
  return page.evaluate((key) => localStorage.getItem(key), key);
}

function canvasLabels(frame: Frame): Promise<string[]> {
  return frame.evaluate(() => {
    type Graph = { getModel: () => { cells: Record<string, { value?: unknown }> } };
    const graph = (window as unknown as { __turboGraph: Graph }).__turboGraph;
    return Object.values(graph.getModel().cells).map((cell) => String(cell.value ?? ""));
  });
}

function versions(id: string): Promise<VersionRow[]> {
  return withApi(async (api) => {
    const res = await api.get(`/api/v1/diagrams/${id}/versions`);
    expect(res.ok(), `GET versions answered ${res.status()}`).toBeTruthy();
    return (await res.json()) as VersionRow[];
  });
}

/** Adds a labelled shape to the page on screen, the way a user's edit does. */
async function addShape(frame: Frame, label: string): Promise<void> {
  await frame.evaluate((value) => {
    type Graph = {
      getModel: () => { beginUpdate: () => void; endUpdate: () => void };
      getDefaultParent: () => unknown;
      insertVertex: (p: unknown, id: null, v: string, x: number, y: number, w: number, h: number) => unknown;
    };
    const graph = (window as unknown as { __turboGraph: Graph }).__turboGraph;
    const model = graph.getModel();
    model.beginUpdate();
    try {
      graph.insertVertex(graph.getDefaultParent(), null, value, 300, 300, 120, 60);
    } finally {
      model.endUpdate();
    }
  }, label);
}

/** DrawIO's Save that keeps the editor open (Ctrl+S is Save & Exit here). */
async function save(page: Page, diagramId: string): Promise<void> {
  const saved = page.waitForResponse(
    (r) => new URL(r.url()).pathname === `/api/v1/diagrams/${diagramId}` && r.request().method() === "PATCH",
    { timeout: 30_000 },
  );
  const container = drawio(page).locator(".geDiagramContainer");
  const box = await container.boundingBox();
  if (!box) throw new Error("no canvas box");
  await container.click({ position: { x: box.width - 40, y: box.height - 40 } });
  await page.keyboard.press("Control+Shift+S");
  expect((await saved).ok()).toBeTruthy();
  await expect(page.getByText(t("diagrams:editor.saved"), { exact: true })).toBeVisible();
}

test.describe("diagram version history", () => {
  test("cancel keeps the unsaved drawing; restore from the viewer recovers both pages and notation", async ({
    page,
  }, info) => {
    requireDisposableStack();
    test.setTimeout(120_000);
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.clock.install();
    page.on("dialog", (dialog) => dialog.accept().catch(() => {}));

    const pendingName = `E2E pending ${randomUUID()}`;
    const { id } = await withApi(async (api) =>
      json<{ id: string }>(await api.post("/api/v1/diagrams", {
        data: { name: `E2E versions ${randomUUID()}`, data: { xml: twoPageXml(pendingName), notation: "archimate" } },
      })),
    );
    const path = `/diagrams/${id}`;
    const apiPath = `/api/v1${path}`;
    const history = page.getByRole("dialog", { name: t("diagrams:versions.title") });
    const confirm = page.getByRole("dialog", { name: t("diagrams:versions.confirmTitle", { version: 2 }) });
    const close = t("diagrams:versions.close");

    try {
      await gotoApp(page, `${path}/edit`);
      const frame = await waitForDrawio(page);
      await expect.poll(() => canvasLabels(frame)).toContain("On page one");
      await addShape(frame, "First save");
      await save(page, id);
      await addShape(frame, "Second save");
      await save(page, id);

      const before = await versions(id);
      expect(before.map((v) => [v.version_no, v.kind, v.page_count, v.notation])).toEqual([
        [3, "save", 2, "archimate"],
        [2, "save", 2, "archimate"],
        [1, "baseline", 2, "archimate"],
      ]);
      const saved = await storedData(id);
      expect(saved.xml).toContain("Second save");

      await captureProfile(page, info, "diagram-editor-toolbar-reachable", page.getByTitle(t("diagrams:editor.title"), { exact: true }), {
        reveal: async () => {
          const more = page.getByRole("button", { name: t("diagrams:editor.toolbar.moreActions"), exact: true });
          await expect(more).toBeInViewport({ ratio: 1 });
          await expect(drawio(page).getByText(t("common:actions.save"), { exact: true })).toBeInViewport({ ratio: 1 });
          await expect(page.getByRole("button").filter({ hasText: t("diagrams:editor.toolbar.sync") })).toBeInViewport({ ratio: 1 });
          await more.focus();
          await more.press("Enter");
          const historyAction = page.getByRole("menuitem", { name: new RegExp(t("diagrams:versions.open") + "$") });
          await expect(historyAction).toBeInViewport({ ratio: 1 });
          await expect(historyAction).toBeEnabled();
          await page.keyboard.press("Escape");
          await expect(more).toBeFocused();
        },
      });
      await addShape(frame, "Unsaved edit");
      await expect.poll(() => readDraft(page, id)).toContain("Unsaved edit");
      await page.getByRole("button", { name: t("diagrams:editor.toolbar.moreActions"), exact: true }).click();
      await page.getByRole("menuitem", { name: new RegExp(t("diagrams:versions.open") + "$") }).click();
      await expect(history.getByTestId("diagram-version-3")).toContainText(t("diagrams:versions.current"));
      await captureProfile(page, info, "diagram-history-current-and-saved-versions", history);
      await history.getByTestId("diagram-version-2")
        .getByRole("button", { name: new RegExp(t("diagrams:versions.restore") + "$") }).click();
      await expect(confirm).toContainText(t("diagrams:versions.confirmUnsaved"));
      await page.screenshot({ path: info.outputPath("restore-unsaved-confirmation-1600x1000.png") });
      await confirm.getByRole("button", { name: t("diagrams:versions.cancel"), exact: true }).click();
      await expect(confirm).toBeHidden();
      await history.getByRole("button", { name: close, exact: true }).click();

      await expect.poll(() => canvasLabels(frame)).toContain("Unsaved edit");
      expect(await readDraft(page, id)).toContain("Unsaved edit");
      expect(await storedData(id)).toEqual(saved);
      expect(await versions(id)).toEqual(before);

      // Change settings alone from another session while the unsaved draft stays local.
      await withApi(async (api) => {
        await json(await api.patch(apiPath, { data: { data: { ...saved, notation: "standard" } } }));
      });
      const standard = await storedData(id);
      expect(standard.notation).toBe("standard");
      expect(standard.xml).toBe(saved.xml);
      expect((await versions(id)).map((v) => v.version_no)).toEqual([3, 2, 1]);

      await gotoApp(page, path);
      await page.getByRole("button", { name: t("diagrams:versions.openTooltip"), exact: true }).click();
      await history.getByTestId("diagram-version-2")
        .getByRole("button", { name: new RegExp(t("diagrams:versions.preview") + "$") }).click();
      const preview = page.getByRole("dialog", { name: t("diagrams:versions.previewTitle", { version: 2 }) });
      const viewer = preview.getByTitle(t("diagrams:versions.previewFrame", { version: 2 }));
      await expect(viewer).toBeVisible();
      await expect(preview.getByText(t("diagrams:gallery.notation.archimate"), { exact: true })).toBeVisible();
      const viewerUrl = new URL(await viewer.getAttribute("src") ?? "", page.url());
      expect(viewerUrl.searchParams.get("lightbox")).toBe("1");
      expect(viewerUrl.searchParams.get("nav")).toBe("1");
      expect(viewerUrl.searchParams.has("edit")).toBe(false);
      const previewXml = decodeURIComponent(viewerUrl.hash.slice(2));
      expect(pageNames(previewXml)).toEqual(["Page-1", "Page-2"]);
      expect(previewXml).toContain("First save");
      expect(previewXml).not.toContain("Second save");
      expect(await storedData(id)).toEqual(standard);
      expect(await readDraft(page, id)).toContain("Unsaved edit");

      await preview.getByRole("button", { name: new RegExp(t("diagrams:versions.restore") + "$") }).click();
      await expect(confirm).toContainText(t("diagrams:versions.confirmBody"));
      await expect(confirm).toContainText(t("diagrams:versions.confirmPending"));
      const restored = page.waitForResponse((response) =>
        new URL(response.url()).pathname === `${apiPath}/versions/${before[1].id}/restore` &&
        response.request().method() === "POST",
      );
      await confirm.getByRole("button", { name: new RegExp(t("diagrams:versions.confirmRestore") + "$") }).click();
      expect((await restored).ok()).toBe(true);
      await expect(page).toHaveURL(`${path}/edit`);
      await expect(page.getByText(t("diagrams:versions.restored", { version: 2 }))).toBeVisible();

      // The pending card opens the explicit review without creating inventory data.
      await expect(page.getByText(t("diagrams:sync.title"), { exact: true })).toBeVisible();
      await expect(page.getByText(pendingName, { exact: true })).toBeVisible();
      await page.screenshot({ path: info.outputPath("restored-drawing-sync-review-1600x1000.png") });
      await page.keyboard.press("Escape");
      await expect(page.getByText(t("diagrams:sync.title"), { exact: true })).toBeHidden();

      const reloaded = await waitForDrawio(page);
      await expect.poll(() => canvasLabels(reloaded)).toContain("First save");
      expect(await canvasLabels(reloaded)).not.toContain("Unsaved edit");
      await page.clock.runFor(6_500);
      expect(await readDraft(page, id)).toBeNull();
      await expect(page.getByRole("button", { name: t("diagrams:editor.restore.accept"), exact: true })).toHaveCount(0);

      const stored = await storedData(id);
      expect(stored.notation).toBe("archimate");
      expect(pageNames(stored.xml)).toEqual(["Page-1", "Page-2"]);
      expect(stored.xml).toContain("On page two");
      expect(stored.xml).toContain("First save");
      expect(stored.xml).not.toContain("Second save");
      expect(stored.xml).toContain('pending="1"');
      await withApi(async (api) => {
        const { items } = await json<{ items: { name: string }[] }>(
          await api.get("/api/v1/cards", { params: { type: "Application", search: pendingName } }),
        );
        expect(items.some((item) => item.name === pendingName)).toBe(false);
      });

      const after = await versions(id);
      expect(after.map((v) => [v.version_no, v.kind, v.restored_from, v.notation, v.is_current])).toEqual([
        [5, "restore", 2, "archimate", true],
        [4, "baseline", null, "standard", false],
        [3, "save", null, "archimate", false],
        [2, "save", null, "archimate", false],
        [1, "baseline", null, "archimate", false],
      ]);
    } finally {
      expect((await withApi((api) => api.delete(apiPath))).ok(), "delete the test diagram").toBe(true);
    }
  });
});
