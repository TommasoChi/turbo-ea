/**
 * Exercise the shipped Draw.io stencil registry and the AREA creation and
 * redraw flows. Inspect mxGraph's live state where the canvas has no
 * accessible way to distinguish a stencil from a rectangle fallback.
 */
import { randomUUID } from "node:crypto";
import path from "node:path";

import type { Frame, Page, Response } from "@playwright/test";
// The card-cell builder cannot be imported into Node directly — `lib/color.ts`
// reaches a MUI directory import Node's ESM loader refuses — so the spec bundles
// the real builder with Vite's build API and runs it in the browser, never a
// copy of its output.
import { build, type Rollup } from "vite";

import { E2E_DIR, VIEWER_STORAGE_STATE, expect, gotoApp, readCanvas, test, waitForDrawio } from "./fixtures";
import { captureProfile, profileName } from "./archimate-profile-support";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

test.describe.configure({ mode: "serial" });

interface ElementStyle {
  id: string;
  synced: string;
  pending: string;
}

/** Builds, in the page, the synced and pending style of every element exactly as the card-cell builder writes them. */
const STYLE_PROBE = `
import { buildCardCellData, insertPendingCard } from "@/features/diagrams/drawio-shapes";
import { archimateCellLook } from "@/features/diagrams/notation";
import { ARCHIMATE_ELEMENT_IDS } from "@/features/archimate/drawio4/catalogue";

window.__e2eArchimateStyles = ARCHIMATE_ELEMENT_IDS.map((id) => {
  const archimate = archimateCellLook(id);
  const synced = buildCardCellData({ cardId: "e2e-0000", cardType: "T", name: id, color: "#0f7eb5", archimate, x: 0, y: 0 }).style;
  let pending = "";
  // insertPendingCard is the only public door to the pending style: hand it a
  // stand-in graph that records the style it inserts with.
  const iframe = {
    contentWindow: {
      __turboGraph: {
        getModel: () => ({ beginUpdate() {}, endUpdate() {} }),
        getDefaultParent: () => null,
        insertVertex: (...args) => { pending = args[7]; },
      },
      mxUtils: { createXmlDocument: () => document.implementation.createDocument(null, null, null) },
    },
  };
  insertPendingCard(iframe, { tempId: "pending-e2e", type: "T", name: id, color: "#0f7eb5", archimate, x: 0, y: 0 });
  return { id, synced, pending };
});
`;

async function elementStyles(page: Page): Promise<ElementStyle[]> {
  const root = path.join(E2E_DIR, "..");
  const probeId = "\0e2e-style-probe.js";
  const out = (await build({
    root,
    configFile: false,
    logLevel: "silent",
    resolve: { alias: { "@": path.join(root, "src") } },
    // MUI reads process.env.NODE_ENV, which nothing defines in a page; "development"
    // is what esbuild's unminified browser bundling defined here before.
    define: { "process.env.NODE_ENV": JSON.stringify("development") },
    plugins: [{ name: "e2e-style-probe", resolveId: (id) => (id === probeId ? id : null), load: (id) => (id === probeId ? STYLE_PROBE : null) }],
    build: {
      write: false,
      minify: false,
      copyPublicDir: false,
      rollupOptions: { input: probeId, output: { format: "iife", name: "e2eStyleProbe" } },
    },
  })) as Rollup.RollupOutput;
  const chunk = out.output.find((o): o is Rollup.OutputChunk => o.type === "chunk" && o.isEntry);
  const context = await page.context().browser()!.newContext();
  let styles: ElementStyle[];
  try {
    const probe = await context.newPage();
    await probe.addScriptTag({ content: chunk!.code });
    styles = await probe.evaluate(() => (window as unknown as { __e2eArchimateStyles: ElementStyle[] }).__e2eArchimateStyles);
  } finally {
    await context.close();
  }
  expect(styles.length, "every element in the Draw.io 4.0 catalogue").toBeGreaterThan(50);
  return styles;
}

