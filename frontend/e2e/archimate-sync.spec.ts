import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page } from "@playwright/test";
import type { ArchimateLdvScope, ArchimateSyncPreviewResponse } from "../src/types";
import {
  BASE_URL,
  expect,
  gotoApp,
  STORAGE_STATE,
  test,
  VIEWER,
  VIEWER_STORAGE_STATE,
} from "./fixtures";
import { t } from "./i18n";
import {
  createReviewedDependency,
  exchangeContents,
  exportExchange,
  nativeDependencyGraph,
} from "./native-dependency-support";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

const exact = (name: string) => ({ name, exact: true });
const properties = (page: Page) =>
  page.getByRole("complementary", exact(t("archimate:panel.title")));
const review = (page: Page) => page.getByRole("complementary", exact(t("archimate:sync.title")));
const button = (page: Page, key: string) => page.getByRole("button", exact(t(key)));
const endpoint = (id: string) => `/api/v1/diagrams/${id}`;

async function archiveRole(request: APIRequestContext, key: string, created: boolean) {
  if (created) await json(await request.post(`/api/v1/roles/${key}/archive`));
}

// diagram-js exposes the canvas through SVG rather than HTML form roles. Use its stable
// occurrence IDs only for geometry/paint checks and gestures; all host controls use roles.
const occurrence = (page: Page, id: string) => page.locator(`[data-element-id="${id}"]`).first();
const relationshipName = (page: Page) =>
  page.locator("[data-relationship-name]").filter({ hasText: "E2E inverse" });

async function saved(page: Page) {
  await expect(
    page.getByRole("status").filter({ hasText: new RegExp(`^${t("archimate:status.saved")}$`) }),
  ).toBeVisible();
}

async function colour(page: Page, key: string, value: string) {
  await properties(page)
    .getByLabel(t(`archimate:format.${key}`), { exact: true })
    .fill(value);
}

async function detail(request: APIRequestContext, id: string) {
  return json<{ data: { xml: string; thumbnail?: string }; content_digest: string }>(
    await request.get(endpoint(id)),
  );
}

async function openReview(page: Page) {
  // The shared Sync button owns the accessible label in the diagrams namespace.
  const preview = page.waitForResponse(
    (response) =>
      response.url().endsWith("/sync/preview") && response.request().method() === "POST",
  );
  await button(page, "diagrams:editor.toolbar.sync").click();
  const result = await json<ArchimateSyncPreviewResponse>(await preview);
  await expect(review(page)).toBeVisible();
  await expect(review(page).getByRole("progressbar")).toHaveCount(0);
  return result;
}

async function selectOperation(page: Page, action: string, candidate?: string) {
  const updated = page.waitForResponse(
    (response) =>
      response.url().endsWith("/sync/preview") && response.request().method() === "POST",
  );
  if (candidate) {
    await chooseCandidate(page, candidate);
  } else {
    await review(page)
      .getByRole("checkbox", exact(t(`archimate:sync.actions.${action}`)))
      .check();
  }
  await json(await updated);
  await expect(review(page).getByRole("progressbar")).toHaveCount(0);
}

async function chooseCandidate(page: Page, candidate: string) {
  const pickers = review(page).getByRole("combobox", exact(t("archimate:sync.relationType")));
  for (const picker of await pickers.all()) {
    await picker.click();
    const option = page.getByRole("option").filter({ hasText: candidate });
    if (await option.count()) {
      await option.click();
      return;
    }
    await page.keyboard.press("Escape");
  }
  throw new Error(`No reviewed inventory candidate: ${candidate}`);
}

async function expectMappingsPending(page: Page) {
  const mappings = review(page).getByRole(
    "checkbox",
    exact(t("archimate:sync.actions.remap_element")),
  );
  expect(await mappings.count()).toBeGreaterThan(0);
  for (const checkbox of await mappings.all()) await expect(checkbox).not.toBeChecked();
}

