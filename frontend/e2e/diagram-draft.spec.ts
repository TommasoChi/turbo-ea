/**
 * Draw.io autosaves the entire multipage file and its notation while there
 * are unsaved changes. Opening, decorating and switching pages do not create
 * a draft by themselves.
 */
import { randomUUID } from "node:crypto";

import { request, type APIRequestContext, type Frame, type Page } from "@playwright/test";

import {
  drawio,
  expect,
  findCard,
  gotoApp,
  test,
  waitForDrawio,
  BASE_URL,
  STORAGE_STATE,
} from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

/** What DrawIO's own save writes for a two-page diagram (uncompressed). */
const TWO_PAGE_XML =
  '<mxfile host="Embed"><diagram id="e2e-page-1" name="Page-1"><mxGraphModel><root>' +
  '<mxCell id="0"/><mxCell id="1" parent="0"/>' +
  '<mxCell id="first-shape" value="On page one" style="rounded=1;" vertex="1" parent="1">' +
  '<mxGeometry x="40" y="40" width="120" height="60" as="geometry"/></mxCell>' +
  '</root></mxGraphModel></diagram><diagram id="e2e-page-2" name="Page-2"><mxGraphModel><root>' +
  '<mxCell id="0"/><mxCell id="1" parent="0"/>' +
  '<mxCell id="second-shape" value="On page two" style="ellipse;" vertex="1" parent="1">' +
  '<mxGeometry x="200" y="120" width="120" height="60" as="geometry"/></mxCell>' +
  '</root></mxGraphModel></diagram></mxfile>';

const draftKey = (userId: string, id: string) =>
  `turbo-ea-diagram-draft-v2-${encodeURIComponent(userId)}:${encodeURIComponent(id)}`;

/** The `<diagram>` pages of a stored file, by name, in order. */
function pageNames(xml: string): string[] {
  return [...xml.matchAll(/<diagram\b[^>]*\bname="([^"]*)"/g)].map((m) => m[1]);
}