function sweepXml(styles: ElementStyle[]): string {
  const esc = (v: string) => v.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  const cells = styles
    .flatMap((s, i) => {
      const x = (i % 8) * 230;
      const y = Math.floor(i / 8) * 90;
      return [
        `<mxCell id="s-${s.id}" value="${esc(s.id)}" style="${esc(s.synced)}" vertex="1" parent="1"><mxGeometry x="${x}" y="${y}" width="210" height="60" as="geometry"/></mxCell>`,
        `<mxCell id="p-${s.id}" value="${esc(s.id)}" style="${esc(s.pending)}" vertex="1" parent="1"><mxGeometry x="${x}" y="${900 + y}" width="210" height="60" as="geometry"/></mxCell>`,
      ];
    })
    .join("");
  return `<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>${cells}</root></mxGraphModel>`;
}

/**
 * For each cell: is it drawn by the shape registered under its `shape=` name
 * (not DrawIO's rectangle fallback, which an unknown name silently gets), with
 * more than one drawn primitive (the box plus the element's corner icon)?
 */
async function stencilReport(frame: Frame, cellIds: string[], graphExpr: "__turboGraph" | "__e2eLightbox") {
  return frame.evaluate(
    ({ ids, key }) => {
      type Shape = { constructor: unknown; node?: Element };
      type Graph = {
        getModel: () => { getCell: (id: string) => unknown };
        view: { getState: (c: unknown) => { shape?: Shape } | null };
        getCellStyle: (c: unknown) => { shape?: string };
        refresh: () => void;
      };
      const w = window as unknown as Record<string, unknown> & {
        mxCellRenderer: { defaultShapes: Record<string, unknown> };
        mxRectangleShape: unknown;
      };
      const graph = w[key] as Graph;
      graph.refresh();
      return ids.map((id) => {
        const cell = graph.getModel().getCell(id);
        if (!cell) return { id, ok: false, why: "missing" };
        const name = graph.getCellStyle(cell).shape ?? "";
        const shape = graph.view.getState(cell)?.shape;
        const registered = w.mxCellRenderer.defaultShapes[name];
        const prims = shape?.node?.querySelectorAll("path,rect,ellipse,polygon,polyline,line").length ?? 0;
        const ok =
          name.startsWith("mxgraph.archimate4.") &&
          !!registered &&
          shape?.constructor === registered &&
          shape?.constructor !== w.mxRectangleShape &&
          prims > 1;
        return { id, ok, why: ok ? "" : `${name}: registered=${!!registered} prims=${prims}` };
      });
    },
    { ids: cellIds, key: graphExpr },
  );
}

/** The lightbox viewer's frame with its graph on `window.__e2eLightbox`. */
async function lightboxFrame(page: Page, title = t("diagrams:viewer.title")): Promise<Frame> {
  const locator = page.locator(`iframe[title="${title}"]`);
  await expect(locator).toBeVisible({ timeout: 60_000 });
  const frame = await (await locator.elementHandle())?.contentFrame();
  if (!frame) throw new Error("the viewer iframe has no content frame");
  await frame.locator(".geDiagramContainer").waitFor({ state: "visible", timeout: 60_000 });
  await expect
    .poll(
      () =>
        frame.evaluate(
          () =>
            new Promise<boolean>((resolve) => {
              const w = window as unknown as {
                Draw?: { loadPlugin: (cb: (ui: { editor: { graph: unknown } }) => void) => void };
                __e2eLightbox?: unknown;
              };
              if (w.__e2eLightbox) return resolve(true);
              if (!w.Draw?.loadPlugin) return resolve(false);
              w.Draw.loadPlugin((ui) => {
                w.__e2eLightbox = ui.editor.graph;
                resolve(true);
              });
            }),
        ),
      { timeout: 60_000 },
    )
    .toBe(true);
  return frame;
}


interface StoredDiagram {
  id: string;
  kind: string;
  archimate_version?: string | null;
  data: { notation?: string; xml?: string };
}