async function selectMapping(page: Page, preview: ArchimateSyncPreviewResponse, subjectId: string) {
  const index = preview.operations
    .filter((operation) => operation.action === "remap_element")
    .findIndex((operation) => operation.subject_id === subjectId);
  expect(index).toBeGreaterThanOrEqual(0);
  const updated = page.waitForResponse(
    (response) =>
      response.url().endsWith("/sync/preview") && response.request().method() === "POST",
  );
  await review(page)
    .getByRole("checkbox", exact(t("archimate:sync.actions.remap_element")))
    .nth(index)
    .check();
  await json(await updated);
  await expect(review(page).getByRole("progressbar")).toHaveCount(0);
}

async function confirm(page: Page) {
  await review(page)
    .getByRole("button", exact(t("archimate:sync.summary")))
    .click();
  const dialog = page.getByRole("dialog", exact(t("archimate:sync.confirmTitle")));
  await expect(dialog.getByText(t("archimate:sync.undoWarning"))).toBeVisible();
  const applied = page.waitForResponse(
    (response) => response.url().endsWith("/sync/apply") && response.request().method() === "POST",
  );
  await dialog.getByRole("button", exact(t("common:actions.confirm"))).click();
  return applied;
}

async function drag(page: Page, target: Locator, dx: number, dy: number) {
  const box = (await target.boundingBox())!;
  expect(box).toBeTruthy();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + dx, box.y + box.height / 2 + dy, { steps: 12 });
  await page.mouse.up();
}

async function appearance(page: Page, xml: string) {
  return page.evaluate((source) => {
    const doc = new DOMParser().parseFromString(source, "application/xml");
    const property = [...doc.getElementsByTagNameNS("*", "property")].find(
      (p) => p.getAttribute("propertyDefinitionRef") === "propid-turboea-viewAppearance",
    );
    return JSON.parse(property?.textContent ?? "{}") as {
      v: number;
      views: Record<
        string,
        { connections?: Record<string, { dx?: number; dy?: number; orientation?: string }> }
      >;
    };
  }, xml);
}

/** Read bend order and each relationship's own linkage without the product's Exchange parser. */
async function nativeConnections(page: Page, xml: string) {
  return page.evaluate((source) => {
    const doc = new DOMParser().parseFromString(source, "application/xml");
    const connections = [...doc.getElementsByTagNameNS("*", "connection")].map((connection) => ({
      id: connection.getAttribute("identifier"),
      relationship: connection.getAttribute("relationshipRef"),
      bends: [...connection.children]
        .filter((child) => child.localName === "bendpoint")
        .map((point) => ({
          x: Number(point.getAttribute("x")),
          y: Number(point.getAttribute("y")),
        })),
    }));
    const links = Object.fromEntries(
      [...doc.getElementsByTagNameNS("*", "relationship")].map((relationship) => {
        const property = (ref: string) =>
          [...relationship.getElementsByTagNameNS("*", "property")]
            .find((entry) => entry.getAttribute("propertyDefinitionRef") === ref)
            ?.textContent?.trim() ?? null;
        return [
          relationship.getAttribute("identifier"),
          {
            relationId: property("propid-turboea-relationId"),
            relationType: property("propid-turboea-relationType"),
            intent: property("propid-turboea-syncIntent"),
          },
        ];
      }),
    );
    return { connections, links };
  }, xml);
}