interface Relation {
  id: string;
  type: string;
  source_id: string;
  target_id: string;
  source: { name: string; type: string };
  target: { name: string; type: string };
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

/** A linked card cell as the editor stores one (no logo, no label rows yet). */
function cardCell(id: string, cardId: string, name: string, type: string, x: number): string {
  return (
    `<object label="${esc(name)}" cardId="${cardId}" cardType="${type}" id="${id}">` +
    `<mxCell style="rounded=1;whiteSpace=wrap;html=1;" vertex="1" parent="1">` +
    `<mxGeometry x="${x}" y="40" width="180" height="60" as="geometry"/></mxCell></object>`
  );
}

/** A page holding a demo relation's two cards and its synced edge. */
function linkedPage(pageId: string, name: string, prefix: string, rel: Relation): string {
  return (
    `<diagram id="${pageId}" name="${name}"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>` +
    cardCell(`${prefix}-src`, rel.source_id, rel.source.name, rel.source.type, 40) +
    cardCell(`${prefix}-tgt`, rel.target_id, rel.target.name, rel.target.type, 360) +
    `<object label="" relationId="${rel.id}" relationType="${rel.type}" id="${prefix}-edge">` +
    `<mxCell style="edgeStyle=orthogonalEdgeStyle;endArrow=block;" edge="1" parent="1" ` +
    `source="${prefix}-src" target="${prefix}-tgt"><mxGeometry relative="1" as="geometry"/></mxCell></object>` +
    `</root></mxGraphModel></diagram>`
  );
}

/** Shows the page with the given index, the way a click on its tab does. */
async function selectPage(frame: Frame, index: number): Promise<void> {
  await frame.evaluate((i) => {
    const ui = (window as unknown as { __turboUi: { pages: unknown[]; selectPage: (p: unknown) => void } }).__turboUi;
    ui.selectPage(ui.pages[i]);
  }, index);
}

/** DrawIO's own "unsaved changes" flag. */
function drawioModified(frame: Frame): Promise<boolean> {
  return frame.evaluate(
    () => (window as unknown as { __turboUi: { editor: { modified: boolean } } }).__turboUi.editor.modified,
  );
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

/**
 * DrawIO's own Save, which keeps the editor open: Ctrl+Shift+S, since the
 * editor runs DrawIO with `saveAndExit=1`, which binds Ctrl+S to Save & Exit.
 * Resolves with the XML the SPA PATCHed.
 */
async function saveWithShortcut(page: Page, diagramId: string): Promise<string> {
  const saved = page.waitForResponse(
    (r) => new URL(r.url()).pathname === `/api/v1/diagrams/${diagramId}` && r.request().method() === "PATCH",
    { timeout: 30_000 },
  );
  const container = drawio(page).locator(".geDiagramContainer");
  const box = await container.boundingBox();
  if (!box) throw new Error("no canvas box");
  await container.click({ position: { x: box.width - 40, y: box.height - 40 } });
  await page.keyboard.press("Control+Shift+S");
  const response = await saved;
  expect(response.ok()).toBeTruthy();
  const body = JSON.parse(response.request().postData() ?? "{}") as { data?: { xml?: string } };
  return body.data?.xml ?? "";
}

interface Drawing {
  xml: string;
  notation?: "standard" | "archimate";
}

async function readDraft(page: Page, diagramId: string): Promise<Drawing | null> {
  const user = await json<{ id: string }>(await page.request.get("/api/v1/auth/me"));
  expect(user.id).toBeTruthy();
  const raw = await page.evaluate((key) => localStorage.getItem(key), draftKey(user.id, diagramId));
  return raw === null ? null : (JSON.parse(raw) as Drawing);
}

async function withApi<T>(fn: (api: APIRequestContext) => Promise<T>): Promise<T> {
  const api = await request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  try {
    return await fn(api);
  } finally {
    await api.dispose();
  }
}

function storedDrawing(id: string): Promise<Drawing> {
  return withApi(async (api) => {
    const { data } = await json<{ data: Drawing }>(await api.get(`/api/v1/diagrams/${id}`));
    return data;
  });
}

/** Leaves the editor for the viewer and opens it again. */
async function reopen(page: Page, diagramId: string): Promise<Frame> {
  await gotoApp(page, `/diagrams/${diagramId}`);
  await gotoApp(page, `/diagrams/${diagramId}/edit`);
  return waitForDrawio(page);
}

test.describe("diagram editor local draft", () => {
  const created: string[] = [];

  test.beforeAll(() => requireDisposableStack());

  test.beforeEach(({ page }) => {
    // The editor's beforeunload guard fires while a change is pending.
    page.on("dialog", (dialog) => dialog.accept().catch(() => {}));
  });

  test.afterAll(async () => {
    await withApi(async (api) => {
      for (const id of created) {
        expect((await api.delete(`/api/v1/diagrams/${id}`)).ok(), "delete the test diagram").toBe(true);
      }
    });
  });

  async function createTwoPageDiagram(notation: Drawing["notation"] = "standard"): Promise<string> {
    const id = await withApi(async (api) => {
      const res = await api.post("/api/v1/diagrams", {
        data: { name: `E2E two pages ${randomUUID()}`, data: { xml: TWO_PAGE_XML, notation } },
      });
      expect(res.ok(), `POST /diagrams answered ${res.status()}`).toBeTruthy();
      return ((await res.json()) as { id: string }).id;
    });
    created.push(id);
    return id;
  }

  test("a saved two-page diagram reopens without a draft and saves both pages again", async ({ page }) => {
    const id = await createTwoPageDiagram();

    // The page's clock, so the 5 s draft interval can be run through without
    // a sleep. It flows like the real one until `runFor` moves it on.
    await page.clock.install();
    await gotoApp(page, `/diagrams/${id}/edit`);
    let frame = await waitForDrawio(page);
    await addShape(frame, "First edit");
    const firstSave = await saveWithShortcut(page, id);
    expect(pageNames(firstSave)).toEqual(["Page-1", "Page-2"]);

    // Stay in the editor past the 5 s draft interval with nothing unsaved.
    await page.clock.runFor(6_500);
    expect(await readDraft(page, id), "no draft after a save").toBeNull();

    frame = await reopen(page, id);
    const restore = page.getByRole("button", { name: t("diagrams:editor.restore.accept"), exact: true });
    await expect(restore).toHaveCount(0);
    await addShape(frame, "Next morning");
    await saveWithShortcut(page, id);

    const { xml: stored } = await storedDrawing(id);
    expect(pageNames(stored), "both pages are still stored").toEqual(["Page-1", "Page-2"]);
    expect(stored).toContain("On page two");
    expect(stored).toContain("Next morning");
  });

  test("opening a diagram with linked cards and switching its pages writes no draft until the user edits", async ({
    page,
  }) => {
    const rels = await withApi(async (api) => {
      const sapId = await findCard(api, "Application", "SAP S/4HANA");
      const res = await api.get(`/api/v1/relations?card_id=${sapId}`);
      expect(res.ok()).toBeTruthy();
      const rows = ((await res.json()) as Relation[]).filter((r) => r.type === "relAppToBC");
      expect(rows.length, "SAP S/4HANA supports at least two capabilities in the demo").toBeGreaterThanOrEqual(2);
      return rows;
    });
    const xml =
      '<mxfile host="Embed">' +
      linkedPage("e2e-linked-1", "Page-1", "one", rels[0]) +
      linkedPage("e2e-linked-2", "Page-2", "two", rels[1]) +
      "</mxfile>";
    const id = await withApi(async (api) => {
      const res = await api.post("/api/v1/diagrams", {
        // A colour-by view, so opening it recolours the cards too.
        data: { name: `E2E linked cards ${randomUUID()}`, data: { xml, view: { kind: "approval_status" } } },
      });
      expect(res.ok(), `POST /diagrams answered ${res.status()}`).toBeTruthy();
      return ((await res.json()) as { id: string }).id;
    });
    created.push(id);

    await page.clock.install();
    const cardsLoaded = page.waitForResponse((r) => r.url().includes("/api/v1/cards?ids="), { timeout: 30_000 });
    await gotoApp(page, `/diagrams/${id}/edit`);
    const frame = await waitForDrawio(page);
    await cardsLoaded;
    // Past the draft interval twice, untouched: the editor's own display
    // passes (view colours, label rows, logos, overlays, the stale check, the
    // relation-verb self-heal) are not the user's changes.
    await page.clock.runFor(6_500);
    await page.clock.runFor(6_500);
    expect(await readDraft(page, id), "no draft after only opening the diagram").toBeNull();
    expect(await drawioModified(frame), "DrawIO reports no unsaved change after opening").toBe(false);

    // Another page on screen re-runs those passes on it.
    const secondPageCards = page.waitForResponse((r) => r.url().includes("/api/v1/cards?ids="), {
      timeout: 30_000,
    });
    await selectPage(frame, 1);
    await secondPageCards;
    await page.clock.runFor(6_500);
    await page.clock.runFor(6_500);
    expect(await readDraft(page, id), "no draft after only switching pages").toBeNull();
    expect(await drawioModified(frame), "DrawIO reports no unsaved change after a page switch").toBe(false);

    // A real edit is drafted, every page included.
    await addShape(frame, "A real edit");
    await page.clock.runFor(6_500);
    const draft = (await readDraft(page, id))?.xml ?? "";
    expect(draft, "a real edit is drafted").toContain("A real edit");
    expect(pageNames(draft)).toEqual(["Page-1", "Page-2"]);
  });

  test("an ArchiMate draft recovers its inactive page and notation before saving", async ({ page }) => {
    const id = await createTwoPageDiagram("archimate");

    await gotoApp(page, `/diagrams/${id}/edit`);
    const frame = await waitForDrawio(page);
    await selectPage(frame, 1);
    await addShape(frame, "Unsaved page two edit");
    // Make the first page active when the draft interval next saves the file.
    await selectPage(frame, 0);
    await expect.poll(() => readDraft(page, id)).toMatchObject({
      notation: "archimate",
      xml: expect.stringContaining("Unsaved page two edit"),
    });
    const draft = (await readDraft(page, id))?.xml ?? "";
    expect(pageNames(draft), "the draft holds every page").toEqual(["Page-1", "Page-2"]);

    // Simulate another session changing the saved notation without touching the canvas.
    const saved = await storedDrawing(id);
    expect(saved.xml).not.toContain("Unsaved page two edit");
    await withApi(async (api) => {
      await json(await api.patch(`/api/v1/diagrams/${id}`, {
        data: { data: { ...saved, notation: "standard" } },
      }));
    });
    expect((await storedDrawing(id)).notation).toBe("standard");

    const reloaded = await reopen(page, id);
    const restore = page.getByRole("button", { name: t("diagrams:editor.restore.accept"), exact: true });
    await expect(restore).toBeVisible();
    await restore.click();
    await expect(restore).toBeHidden();
    await expect.poll(() => reloaded.evaluate(() => {
      const ui = (window as unknown as {
        __turboUi: { getFileData: (...options: unknown[]) => string };
      }).__turboUi;
      return ui.getFileData(true, null, null, null, true, false, null, null, null, true);
    })).toContain("Unsaved page two edit");
    await expect.poll(() => drawioModified(reloaded)).toBe(true);
    await saveWithShortcut(page, id);

    const stored = await storedDrawing(id);
    expect(stored.notation).toBe("archimate");
    expect(pageNames(stored.xml), "the saved file holds both pages").toEqual(["Page-1", "Page-2"]);
    expect(stored.xml).toContain("On page one");
    expect(stored.xml).toContain("On page two");
    expect(stored.xml).toContain("Unsaved page two edit");
    await expect.poll(() => readDraft(page, id)).toBeNull();
  });
});