const diagramUrl = (id: string) => "/api/v1/diagrams/" + id;

function awaitDiagramWrite(page: Page, method: "POST" | "PATCH", id?: string) {
  return page.waitForResponse((response) =>
    new URL(response.url()).pathname === (id ? diagramUrl(id) : "/api/v1/diagrams") &&
    response.request().method() === method
  );
}

async function createdId(response: Response): Promise<string> {
  expect(response.ok(), await response.text()).toBeTruthy();
  return ((await response.json()) as { id: string }).id;
}

async function editorAction(frame: Frame, action: "save" | "undo") {
  await frame.evaluate((name) => {
    type UI = { actions: { get: (name: string) => { funct: () => void } } };
    (window as unknown as { __turboUi: UI }).__turboUi.actions.get(name).funct();
  }, action);
}

async function openNotationAction(page: Page, action: string, title: string) {
  await page.getByRole("button", { name: t("diagrams:editor.toolbar.moreActions"), exact: true }).click();
  await page.getByRole("menuitem", { name: profileName(t("diagrams:editor.notation." + action)) }).click();
  const dialog = page.getByRole("dialog").filter({ has: page.getByText(t("diagrams:editor.notation." + title), { exact: true }) });
  await expect(dialog).toBeVisible();
  return dialog;
}

function readCell(frame: Frame, cellId: string) {
  return frame.evaluate((id) => {
    type Cell = { style: string; value: Element | string };
    type Graph = { getModel: () => { getCell: (id: string) => Cell | undefined } };
    const cell = (window as unknown as { __turboGraph: Graph }).__turboGraph.getModel().getCell(id);
    return cell && {
      style: cell.style,
      attributes: typeof cell.value === "string" ? {} : Object.fromEntries(
        Array.from(cell.value.attributes, ({ name, value }) => [name, value]),
      ),
    };
  }, cellId);
}

test.beforeEach(({ page }) => {
  requireDisposableStack();
  page.on("dialog", (dialog) => {
    if (dialog.type() === "beforeunload") void dialog.accept().catch(() => {});
  });
});

test("draws every 4.0 stencil in the editor, viewer and signed-out public embed", async ({ browser, page, request }) => {
  test.setTimeout(150_000);
  await gotoApp(page, "/diagrams");
  const styles = await elementStyles(page);
  const ids = styles.flatMap(({ id }) => ["s-" + id, "p-" + id]);
  const name = "E2E ArchiMate stencil sweep " + randomUUID();
  const { id } = await json<StoredDiagram>(await request.post("/api/v1/diagrams", {
    data: { name, data: { xml: sweepXml(styles), notation: "archimate" } },
  }));
  try {
    await gotoApp(page, "/diagrams/" + id + "/edit");
    const editor = await waitForDrawio(page);
    expect(new URL(editor.url()).searchParams.get("libs")?.split(";")).toContain("archimate4");
    await expect.poll(async () => (await stencilReport(editor, ids, "__turboGraph")).filter((r) => !r.ok)).toEqual([]);

    await gotoApp(page, "/diagrams/" + id);
    const viewer = await lightboxFrame(page);
    await expect.poll(async () => (await stencilReport(viewer, ids, "__e2eLightbox")).filter((r) => !r.ok)).toEqual([]);

    const { public_slug: slug } = await json<{ public_slug: string }>(
      await request.post(diagramUrl(id) + "/publish", { data: { access_mode: "public" } }),
    );
    const context = await browser.newContext({ baseURL: new URL(page.url()).origin });
    try {
      const publicPage = await context.newPage();
      await gotoApp(publicPage, "/embed/diagram/" + slug);
      const frame = await lightboxFrame(publicPage, name);
      await expect.poll(async () => (await stencilReport(frame, ids, "__e2eLightbox")).filter((r) => !r.ok)).toEqual([]);
      await expect(publicPage.getByRole("button", { name: t("diagrams:editor.toolbar.moreActions") })).toHaveCount(0);
    } finally {
      await context.close();
    }
  } finally {
    expect((await request.delete(diagramUrl(id))).ok()).toBeTruthy();
  }
});