async function alignText(page: Page, hardware: Locator) {
  for (const horizontal of ["left", "center", "right"]) {
    const baselines: number[] = [];
    for (const vertical of ["top", "middle", "bottom"]) {
      await properties(page)
        .getByRole("group", exact(t("archimate:format.horizontalAlign")))
        .getByRole("button", exact(t(`archimate:format.${horizontal}`)))
        .click();
      const verticalChoice = properties(page)
        .getByRole("group", exact(t("archimate:format.verticalAlign")))
        .getByRole("button", exact(t(`archimate:format.${vertical}`)));
      await verticalChoice.click();
      await expect(verticalChoice).toHaveAttribute("aria-pressed", "true");
      const text = hardware.locator(".archimate-name");
      await expect(text).toHaveCSS(
        "text-anchor",
        ({ left: "start", center: "middle", right: "end" } as Record<string, string>)[horizontal],
      );
      await expect(text).toHaveCSS("font-family", "Georgia, sans-serif");
      await expect(text).toHaveCSS("font-size", "28px");
      await expect(text).toHaveCSS("fill", "rgb(100, 49, 154)");
      baselines.push(Number(await text.getAttribute("y")));
    }
    expect(baselines[1]).toBeGreaterThanOrEqual(baselines[0]);
    expect(baselines[2]).toBeGreaterThan(baselines[0]);
    expect(baselines[2]).toBeGreaterThanOrEqual(baselines[1]);
  }
}

test.beforeEach(async ({ page }) => {
  requireDisposableStack();
  await page.setViewportSize({ width: 1600, height: 1000 });
  page.on("dialog", (dialog) => dialog.accept());
});