test("New Diagram defaults to Standard and creates one Draw.io 4.0 diagram", async ({ page, request }, info) => {
  await gotoApp(page, "/diagrams");
  await page.getByRole("button", { name: profileName(t("diagrams:gallery.newDiagram")) }).click();
  const dialog = page.getByRole("dialog");
  const notation = dialog.getByRole("combobox", { name: t("diagrams:gallery.notation.label") });
  await expect(notation).toHaveText(t("diagrams:gallery.notation.standard"));
  const name = "E2E Draw.io 4.0 " + randomUUID();
  const nameInput = dialog.getByRole("textbox", { name: t("common:labels.name"), exact: true });
  await nameInput.fill(name);
  await notation.click();
  const options = page.getByRole("listbox").getByRole("option");
  await expect(options).toHaveText([t("diagrams:gallery.notation.standard"), t("diagrams:gallery.notation.archimate")]);
  await page.getByRole("option", { name: t("diagrams:gallery.notation.archimate"), exact: true }).click();
  await expect(nameInput).toHaveValue(name);
  await captureProfile(page, info, "drawio-create-4-0", notation);

  const created: string[] = [];
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname === "/api/v1/diagrams") created.push(req.url());
  });
  const result = awaitDiagramWrite(page, "POST");
  await dialog.getByRole("button", { name: t("common:actions.create"), exact: true }).click();
  const id = await createdId(await result);
  try {
    const diagram = await json<StoredDiagram>(await request.get(diagramUrl(id)));
    expect(diagram.kind).toBe("drawio");
    expect(diagram.archimate_version ?? null).toBeNull();
    expect(diagram.data.notation).toBe("archimate");
    await page.waitForURL(new RegExp("/diagrams/" + diagram.id + "/edit$"));
    expect(new URL((await waitForDrawio(page)).url()).searchParams.get("libs")?.split(";")).toContain("archimate4");
    expect(created).toHaveLength(1);
    await captureProfile(page, info, "drawio-created-4-0-editor", page.getByTitle(t("diagrams:editor.title"), { exact: true }));
  } finally {
    expect((await request.delete(diagramUrl(id))).ok()).toBeTruthy();
  }
});