test("native snapshot links a match and an inverse subset, preserving all five formatting comparisons", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  const enabled = await json<{ enabled: boolean }>(
    await request.get("/api/v1/settings/archimate-enabled"),
  );
  let preparedGraph: Awaited<ReturnType<typeof nativeDependencyGraph>> | undefined;
  const inverseKey = `e2eInverse${randomUUID().slice(0, 8)}`;
  let createdType = false;
  try {
    await json(
      await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }),
    );
    const graph = await nativeDependencyGraph(request);
    preparedGraph = graph;
    await gotoApp(page, `/reports/dependencies?center=${graph.hardwareId}`);
    const snapshot = await createReviewedDependency(
      page,
      request,
      graph,
      `E2E Sync ${randomUUID().slice(0, 8)}`,
    );
    const hardwareElement = snapshot.contents.elements.find((e) => e.cardId === graph.hardwareId)!;
    const softwareElement = snapshot.contents.elements.find((e) => e.cardId === graph.softwareId)!;
    const hardwareNode = snapshot.contents.nodes.find((n) => n.elementRef === hardwareElement.id)!;
    const softwareNode = snapshot.contents.nodes.find((n) => n.elementRef === softwareElement.id)!;
    const initialInventory = await json<
      { id: string; type: string; source_id: string; target_id: string }[]
    >(await request.get(`/api/v1/relations?card_id=${graph.hardwareId}`));
    const reused = initialInventory.find((row) => row.type.startsWith("e2eNativemapped"))!;
    expect(reused).toBeTruthy();
    let applyCount = 0;
    page.on("request", (req) => {
      if (req.url().endsWith("/sync/apply")) applyCount++;
    });
    await openReview(page);
    await expect(
      review(page).getByRole("checkbox", exact(t("archimate:sync.actions.link_existing"))),
    ).not.toBeChecked();
    await expect(
      review(page).getByRole("button", exact(t("archimate:sync.summary"))),
    ).toBeDisabled();
    await review(page)
      .getByRole("button", exact(t("common:actions.cancel")))
      .click();
    await expect(review(page)).toHaveCount(0);

    await json(
      await request.post("/api/v1/metamodel/relation-types", {
        data: {
          key: inverseKey,
          label: inverseKey,
          source_type_key: "ITComponent",
          target_type_key: "ITComponent",
          archimate_type: "Serving",
          archimate_reversed: true,
        },
      }),
    );
    createdType = true;
    await page.reload({ waitUntil: "domcontentloaded" });
    const hardware = occurrence(page, hardwareNode.identifier);
    const software = occurrence(page, softwareNode.identifier);
    await expect(hardware).toBeVisible();
    await hardware.click();
    await page
      .getByLabel(
        t("archimate:context.connect", { relationship: t("archimate:relationships.Serving") }),
        { exact: true },
      )
      .click();
    await software.click();
    const name = properties(page).getByRole("textbox", exact(t("archimate:panel.name")));
    await name.fill("E2E inverse");
    await name.press("Enter");
    await expect(relationshipName(page)).toBeVisible();
    const connectionId = (await relationshipName(page).getAttribute("data-relationship-name"))!;
    const connection = occurrence(page, connectionId);
    const line = connection.locator(".archimate-line");

    // 1. Border only: keep the fill, glyph, label and geometry.
    await hardware.click();
    const body = hardware.locator(".archimate-body");
    let fill = "";
    await expect
      .poll(async () => {
        fill = await body.evaluate((element) => getComputedStyle(element).fill);
        return fill;
      })
      .toMatch(/^rgb\(/);
    const glyph = await hardware.locator(".archimate-glyph").innerHTML();
    await colour(page, "borderColor", "#b42358");
    await expect(body).toHaveCSS("stroke", "rgb(180, 35, 88)");
    await expect(body).toHaveCSS("fill", fill);
    expect(await hardware.locator(".archimate-glyph").innerHTML()).toBe(glyph);

    // 2. Connector paint includes the arrow and preserves route and endpoints.
    await relationshipName(page).click({ timeout: 15_000 });
    const route = await line.getAttribute("d");
    await colour(page, "lineColor", "#7741c3");
    await expect(line).toHaveCSS("stroke", "rgb(119, 65, 195)");
    await expect(line).toHaveAttribute("d", route!);
    const marker = (await line.evaluate((element) => getComputedStyle(element).markerEnd)).match(
      /#([^)"]*)/,
    )![1];
    await expect(page.locator(`[id="${marker}"] path`)).toHaveCSS("stroke", "rgb(119, 65, 195)");

    // 3. Text appearance and all nine alignment combinations.
    await hardware.click();
    await properties(page)
      .getByRole("combobox", { name: new RegExp(`^${t("archimate:format.font")}`) })
      .click();
    await page.getByRole("option", exact("Georgia")).click();
    await properties(page)
      .getByRole("spinbutton", exact(t("archimate:format.size")))
      .fill("28");
    await properties(page)
      .getByRole("spinbutton", exact(t("archimate:format.size")))
      .press("Enter");
    await colour(page, "textColor", "#64319a");
    await alignText(page, hardware);

    // 4. Move only the horizontal name while zoomed.
    const zoomTransform = await page
      .locator(".viewport")
      .evaluate((element) => getComputedStyle(element).transform);
    await button(page, "archimate:toolbar.zoomOut").click();
    await expect(page.locator(".viewport")).not.toHaveCSS("transform", zoomTransform);
    await relationshipName(page).click({ timeout: 15_000 });
    const beforeDrag = await line.getAttribute("d");
    const originalPosition = (await relationshipName(page).boundingBox())!;
    await drag(page, relationshipName(page), 80, -35);
    await expect
      .poll(async () => (await relationshipName(page).boundingBox())!.x - originalPosition.x)
      .toBeGreaterThan(60);
    await expect(relationshipName(page)).toHaveAttribute("transform", /^rotate\(0 /);
    await expect(line).toHaveAttribute("d", beforeDrag!);

    // 5. Vertical from the panel is the checked choice in the context menu.
    await properties(page)
      .getByRole("button", exact(t("archimate:format.vertical")))
      .click();
    await relationshipName(page).click({
      timeout: 15_000,
      button: "right",
    });
    await expect(
      page.getByRole("menuitemradio", exact(t("archimate:format.vertical"))),
    ).toHaveAttribute("aria-checked", "true");
    const persisted = page.waitForResponse(
      (response) =>
        response.url().endsWith(endpoint(snapshot.id)) && response.request().method() === "PATCH",
    );
    await page.getByRole("menuitemradio", exact(t("diagrams:routing.orthogonal"))).click();
    await expect(line).not.toHaveAttribute("d", beforeDrag!);
    await json(await persisted);
    await saved(page);
    const styledXml = (await detail(request, snapshot.id)).data.xml;
    const styled = await exchangeContents(page, styledXml);
    const styledConnections = await nativeConnections(page, styledXml);
    expect(
      styledConnections.connections.find((entry) => entry.id === connectionId)!.bends.length,
    ).toBeGreaterThan(0);
    const movedAppearance = await appearance(page, styledXml);
    expect(movedAppearance.v).toBe(1);
    const nameStyle = Object.values(movedAppearance.views).find(
      (view) => view.connections?.[connectionId],
    )!.connections![connectionId];
    expect(nameStyle).toMatchObject({
      orientation: "vertical",
      dx: expect.any(Number),
      dy: expect.any(Number),
    });
    expect(nameStyle.dx).toBeGreaterThan(0);
    expect(nameStyle.dy).toBeLessThan(0);
    const nativeRelation = styled.relationships.find(
      (r) => r.identifier !== snapshot.contents.relationships[0].identifier,
    )!;
    expect(nativeRelation).toMatchObject({
      "xsi:type": "Serving",
      source: hardwareElement.id,
      target: softwareElement.id,
    });

    await graph.changeHardwareDefault();
    await json(
      await request.patch(`/api/v1/cards/${graph.hardwareId}`, {
        data: { name: `${graph.hardwareName} updated` },
      }),
    );
    const changedDefault = await openReview(page);
    expect(
      changedDefault.operations.find(
        (operation) =>
          operation.subject_id === hardwareElement.id && operation.action === "remap_element",
      ),
    ).toMatchObject({
      before: { element_type: "Device" },
      proposed: { element_type: "Node" },
      selected: false,
    });
    await expectMappingsPending(page);
    await selectOperation(page, "refresh_name");
    await selectOperation(page, "link_existing", `mapped ${graph.hardwareName.split(" ").at(-1)}`);
    await selectOperation(page, "create_relation", inverseKey);
    const applied = await json<{
      summary: { creations: number; diagram_changes: number; links: number };
      operations: { relation_id?: string }[];
    }>(await confirm(page));
    expect(applied.summary).toMatchObject({ creations: 1, diagram_changes: 1, links: 1 });
    await expect(review(page)).toHaveCount(0);
    await saved(page);
    expect(applyCount).toBe(1);
    const inventory = await json<
      { id: string; type: string; source_id: string; target_id: string }[]
    >(await request.get(`/api/v1/relations?card_id=${graph.hardwareId}`));
    const inverse = inventory.filter((r) => r.type === inverseKey);
    expect(inverse).toHaveLength(1);
    expect(inverse[0]).toMatchObject({ source_id: graph.softwareId, target_id: graph.hardwareId });
    expect(inventory.find((row) => row.id === reused.id)).toMatchObject({
      id: reused.id,
      type: reused.type,
      source_id: reused.source_id,
      target_id: reused.target_id,
    });
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(
      occurrence(page, hardwareNode.identifier).getByRole("img", {
        name: new RegExp(`${graph.hardwareName} updated`),
      }),
    ).toBeVisible();
    const reopened = await exportExchange(page);
    const contents = await exchangeContents(page, reopened);
    expect(contents.elements).toEqual(snapshot.contents.elements);
    expect(contents.nodes).toEqual(styled.nodes);
    expect(contents.connections).toEqual(styled.connections);
    expect(contents.relationships.find((r) => r.identifier === nativeRelation.identifier)).toEqual(
      nativeRelation,
    );
    const reopenedConnections = await nativeConnections(page, reopened);
    expect(reopenedConnections.connections).toEqual(styledConnections.connections);
    expect(reopenedConnections.links[nativeRelation.identifier]).toEqual({
      relationId: inverse[0].id,
      relationType: inverseKey,
      intent: "inventory",
    });
    expect(reopenedConnections.links[snapshot.contents.relationships[0].identifier]).toEqual({
      relationId: reused.id,
      relationType: reused.type,
      intent: "inventory",
    });
    expect(await appearance(page, reopened)).toMatchObject(movedAppearance);
    await expect(occurrence(page, hardwareNode.identifier).locator(".archimate-body")).toHaveCSS(
      "stroke",
      "rgb(180, 35, 88)",
    );
    await expect(line).toHaveCSS("stroke", "rgb(119, 65, 195)");
    await openReview(page);
    await expectMappingsPending(page);
    await review(page)
      .getByRole("button", exact(t("common:actions.cancel")))
      .click();
    expect(applyCount).toBe(1);
  } finally {
    try {
      await gotoApp(page, "/");
      await preparedGraph?.dispose();
      if (createdType)
        expect((await request.delete(`/api/v1/metamodel/relation-types/${inverseKey}`)).ok()).toBe(
          true,
        );
    } finally {
      await json(await request.patch("/api/v1/settings/archimate-enabled", { data: enabled }));
    }
  }
});

test("failed confirmation preserves inventory and a denied retry cannot write", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const enabled = await json<{ enabled: boolean }>(
    await request.get("/api/v1/settings/archimate-enabled"),
  );
  let preparedGraph: Awaited<ReturnType<typeof nativeDependencyGraph>> | undefined;
  try {
    await json(
      await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }),
    );
    const graph = await nativeDependencyGraph(request);
    preparedGraph = graph;
    await gotoApp(page, `/reports/dependencies?center=${graph.hardwareId}`);
    const snapshot = await createReviewedDependency(
      page,
      request,
      graph,
      `E2E rejected ${randomUUID().slice(0, 8)}`,
    );
    const before = await detail(request, snapshot.id);
    let submissions = 0;
    page.on("request", (req) => {
      if (req.url().endsWith("/sync/apply")) submissions++;
    });
    const inventoryBefore = await json(
      await request.get(`/api/v1/relations?card_id=${graph.hardwareId}`),
    );
    const scopes = await json<ArchimateLdvScope[]>(
      await request.get("/api/v1/metamodel/archimate-ldv/scopes"),
    );
    const hardwareScope = scopes.find(
      (scope) => scope.card_type_key === "ITComponent" && scope.card_subtype_key === "hardware",
    )!;
    const device = hardwareScope.candidates.find(
      (candidate) => candidate.element_type === "Device",
    )!;
    const node = hardwareScope.candidates.find((candidate) => candidate.element_type === "Node")!;
    expect(hardwareScope.default_mapping_id).toBe(device.mapping_id);
    await graph.changeHardwareDefault();
    const preview = await openReview(page);
    const hardwareElement = snapshot.contents.elements.find(
      (element) => element.cardId === graph.hardwareId,
    )!;
    expect(
      preview.operations.find(
        (operation) =>
          operation.subject_id === hardwareElement.id && operation.action === "remap_element",
      ),
    ).toMatchObject({
      before: { element_type: "Device" },
      proposed: { element_type: "Node" },
    });
    await selectMapping(page, preview, hardwareElement.id!);
    await selectOperation(page, "link_existing", `mapped ${graph.hardwareName.split(" ").at(-1)}`);
    await json(
      await request.put("/api/v1/metamodel/archimate-ldv/default", {
        data: {
          card_type_key: "ITComponent",
          card_subtype_key: "hardware",
          mapping_id: device.mapping_id,
          expected_mapping_id: node.mapping_id,
        },
      }),
    );
    expect((await confirm(page)).status()).toBe(409);
    await expect(
      page.getByRole("alert").filter({ hasText: t("archimate:sync.failed") }),
    ).toBeVisible();
    expect((await detail(request, snapshot.id)).data.xml).toBe(before.data.xml);
    expect(await json(await request.get(`/api/v1/relations?card_id=${graph.hardwareId}`))).toEqual(
      inventoryBefore,
    );
    await page.reload({ waitUntil: "domcontentloaded" });
    await openReview(page);
    await selectOperation(page, "link_existing", `mapped ${graph.hardwareName.split(" ").at(-1)}`);
    await page.route("**/sync/apply", (route) =>
      route.fulfill({ status: 403, json: { detail: "Forbidden" } }),
    );
    const checkedAccess = page.waitForResponse(
      (response) =>
        response.url().endsWith(endpoint(snapshot.id)) && response.request().method() === "GET",
    );
    expect((await confirm(page)).status()).toBe(403);
    await json(await checkedAccess);
    await expect(
      page.getByRole("alert").filter({ hasText: t("archimate:sync.failed") }),
    ).toBeVisible();
    expect((await detail(request, snapshot.id)).data.xml).toBe(before.data.xml);
    expect(await json(await request.get(`/api/v1/relations?card_id=${graph.hardwareId}`))).toEqual(
      inventoryBefore,
    );
    expect(submissions).toBe(2);
    await expect(button(page, "archimate:toolbar.save")).toBeEnabled();
  } finally {
    try {
      await gotoApp(page, "/");
      await preparedGraph?.dispose();
    } finally {
      await json(await request.patch("/api/v1/settings/archimate-enabled", { data: enabled }));
    }
  }
});