test("redraw preserves a pending subtype and Undo restores the notation saved with its appearance", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const type = "E2eNotation" + randomUUID().slice(0, 8);
  const typeUrl = "/api/v1/metamodel/types/" + type;
  const subtype = { key: "hardware", label: "Synthetic hardware", archimate_element: "device" };
  await json(await request.post("/api/v1/metamodel/types", {
    data: { key: type, label: type, archimate_element: "artifact", subtypes: [subtype] },
  }));
  let diagram: StoredDiagram | undefined;
  try {
    const attrs = 'cardId="pending-e2e-device" cardType="' + type +
      '" cardSubtype="hardware" pending="1" cardDescription="Synthetic pending description"';
    const xml = '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>' +
      '<object id="device" label="Synthetic pending device" ' + attrs +
      '><mxCell vertex="1" parent="1" style="rounded=1;dashed=1;"><mxGeometry x="40" y="40" width="210" height="60" as="geometry"/></mxCell></object>' +
      '<mxCell id="freeform" value="Synthetic note" vertex="1" parent="1" style="shape=ellipse;"><mxGeometry x="360" y="40" width="150" height="60" as="geometry"/></mxCell>' +
      '</root></mxGraphModel>';
    diagram = await json<StoredDiagram>(await request.post("/api/v1/diagrams", {
      data: { name: "E2E redraw " + type, data: { xml } },
    }));
    const id = diagram.id;
    await gotoApp(page, "/diagrams/" + id + "/edit");
    let frame = await waitForDrawio(page);
    const cell = () => readCell(frame, "device");
    await expect.poll(cell).toBeDefined();
    const before = await cell();
    const freeform = await readCell(frame, "freeform");
    const writes: string[] = [];
    page.on("request", (req) => {
      const path = new URL(req.url()).pathname;
      if (["POST", "PUT", "PATCH", "DELETE"].includes(req.method()) &&
          /^\/api\/v1\/(cards|relations)(\/|$)/.test(path))
        writes.push(path);
    });

    const cancelled = await openNotationAction(page, "applyArchimate", "confirmArchimateTitle");
    await cancelled.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
    await expect(cancelled).toBeHidden();
    expect(await cell()).toEqual(before);

    const change = await openNotationAction(page, "applyArchimate", "confirmArchimateTitle");
    await captureProfile(page, info, "drawio-notation-confirm", change);
    await change.getByRole("button", { name: t("diagrams:editor.notation.confirm"), exact: true }).click();
    await expect.poll(async () => (await cell())?.style).toContain("appType=device;");
    expect((await cell())?.attributes).toMatchObject({
      cardId: "pending-e2e-device", cardSubtype: "hardware", pending: "1",
      cardDescription: "Synthetic pending description",
    });
    expect(await readCell(frame, "freeform")).toEqual(freeform);
    const saved = awaitDiagramWrite(page, "PATCH", id);
    await editorAction(frame, "save");
    expect((await saved).ok()).toBeTruthy();
    expect((await json<StoredDiagram>(await request.get(diagramUrl(id)))).data.notation).toBe("archimate");

    await json(await request.patch(typeUrl, {
      data: { subtypes: [{ ...subtype, archimate_element: "node" }] },
    }));
    await page.reload({ waitUntil: "domcontentloaded" });
    frame = await waitForDrawio(page);
    await expect.poll(async () => (await cell())?.style).toContain("appType=device;");

    const update = await openNotationAction(page, "updateArchimate", "confirmUpdateTitle");
    await update.getByRole("button", { name: t("diagrams:editor.notation.confirmUpdate"), exact: true }).click();
    await expect.poll(async () => (await cell())?.style).toContain("appType=node;");

    const standard = await openNotationAction(page, "applyStandard", "confirmStandardTitle");
    await standard.getByRole("button", { name: t("diagrams:editor.notation.confirm"), exact: true }).click();
    await expect.poll(async () => (await cell())?.style).not.toContain("mxgraph.archimate4.");
    await editorAction(frame, "undo");
    await expect.poll(async () => (await cell())?.style).toContain("appType=node;");
    const undoSaved = awaitDiagramWrite(page, "PATCH", id);
    await editorAction(frame, "save");
    expect((await undoSaved).ok()).toBeTruthy();
    expect((await json<StoredDiagram>(await request.get(diagramUrl(id)))).data.notation).toBe("archimate");
    expect(await readCell(frame, "freeform")).toEqual(freeform);
    expect(writes).toEqual([]);

    await page.reload({ waitUntil: "domcontentloaded" });
    frame = await waitForDrawio(page);
    await expect.poll(async () => (await cell())?.style).toContain("appType=node;");
  } finally {
    if (diagram) expect((await request.delete(diagramUrl(diagram.id))).ok()).toBeTruthy();
    expect((await request.delete(typeUrl)).ok()).toBeTruthy();
  }
});

test("a viewer cannot create a diagram or open the Draw.io editor", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, storageState: VIEWER_STORAGE_STATE });
  try {
    const rows = await json<{ id: string; name: string }[]>(await context.request.get("/api/v1/diagrams"));
    expect(rows.length).toBeGreaterThan(0);
    const viewer = await context.newPage();
    await gotoApp(viewer, "/diagrams");
    await expect(viewer.getByPlaceholder(t("diagrams:gallery.search.placeholder"))).toBeVisible();
    await expect(viewer.getByRole("button", { name: profileName(t("diagrams:gallery.newDiagram")) })).toHaveCount(0);
    await gotoApp(viewer, "/diagrams/" + rows[0].id + "/edit");
    await expect(viewer.getByRole("heading", { name: t("common:accessDenied.title") })).toBeVisible();
    await expect(viewer.getByRole("button", { name: t("diagrams:editor.toolbar.moreActions") })).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test("Dependencies requires a destination in 3.2 and exports real 4.0 stencils and relationship records", async ({
  page, demo, request,
}, info) => {
  test.setTimeout(120_000);
  const settings = "/api/v1/settings/archimate-enabled";
  const { enabled } = await json<{ enabled: boolean }>(await request.get(settings));
  if (!enabled) await json(await request.patch(settings, { data: { enabled: true } }));
  let id: string | undefined;
  try {
    await gotoApp(page, "/reports/dependencies?center=" + demo.sapId);
    await expect(page.getByTestId("rf__node-" + demo.sapId)).toBeVisible();
    await page.getByRole("button", { name: t("reports:dependency.viewSettings") }).click();
    const group = page.getByRole("group", { name: t("reports:dependency.notation") });
    const native = group.getByRole("button", { name: t("reports:dependency.viewArchimate32"), exact: true });
    await native.click();
    await expect(native).toHaveAttribute("aria-pressed", "true");
    await page.keyboard.press("Escape");
    await expect(group).toBeHidden();

    await page.getByRole("button", { name: t("reports:dependency.createDiagram"), exact: true }).click();
    const form = page.getByRole("dialog").filter({
      has: page.getByText(t("reports:dependency.createDiagramTitle"), { exact: true }),
    });
    const notation = form.getByRole("combobox", { name: t("reports:dependency.notation") });
    const submit = form.getByRole("button", { name: t("reports:dependency.createDiagramSubmit"), exact: true });
    await expect(submit).toBeDisabled();
    const name = "E2E dependency 4.0 " + randomUUID();
    const nameInput = form.getByRole("textbox", { name: t("reports:dependency.createDiagramNameLabel"), exact: true });
    await nameInput.fill(name);
    await expect(submit).toBeDisabled();
    await notation.click();
    await expect(page.getByRole("listbox").getByRole("option")).toHaveText([
      t("reports:dependency.createDiagramStandard"), t("reports:dependency.createDiagramArchimate"),
    ]);
    await page.getByRole("option", { name: t("reports:dependency.createDiagramArchimate"), exact: true }).click();
    await expect(nameInput).toHaveValue(name);
    await expect(submit).toBeEnabled();
    await captureProfile(page, info, "dependency-create-4-0", notation);

    const result = awaitDiagramWrite(page, "POST");
    await submit.click();
    id = await createdId(await result);
    await page.waitForURL(new RegExp("/diagrams/" + id + "/edit$"));
    const frame = await waitForDrawio(page);
    const persisted = await json<StoredDiagram>(await request.get(diagramUrl(id)));
    expect(persisted.kind).toBe("drawio");
    expect(persisted.archimate_version ?? null).toBeNull();
    expect(persisted.data.notation).toBe("archimate");
    expect(new URL(frame.url()).searchParams.get("libs")?.split(";")).toContain("archimate4");
    await expect.poll(async () => (await readCanvas(frame)).cards.length).toBeGreaterThan(0);

    const canvas = await readCanvas(frame);
    const stencils: string[] = [];
    for (const card of canvas.cards) {
      if ((await readCell(frame, card.cellId))?.style.includes("shape=mxgraph.archimate4.")) stencils.push(card.cellId);
    }
    expect(stencils.length).toBeGreaterThan(0);
    await expect.poll(async () => (await stencilReport(frame, stencils, "__turboGraph")).filter((r) => !r.ok)).toEqual([]);

    const mapped = [];
    for (const edge of canvas.edges) {
      if (!edge.relationId) continue;
      const style = (await readCell(frame, edge.cellId))?.style ?? "";
      if (/(^|;)turboArchimate=[a-z-]+/.test(style)) mapped.push(style);
    }
    expect(mapped.length).toBeGreaterThan(0);
    for (const style of mapped) expect(style).toContain("noLabel=1");
  } finally {
    if (id) expect((await request.delete(diagramUrl(id))).ok()).toBeTruthy();
    if (!enabled) await json(await request.patch(settings, { data: { enabled: false } }));
  }
});

test("grouped Dependencies disables Studio and warns before exporting count connectors", async ({ page, demo, request }, info) => {
  test.setTimeout(120_000);
  const settings = "/api/v1/settings/archimate-enabled";
  const { enabled } = await json<{ enabled: boolean }>(await request.get(settings));
  if (!enabled) await json(await request.patch(settings, { data: { enabled: true } }));
  let id: string | undefined;
  try {
    await gotoApp(page, "/reports/dependencies?center=" + demo.sapId);
    await expect(page.getByTestId("rf__node-" + demo.sapId)).toBeVisible();
    const studio = page.getByRole("button", { name: t("reports:dependency.nativeCreate.action"), exact: true });
    await expect(studio).toBeEnabled();
    await page.getByRole("button", { name: t("reports:dependency.viewSettings") }).click();
    const group = page.getByRole("group", { name: t("reports:dependency.aggregateBy") });
    const layer = group.getByRole("button", { name: t("reports:dependency.aggregateBy_layer"), exact: true });
    await layer.click();
    await expect(layer).toHaveAttribute("aria-pressed", "true");
    await page.keyboard.press("Escape");
    await expect(group).toBeHidden();
    await expect(studio).toBeDisabled();

    await page.getByRole("button", { name: t("reports:dependency.createDiagram"), exact: true }).click();
    const warning = page.getByRole("dialog").filter({
      has: page.getByText(t("reports:dependency.createDiagramAggregatedTitle"), { exact: true }),
    });
    await expect(warning.getByText(t("reports:dependency.createDiagramAggregatedConnectors"), { exact: true })).toBeVisible();
    const nameInput = page.getByRole("textbox", { name: t("reports:dependency.createDiagramNameLabel"), exact: true });
    await expect(nameInput).toBeHidden();
    await captureProfile(page, info, "dependency-grouped-warning", warning);
    await warning.getByRole("button", { name: t("reports:dependency.createDiagramAggregatedContinue"), exact: true }).click();
    await expect(nameInput).toBeVisible();
    await expect(page.getByRole("combobox", { name: t("reports:dependency.notation") }))
      .toHaveText(t("reports:dependency.createDiagramStandard"));
    await nameInput.fill("E2E grouped dependencies " + randomUUID());
    const result = awaitDiagramWrite(page, "POST");
    await page.getByRole("button", { name: t("reports:dependency.createDiagramSubmit"), exact: true }).click();
    id = await createdId(await result);
    const persisted = await json<StoredDiagram>(await request.get(diagramUrl(id)));
    expect(persisted.data.notation).toBe("standard");
    const mergeEdges = await page.evaluate((xml) => {
      const doc = new DOMParser().parseFromString(xml, "text/xml");
      return Array.from(doc.querySelectorAll('mxCell[edge="1"][id^="connector-"]'), (cell) => ({
        countLabel: cell.getAttribute("value") ?? "",
        hasRelation: Boolean(cell.closest("[relationId],[relationType]")),
      }));
    }, persisted.data.xml ?? "");
    expect(mergeEdges.length).toBeGreaterThan(0);
    for (const edge of mergeEdges) {
      expect(edge.countLabel).toMatch(/(?:^| · )[1-9]\d*$/);
      expect(edge.hasRelation).toBe(false);
    }
  } finally {
    if (id) expect((await request.delete(diagramUrl(id))).ok()).toBeTruthy();
    if (!enabled) await json(await request.patch(settings, { data: { enabled: false } }));
  }
});