test.describe("Viewer filtered layer entry", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });
  test("scope loss withholds source and thumbnail, disables editing and opens in place", async ({
    page,
    playwright,
  }) => {
    const admin = await playwright.request.newContext({
      baseURL: BASE_URL,
      storageState: STORAGE_STATE,
    });
    const scratch = new Scratch(admin);
    const key = `E2ePrivate${randomUUID().replaceAll("-", "").slice(0, 8)}`;
    const roleKey = `e2escope_${randomUUID().replaceAll("-", "").slice(0, 8)}`;
    let diagramId: string | undefined;
    let createdType = false;
    let createdRole = false;
    const enabled = await json<{ enabled: boolean }>(
      await admin.get("/api/v1/settings/archimate-enabled"),
    );
    try {
      await json(
        await admin.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }),
      );
      await json(await admin.post("/api/v1/metamodel/types", { data: { key, label: key } }));
      createdType = true;
      const visible = await scratch.card("ITComponent", `E2E visible ${randomUUID().slice(0, 8)}`);
      const hidden = await scratch.card(key, `E2E protected ${key}`);
      const xml = `<?xml version="1.0"?><model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="private-model"><name>Protected native model</name><elements><element identifier="visible" xsi:type="Device"><name>Visible</name><properties><property propertyDefinitionRef="propid-turboea-cardId"><value>${visible}</value></property></properties></element><element identifier="hidden" xsi:type="Device"><name>Protected native label</name><properties><property propertyDefinitionRef="propid-turboea-cardId"><value>${hidden}</value></property></properties></element></elements><propertyDefinitions><propertyDefinition identifier="propid-turboea-cardId" type="string"><name>turboea:cardId</name></propertyDefinition></propertyDefinitions><views><diagrams><view identifier="view" xsi:type="Diagram"><node identifier="visible-node" xsi:type="Element" elementRef="visible" x="50" y="50" w="160" h="80"/><node identifier="hidden-node" xsi:type="Element" elementRef="hidden" x="350" y="50" w="160" h="80"/></view></diagrams></views></model>`;
      const diagram = await json<{ id: string }>(
        await admin.post("/api/v1/diagrams", {
          data: {
            name: `Protected ${key}`,
            kind: "archimate",
            viewpoint_key: "technology",
            data: {
              format: "archimate-exchange-3.1",
              xml,
              thumbnail: "data:image/svg+xml;base64,PHN2Zy8+",
            },
          },
        }),
      );
      diagramId = diagram.id;
      const full = await json<{ native_access: string; native_can_write: boolean }>(
        await page.request.get(endpoint(diagram.id)),
      );
      expect(full).toMatchObject({ native_access: "full", native_can_write: false });
      await json(
        await admin.post("/api/v1/roles", {
          data: {
            key: roleKey,
            label: roleKey,
            permissions: {
              "inventory.view": true,
              "diagrams.view": true,
              "archimatediagrams.technology.view": true,
              "archimatediagrams.technology.manage": true,
            },
          },
        }),
      );
      createdRole = true;
      const editor = await scratch.user(roleKey);
      await json(
        await page.request.post("/api/v1/auth/login", {
          data: { email: editor.email, password: editor.password },
        }),
      );
      await gotoApp(page, `/admin/architectureStudio/${diagram.id}`);
      await expect(button(page, "archimate:toolbar.save")).toBeEnabled();
      await expect(occurrence(page, "hidden-node")).toBeVisible();
      await json(
        await admin.patch(`/api/v1/metamodel/types/${key}`, {
          data: {
            role_permissions: {
              viewer: { "inventory.view": false },
              [roleKey]: { "inventory.view": false },
            },
          },
        }),
      );
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(page.getByRole("img", exact(t("archimate:restricted.title")))).toBeVisible();
      await expect(button(page, "archimate:toolbar.save")).toHaveCount(0);
      await expect(occurrence(page, "hidden-node")).toHaveCount(0);
      const response = await page.request.get(endpoint(diagram.id));
      const filtered = await json<Record<string, unknown>>(response);
      expect(filtered.native_access).toBe("filtered");
      for (const field of [
        "data",
        "thumbnail",
        "content_digest",
        "card_ids",
        "card_count",
        "description",
      ])
        expect(filtered).not.toHaveProperty(field);
      for (const secret of [
        visible,
        hidden,
        key,
        "private-model",
        "hidden-node",
        "Protected native label",
      ])
        expect(JSON.stringify(filtered)).not.toContain(secret);
      expect(
        (await page.request.patch(endpoint(diagram.id), { data: { name: "forbidden" } })).status(),
      ).toBe(404);
      await json(await page.request.post("/api/v1/auth/login", { data: VIEWER }));
      let writes = 0;
      page.on("request", (req) => {
        if (req.method() !== "GET" && req.url().includes(`/diagrams/${diagram.id}`)) writes++;
      });
      await gotoApp(page, "/technology-architecture/diagram");
      await expect(page.getByText(t("archimate:restricted.title"), { exact: true })).toBeVisible();
      const rows = await json<{ id: string; native_access: string; thumbnail?: string }[]>(
        await page.request.get("/api/v1/diagrams?kind=archimate"),
      );
      const row = rows.find((item) => item.id === diagram.id)!;
      expect(row.native_access).toBe("filtered");
      expect(row).not.toHaveProperty("thumbnail");
      await page.getByText(t("archimate:restricted.title"), { exact: true }).click();
      await expect(
        page.getByRole("dialog").getByRole("img", exact(t("archimate:restricted.title"))),
      ).toBeVisible();
      await expect(page).toHaveURL(/\/technology-architecture\/diagram$/);
      await expect(page.getByText(t("archimate:restricted.notice"))).toBeVisible();
      await expect(button(page, "archimate:toolbar.save")).toHaveCount(0);
      await expect(button(page, "archimate:toolbar.exportXml")).toHaveCount(0);
      await expect(button(page, "diagrams:editor.toolbar.sync")).toHaveCount(0);
      await expect(page.locator('a[href^="/admin/"]')).toHaveCount(0);
      await expect(page.locator('img[src="data:image/svg+xml;base64,PHN2Zy8+"]')).toHaveCount(0);
      expect(writes).toBe(0);
    } finally {
      if (diagramId) expect((await admin.delete(endpoint(diagramId))).ok()).toBe(true);
      await scratch.dispose();
      await archiveRole(admin, roleKey, createdRole);
      if (createdType)
        expect((await admin.delete(`/api/v1/metamodel/types/${key}`)).ok()).toBe(true);
      await json(await admin.patch("/api/v1/settings/archimate-enabled", { data: enabled }));
      await admin.dispose();
    }
  });
});
