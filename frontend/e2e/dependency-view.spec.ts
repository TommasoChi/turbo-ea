/**
 * The Layered Dependency View (React Flow): a deep link centres the card, the
 * graph draws its neighbours and edges, and a neighbour opens the card panel.
 */
import { randomUUID } from "node:crypto";
import type { Locator, Page } from "@playwright/test";
import type { ArchimateLdvScope, EnterpriseObject, LdvNotation } from "../src/types";
import { blockedCreator, captureProfile, storedProfile, watchVersion4 } from "./archimate-profile-support";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";
import { createReviewedDependency, exchangeContents, nativeDependencyGraph } from "./native-dependency-support";

let archimateWasEnabled: boolean | undefined;
test.beforeAll(async ({ request }) => {
  requireDisposableStack();
  const setting = await json<{ enabled: boolean }>(await request.get("/api/v1/settings/archimate-enabled"));
  archimateWasEnabled = setting.enabled;
  await json(await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }));
});
test.afterAll(async ({ request }) => {
  if (archimateWasEnabled === undefined) return;
  requireDisposableStack();
  await json(await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: archimateWasEnabled } }));
});

const notationLabels: Record<LdvNotation, string> = {
  standard: "reports:dependency.viewStandard",
  "archimate-3.2": "reports:dependency.viewArchimate32",
  "archimate-4.0": "reports:dependency.viewArchimate40",
};

async function openNotation(page: Page) {
  await page.getByRole("button", { name: t("reports:dependency.viewSettings") }).click();
  return page.getByRole("group", { name: t("reports:dependency.notation"), exact: true });
}

async function notation(page: Page, value: LdvNotation) {
  const group = await openNotation(page);
  const choice = group.getByRole("button", { name: t(notationLabels[value]), exact: true });
  await choice.click();
  await expect(choice).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Escape");
  await expect(group).toBeHidden();
}

async function expectAccessMarkerAt(edge: Locator, markerType: string, endpoint: "source" | "target") {
  await expect(edge.locator("[data-archimate-marker]")).toHaveCount(1);
  const marker = edge.locator(`[data-archimate-marker="${markerType}"]`);
  await expect(marker).toBeAttached();
  await expect.poll(() => marker.evaluate((element) => {
    const path = element.closest(".react-flow__edge")!.querySelector<SVGPathElement>("path.react-flow__edge-path")!;
    const start = path.getPointAtLength(0);
    const end = path.getPointAtLength(path.getTotalLength());
    // Both renderers translate the marker to its terminal before applying its rotation and size.
    const terminal = (element as SVGGElement).transform.baseVal.getItem(0).matrix;
    const fromStart = Math.hypot(terminal.e - start.x, terminal.f - start.y);
    const fromEnd = Math.hypot(terminal.e - end.x, terminal.f - end.y);
    return fromStart < fromEnd ? "source" : "target";
  })).toBe(endpoint);
}

test("the dependency view centres a deep-linked card and opens a neighbour", async ({ page, demo, request }) => {
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  await expect(page.locator('button[value="c4"][aria-pressed="true"]')).toBeVisible();
  const centre = page.locator(`.react-flow__node[data-id="${demo.sapId}"]`);
  await expect(centre).toBeVisible();
  await expect.poll(() => page.locator(".react-flow__edge").count()).toBeGreaterThan(0);

  // Card nodes only: the four layer boxes are React Flow nodes as well. React
  // Flow's zoom controls float over the canvas, and where the layout puts a
  // neighbour depends on the demo data's order, so take one nothing covers:
  // the element at its centre must be the node itself.
  const uncoveredNeighbour = () =>
    page.evaluate((centreId) => {
      const nodes = document.querySelectorAll<HTMLElement>(
        `.react-flow__node-ldvNode:not([data-id="${centreId}"])`,
      );
      for (const node of nodes) {
        const box = node.getBoundingClientRect();
        const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
        if (hit && node.contains(hit)) return node.dataset.id ?? null;
      }
      return null;
    }, demo.sapId);
  await expect.poll(uncoveredNeighbour).not.toBeNull();
  const neighbourId = await uncoveredNeighbour();
  const neighbour = page.locator(`.react-flow__node[data-id="${neighbourId}"]`);
  await expect(neighbour).toBeVisible();
  // The node's text starts with its type icon glyph, so take the name from the card itself.
  const card = (await (await request.get(`/api/v1/cards/${neighbourId}`)).json()) as { name: string };
  await neighbour.click();
  await expect(page.getByRole("presentation").getByText(card.name, { exact: true }).first()).toBeVisible();
});

test("a mobile dependency deep link renders its centred card on first access", async ({ page, demo }, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const centre = page.getByTestId(`rf__node-${demo.sapId}`);
  await expect(centre).toBeInViewport();
  await page.screenshot({ path: info.outputPath("dependency-direct-mobile-centred-390x844.png") });
});

test("shows a card's alias under its name once the Alias line is ticked", async ({ page, demo, request }) => {
  requireDisposableStack();
  // The demo landscape carries no aliases, so give the centred card one for
  // the length of this spec and take it away again at the end.
  const alias = `E2E-${Date.now().toString(36)}`;
  const set = await request.patch(`/api/v1/cards/${demo.sapId}`, { data: { alias } });
  expect(set.ok(), `PATCH /cards answered ${set.status()}`).toBeTruthy();
  try {
    await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
    const centre = page.locator(`.react-flow__node[data-id="${demo.sapId}"]`);
    await expect(centre).toBeVisible();
    await expect(centre).not.toContainText(alias);

    await page.getByRole("button", { name: t("common:cardDisplay.showOnCard") }).click();
    await page.getByRole("menu").getByText(t("common:labels.alias"), { exact: true }).click();
    await page.keyboard.press("Escape");

    // Rendered as a detail line like the subtype: the label, then the value.
    await expect(centre).toContainText(`${t("common:labels.alias")}:`);
    await expect(centre).toContainText(alias);
  } finally {
    await request.patch(`/api/v1/cards/${demo.sapId}`, { data: { alias: null } });
  }
});

test("switches native ArchiMate shapes and lines, drags a card, and shares notation with the card page", async ({ page, demo, request }) => {
  test.setTimeout(120_000);
  const sap = await (await request.get(`/api/v1/cards/${demo.sapId}`)).json();
  const response = await request.get("/api/v1/metamodel/archimate-ldv/scopes");
  expect(response.ok()).toBeTruthy();
  const scopes = await response.json() as ArchimateLdvScope[];
  const scope = scopes.find((s) => s.card_type_key === sap.type && s.card_subtype_key === sap.subtype)
    ?? scopes.find((s) => s.card_type_key === sap.type && s.card_subtype_key === null);
  const element = scope?.candidates.length === 1 ? scope.candidates[0].element_type
    : scope?.candidates.find((c) => c.mapping_id === scope.default_mapping_id)?.element_type;
  expect(element, "SAP's demo mapping resolves a native shape").toBeTruthy();

  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const centre = page.locator(`.react-flow__node[data-id="${demo.sapId}"]`);
  await expect(centre).toBeVisible();
  await expect(page.locator("[data-archimate-element]")).toHaveCount(0);
  await notation(page, "archimate-3.2");
  await expect(centre.locator(`[data-archimate-element="${element}"]`)).toHaveCount(1);
  await expect(centre.locator(".ldv-type-icon")).toHaveCount(0);
  await expect.poll(() => page.locator("[data-archimate-marker]").count()).toBeGreaterThan(0);

  // Native lines terminate on the native body, including inset/slanted outlines.
  const nativeEndGaps = () => page.evaluate(() => {
    const bodies = [...document.querySelectorAll<SVGPathElement>("[data-native-body]")];
    const outlines = bodies.map((body) => {
      const length = body.getTotalLength();
      const matrix = body.getScreenCTM()!;
      return Array.from({ length: Math.ceil(length * 2) + 1 }, (_, i) =>
        new DOMPoint(body.getPointAtLength(Math.min(i / 2, length)).x,
          body.getPointAtLength(Math.min(i / 2, length)).y).matrixTransform(matrix));
    });
    return [...document.querySelectorAll<SVGPathElement>(".react-flow__edge path.react-flow__edge-path")]
      .flatMap((path) => [0, path.getTotalLength()].map((at) => {
        const point = path.getPointAtLength(at).matrixTransform(path.getScreenCTM()!);
        return Math.min(...outlines.map((outline) => Math.min(...outline.map((p) => Math.hypot(p.x - point.x, p.y - point.y)))));
      }));
  });
  await expect.poll(async () => (await nativeEndGaps()).filter((gap) => gap > 1).length).toBe(0);
  expect((await nativeEndGaps()).length).toBeGreaterThan(0);

  const start = (await centre.boundingBox())!;
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(start.x + start.width / 2 + 60, start.y + start.height / 2 + 30, { steps: 12 });
  await page.mouse.up();
  await expect.poll(async () => (await centre.boundingBox())!.x - start.x).toBeGreaterThan(50);
  const dragged = (await centre.boundingBox())!;
  await expect(centre.locator(`[data-archimate-element="${element}"]`)).toBeVisible();
  await notation(page, "standard");
  await expect(page.locator("[data-archimate-element]")).toHaveCount(0);
  await expect(page.locator("[data-archimate-marker]")).toHaveCount(0);
  await expect(centre.locator(".ldv-type-icon")).toHaveCount(1);
  await expect.poll(async () => Math.hypot((await centre.boundingBox())!.x - dragged.x, (await centre.boundingBox())!.y - dragged.y)).toBeLessThan(2);
  await notation(page, "archimate-3.2");
  await expect(centre.locator(`[data-archimate-element="${element}"]`)).toHaveCount(1);
  await expect.poll(async () => Math.hypot((await centre.boundingBox())!.x - dragged.x, (await centre.boundingBox())!.y - dragged.y)).toBeLessThan(2);

  await gotoApp(page, `/cards/${demo.sapId}`);
  await expect(centre.locator(`[data-archimate-element="${element}"]`)).toBeVisible();
  await notation(page, "standard");
  await page.reload();
  await expect(centre).toBeVisible();
  await expect(page.locator("[data-archimate-element]")).toHaveCount(0);
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  await expect(centre.locator(".ldv-type-icon")).toHaveCount(1);
});

test("both dependency hosts render the same permitted records in all three notations", async ({ page, request }, info) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const suffix = randomUUID().slice(0, 8);
  const type = `E2eLdvProfiles${suffix}`;
  const relationType = `E2eLdvAccess${suffix}`;
  const typesPath = "/api/v1/metamodel/types";
  const relationTypesPath = "/api/v1/metamodel/relation-types";
  const scratch = new Scratch(request);
  let typeCreated = false;
  let relationTypeCreated = false;
  try {
    await json(await request.post(typesPath, {
      data: {
        key: type,
        label: type,
        archimate_element: "artifact",
        subtypes: [
          { key: "hardware", label: "Hardware", archimate_element: "device" },
          { key: "data", label: "Data" },
          { key: "private", label: "Private" },
        ],
        role_permissions: { viewer: { "inventory.view": { value: false, subtypes: ["private"] } } },
      },
    }));
    typeCreated = true;
    for (const [subtype, element] of [["hardware", "Device"], ["data", "Artifact"], ["private", "Artifact"]]) {
      await json(await request.post(`/api/v1/metamodel/enterprise-objects/${element}/card-mappings`, {
        data: { card_type_key: type, card_subtype_key: subtype },
      }));
    }
    await json(await request.post(relationTypesPath, {
      data: {
        key: relationType,
        label: "Synthetic Access",
        source_type_key: type,
        target_type_key: type,
        archimate_type: "Access",
        archimate_access: "crud",
        archimate_relationship: "access",
        archimate_inverse: true,
        archimate_access_mode: "crud",
        attributes_schema: [{ key: "crudRead", label: "Read", type: "boolean" }],
      },
    }));
    relationTypeCreated = true;
    const hardware = await scratch.card(type, `E2E Device ${suffix}`, { subtype: "hardware" });
    const data = await scratch.card(type, `E2E Artifact ${suffix}`, { subtype: "data" });
    const hidden = await scratch.card(type, `E2E Private ${suffix}`, { subtype: "private" });
    const record = async (source_id: string, target_id: string, description: string) =>
      json<{ id: string }>(await request.post("/api/v1/relations", {
        data: { type: relationType, source_id, target_id, description, attributes: { crudRead: true } },
      }));
    const forward = await record(hardware, data, "Read inventory data");
    const reverse = await record(data, hardware, "Opposite inventory relationship");
    const excluded = await record(data, hidden, "Read private data");

    const viewer = await scratch.user("viewer");
    const admin = await json<{ id: string }>(await request.get("/api/v1/auth/me"));
    const report = `/reports/dependencies?center=${data}`;
    const card = `/cards/${data}`;
    const hardwareNode = page.getByTestId(`rf__node-${hardware}`);
    const hiddenNode = page.getByTestId(`rf__node-${hidden}`);
    const edges = page.locator(".react-flow__edge");
    const verb = page.locator(".react-flow__edgelabel-renderer").getByText(/^Synthetic Access/);
    const readEdge = page.getByTestId(`rf__edge-${forward.id}`);
    const reverseEdge = page.getByTestId(`rf__edge-${reverse.id}`);
    const excludedEdge = page.getByTestId(`rf__edge-${excluded.id}`);
    const viewport = page.locator(".react-flow__viewport");

    // The target centres the graph, so the recorded read is reached as an incoming edge.
    await gotoApp(page, report);
    await expect(hiddenNode).toBeVisible();
    await page.evaluate((id) => localStorage.setItem(`tea.ldv.notation.v1:${id}`, "archimate"), admin.id);
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(hardwareNode.locator('svg[data-archimate-element="Device"]')).toBeVisible();
    await notation(page, "standard");
    await notation(page, "archimate-3.2");
    await expect(excludedEdge).toBeAttached();
    await expect.poll(() => page.evaluate((id) => localStorage.getItem(`tea.ldv.notation.v1:${id}`), admin.id))
      .toBe("archimate-3.2");
    await page.evaluate(() => localStorage.setItem("tea.ldv.display.v3", JSON.stringify({ notation: "archimate" })));

    // Switch accounts on the same origin: the other user's saved selection and legacy global
    // value both exist in this browser when the viewer gets a fresh Standard view.
    await json(await page.request.post("/api/v1/auth/login", { data: { email: viewer.email, password: viewer.password } }));
    await gotoApp(page, report);
    await expect(hardwareNode.locator(".ldv-type-icon")).toHaveCount(1);

    const capture = (host: string, mode: string) => captureProfile(page, info, `ldv-${host}-${mode}`, hardwareNode, {
      reveal: async () => {
        const recenter = page.getByRole("button").and(page.getByTitle(t("reports:dependency.recenter"), { exact: true }));
        await expect(recenter).toBeVisible();
        await expect(recenter).toBeEnabled();
        await recenter.click();
      },
    });
    for (const [host, path] of [["report", report], ["card", card]] as const) {
      if (host === "card") {
        await gotoApp(page, path);
        await expect(hardwareNode.locator('svg[data-archimate-element="device"]')).toBeVisible();
        await notation(page, "standard");
      }
      await expect(hardwareNode.locator(".ldv-type-icon")).toHaveCount(1);
      await expect(edges).toHaveCount(1);
      await expect(verb).toBeVisible();
      await expect(edges.locator("[data-archimate-marker]")).toHaveCount(0);
      await expect(hiddenNode).toHaveCount(0);
      await capture(host, "standard");

      await notation(page, "archimate-3.2");
      await expect(hardwareNode.locator('svg[data-archimate-element="Device"]')).toBeVisible();
      await expect(hardwareNode.locator(".ldv-type-icon")).toHaveCount(0);
      await expect(edges).toHaveCount(2);
      await expect(readEdge.locator("title")).toContainText("Read inventory data");
      const reverseTitle = reverseEdge.locator("title");
      await expect(reverseTitle).toContainText("Opposite inventory relationship");
      await expect(reverseTitle).toContainText(t("reports:dependency.edgeReason.invalid_relationship"));
      await expectAccessMarkerAt(readEdge, "arrow-open", "source");
      await expect(reverseEdge.locator("[data-archimate-marker]")).toHaveCount(0);
      await expect(excludedEdge).toHaveCount(0);
      await expect(hiddenNode).toHaveCount(0);
      await capture(host, "archimate-3-2");
      const transform = await viewport.evaluate((node) => node.style.transform);

      await notation(page, "archimate-4.0");
      await expect(hardwareNode.locator('svg[data-archimate-element="device"]')).toBeVisible();
      await expect(hardwareNode.locator(".ldv-type-icon")).toHaveCount(0);
      await expect(edges).toHaveCount(2);
      await expectAccessMarkerAt(readEdge, "open-hollow", "target");
      await expectAccessMarkerAt(reverseEdge, "open-hollow", "target");
      await expect(verb).toHaveCount(0);
      await expect(excludedEdge).toHaveCount(0);
      await expect(hiddenNode).toHaveCount(0);
      await expect.poll(() => viewport.evaluate((node) => node.style.transform)).toBe(transform);
      await capture(host, "archimate-4-0");
    }

    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(hardwareNode.locator('svg[data-archimate-element="device"]')).toBeVisible();
    await expect.poll(() => page.evaluate((id) => localStorage.getItem(`tea.ldv.notation.v1:${id}`), viewer.id))
      .toBe("archimate-4.0");
  } finally {
    await scratch.dispose();
    if (relationTypeCreated) await json(await request.delete(`${relationTypesPath}/${relationType}`));
    if (typeCreated) expect((await request.delete(`${typesPath}/${type}?delete_cards=true`)).ok()).toBeTruthy();
  }
});

test("retries native mapping discovery without losing the selected notation", async ({ page, demo }) => {
  const scopes = "**/api/v1/metamodel/archimate-ldv/scopes?*";
  await page.route(scopes, (route) => route.fulfill({ status: 503, json: { detail: "E2E temporary failure" } }));
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const centre = page.getByTestId(`rf__node-${demo.sapId}`);
  await expect(centre).toBeVisible();
  await notation(page, "archimate-3.2");
  const warning = page.getByRole("alert").filter({ hasText: t("reports:dependency.mappingError") });
  await expect(warning).toBeVisible();
  await expect(centre.locator(".ldv-type-icon")).toHaveCount(1);
  const nativeCreate = page.getByRole("button", { name: t("reports:dependency.nativeCreate.action"), exact: true });
  await expect(nativeCreate).toBeDisabled();
  await expect(page.getByRole("button", { name: t("reports:dependency.createDiagram"), exact: true })).toBeEnabled();

  await page.unroute(scopes);
  await warning.getByRole("button", { name: t("common:actions.retry"), exact: true }).click();
  await expect(centre.locator("svg[data-archimate-element]")).toBeVisible();
  await expect(warning).toBeHidden();
  await expect(nativeCreate).toBeEnabled();
  const group = await openNotation(page);
  await expect(group.getByRole("button", { name: t(notationLabels["archimate-3.2"]), exact: true }))
    .toHaveAttribute("aria-pressed", "true");
});

test("disabling native ArchiMate leaves Standard and 4.0 available", async ({ page, demo }) => {
  await page.route("**/api/v1/settings/archimate-enabled", (route) => route.fulfill({ json: { enabled: false } }));
  await page.route("**/api/v1/settings/bootstrap", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), archimate_enabled: false } });
  });
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const group = await openNotation(page);
  await expect(group.getByRole("button", { name: t(notationLabels.standard), exact: true }))
    .toHaveAttribute("aria-pressed", "true");
  await expect(group.getByRole("button", { name: t(notationLabels["archimate-3.2"]), exact: true })).toHaveCount(0);
  const drawio = group.getByRole("button", { name: t(notationLabels["archimate-4.0"]), exact: true });
  await drawio.click();
  await expect(drawio).toHaveAttribute("aria-pressed", "true");
});

test("unresolved native shapes keep their cards and expose an accessible reason", async ({ page, demo }) => {
  await page.route("**/api/v1/metamodel/archimate-ldv/scopes?*", (route) => route.fulfill({ json: [] }));
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const centre = page.locator(`.react-flow__node[data-id="${demo.sapId}"]`);
  await expect(centre).toBeVisible();
  await notation(page, "archimate-3.2");
  await expect(centre.getByRole("button")).toHaveAccessibleName(new RegExp(t("reports:dependency.shapeReason.unmapped").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  await expect(centre.locator(".ldv-type-icon")).toHaveCount(1);
  await expect(page.locator("[data-archimate-element]")).toHaveCount(0);
  await expect.poll(() => page.locator(".react-flow__edge").count()).toBeGreaterThan(0);
  await notation(page, "standard");
  await expect(centre.getByRole("button")).not.toHaveAccessibleName(new RegExp(t("reports:dependency.shapeReason.unmapped").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
});

test("an administrator's default shape changes the native report rendering", async ({ page, request }) => {
  requireDisposableStack();
  const key = `E2eLdv${Date.now().toString(36)}`;
  const scratch = new Scratch(request);
  let created = false;
  try {
    await json(await request.post("/api/v1/metamodel/types", {
      data: { key, label: key, fields_schema: [] },
    }));
    created = true;
    for (const element of ["ApplicationComponent", "ApplicationService"]) {
      await json(await request.post(`/api/v1/metamodel/enterprise-objects/${element}/card-mappings`, {
        data: { card_type_key: key, card_subtype_key: null },
      }));
    }
    const cardId = await scratch.card(key, key);
    await gotoApp(page, `/reports/dependencies?center=${cardId}`);
    await expect(page.locator(`.react-flow__node[data-id="${cardId}"]`)).toBeVisible();
    await notation(page, "archimate-3.2");
    await expect(page.getByRole("button", { name: new RegExp(t("reports:dependency.shapeReason.ambiguous").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) })).toBeVisible();

    const objects = await json<EnterpriseObject[]>(await request.get("/api/v1/metamodel/enterprise-objects?include_hidden=true"));
    const component = objects.find((object) => object.key === "ApplicationComponent")!;
    const service = objects.find((object) => object.key === "ApplicationService")!;
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("tab", { name: t("admin:metamodel.tabs.architectureStudio"), exact: true }).click();
    await page.getByRole("row").filter({ has: page.getByRole("button", { name: component.name, exact: true }) })
      .getByRole("button", { name: t("admin:metamodel.cardMappingExpandLabel") }).click();
    await page.getByRole("button", { name: t("admin:metamodel.ldvEditDefault"), exact: true })
      .nth(component.card_mappings.findIndex((mapping) => mapping.card_type_key === key)).click();
    await page.getByRole("combobox", { name: t("admin:metamodel.ldvDefaultShape") }).click();
    await page.getByRole("option", { name: service.name, exact: true }).click();
    const saved = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/metamodel/archimate-ldv/default") && response.request().method() === "PUT");
    await page.getByRole("button", { name: t("admin:metamodel.ldvSaveDefault") }).click();
    const response = await saved;
    expect(response.ok(), await response.text()).toBeTruthy();
    await page.reload();
    await gotoApp(page, `/reports/dependencies?center=${cardId}`);
    await expect(page.locator(`[data-id="${cardId}"] [data-archimate-element="ApplicationService"]`)).toBeVisible();
  } finally {
    await scratch.dispose();
    if (created) expect((await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok()).toBeTruthy();
  }
});

test("card dependencies create a reviewed native snapshot that later mapping defaults cannot rewrite", async ({ page, request }) => {
  test.setTimeout(120_000);
  const graph = await nativeDependencyGraph(request);
  try {
    await gotoApp(page, `/cards/${graph.hardwareId}`);
    await notation(page, "archimate-3.2");
    const saved = await createReviewedDependency(page, request, graph, `E2E card snapshot ${Date.now().toString(36)}`);
    await graph.changeHardwareDefault();
    await gotoApp(page, `/reports/dependencies?center=${graph.hardwareId}`);
    const hardware = page.getByRole("button", { name: new RegExp(graph.hardwareName) });
    await expect(hardware).toBeVisible();
    await expect.poll(() => hardware.evaluate((element) => element.querySelector("[data-archimate-element]")?.getAttribute("data-archimate-element"))).toBe("Node");
    await gotoApp(page, `/admin/architectureStudio/${saved.id}`);
    await expect(page.getByRole("button", { name: t("archimate:toolbar.exportXml"), exact: true })).toBeVisible();
    const stored = await json<{ data: { xml: string } }>(await request.get(`/api/v1/diagrams/${saved.id}`));
    expect(await exchangeContents(page, stored.data.xml)).toEqual(saved.contents);
  } finally {
    await graph.dispose();
  }
});

test("a layer box's left edge follows a card dragged out of it and back", async ({ page, demo }) => {
  await gotoApp(page, `/reports/dependencies?center=${demo.sapId}`);
  const centre = page.locator(`.react-flow__node[data-id="${demo.sapId}"]`);
  await expect(centre).toBeVisible();

  // The layer box a card sits in, found by geometry: the DOM does not carry
  // React Flow's parentId, but a card is always drawn inside its box.
  const laneOf = (cardId: string) =>
    page.evaluate((id) => {
      const card = document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`);
      if (!card) return null;
      const c = card.getBoundingClientRect();
      const cx = c.left + c.width / 2;
      const cy = c.top + c.height / 2;
      for (const lane of document.querySelectorAll<HTMLElement>(".react-flow__node-ldvGroup")) {
        const r = lane.getBoundingClientRect();
        if (cx > r.left && cx < r.right && cy > r.top && cy < r.bottom) return lane.dataset.id ?? null;
      }
      return null;
    }, cardId);
  await expect.poll(() => laneOf(demo.sapId)).not.toBeNull();
  const lane = page.locator(`.react-flow__node[data-id="${await laneOf(demo.sapId)}"]`);

  const laid = (await lane.boundingBox())!;
  const start = (await centre.boundingBox())!;
  const grab = { x: start.x + start.width / 2, y: start.y + start.height / 2 };
  // Far enough that the card must leave the box on the left. 20 px a move is
  // an ordinary hand's pace; it is also more than the box's inset at the
  // fitted zoom, so every move presses the card against the edge, which is
  // where React Flow's own copy of the card's position used to go stale and
  // swallow the moves (the box stopped growing and the card lagged the pointer).
  const out = Math.round(start.x - laid.x + 150);
  const STEP = 20;

  // React Flow starts a drag on the first move *past* its 1 px threshold and
  // measures the grab from there, so open with two hand-sized nudges; a 20 px
  // opener would leave the card 20 px behind the pointer for the whole drag.
  const steps = (from: number, to: number) => {
    const xs: number[] = [];
    for (let dx = from; from < to ? dx < to : dx > to; dx += from < to ? STEP : -STEP) xs.push(dx);
    return [...xs, to];
  };
  await page.mouse.move(grab.x, grab.y);
  await page.mouse.down();
  await page.mouse.move(grab.x - 1, grab.y);
  await page.mouse.move(grab.x - 2, grab.y);
  for (const dx of steps(2 + STEP, out)) await page.mouse.move(grab.x - dx, grab.y);

  // Out of its box for the drag, the card is still drawn on top of the cards
  // and boxes it crosses rather than sliding under them.
  expect(Number(await centre.evaluate((n) => (n as HTMLElement).style.zIndex))).toBeGreaterThan(1);
  // The card stays under the pointer, and the box's left edge went with it.
  await expect
    .poll(async () => Math.abs((await centre.boundingBox())!.x - (start.x - out)))
    .toBeLessThan(3);
  const grown = (await lane.boundingBox())!;
  expect(grown.x).toBeLessThan(start.x - out);
  expect(grown.x).toBeLessThan(laid.x - 100);
  expect(Math.abs(grown.x + grown.width - (laid.x + laid.width))).toBeLessThan(2);

  for (const dx of steps(out - STEP, 0)) await page.mouse.move(grab.x - dx, grab.y);
  await page.mouse.up();

  // Back in its box once released, at a child's ordinary stacking order.
  await expect.poll(async () => Number(await centre.evaluate((n) => (n as HTMLElement).style.zIndex))).toBe(1);
  // Back where it started: the box shrinks back to its laid-out rectangle.
  await expect.poll(async () => Math.abs((await lane.boundingBox())!.x - laid.x)).toBeLessThan(1);
  const back = (await lane.boundingBox())!;
  expect(Math.abs(back.width - laid.width)).toBeLessThan(2);
  const home = (await centre.boundingBox())!;
  expect(Math.abs(home.x - start.x)).toBeLessThan(3);
});


for (const host of ["report", "card"] as const) {
  test.describe(`profile from ${host}`, () => {
    test("creates and reopens a native 3.2 diagram", async ({ page, request }, info) => {
      requireDisposableStack();
      test.setTimeout(180_000);
      const graph = await nativeDependencyGraph(request);
      const version4Requests = watchVersion4(page);
      const submissions: unknown[] = [];
      page.on("request", (request) => {
        if (new URL(request.url()).pathname === "/api/v1/archimate/dependency-view/diagrams" && request.method() === "POST") submissions.push(request.postDataJSON());
      });
      try {
        await gotoApp(page, host === "report" ? `/reports/dependencies?center=${graph.hardwareId}` : `/cards/${graph.hardwareId}`);
        await notation(page, "archimate-3.2");
        // Cancel a review before creating; the graph and its selected notation remain intact.
        await page.getByRole("button", { name: t("reports:dependency.nativeCreate.action"), exact: true }).click();
        const dialog = page.getByRole("dialog", { name: t("reports:dependency.nativeCreate.title"), exact: true });
        await blockedCreator(dialog);
        await dialog.getByRole("button", { name: t("common:actions.cancel"), exact: true }).click();
        await expect(dialog).toBeHidden();
        const hardware = page.getByRole("button", { name: new RegExp(graph.hardwareName) });
        await expect(hardware).toBeVisible();
        await captureProfile(page, info, `M6-${host}-cancelled`, hardware, {
          reveal: async () => {
            const recenter = page.getByRole("button").and(page.getByTitle(t("reports:dependency.recenter"), { exact: true }));
            await expect(recenter).toBeVisible();
            await expect(recenter).toBeEnabled();
            await recenter.click();
          },
        });
        const saved = await createReviewedDependency(page, request, graph, `E2E ${host} 3.2 ${Date.now().toString(36)}`, async () => {
          await blockedCreator(dialog);
          await expect(dialog.getByRole("checkbox")).toBeChecked();
          await captureProfile(page, info, `M6-${host}-review-disabled-4`, dialog);
          await expect(dialog.getByRole("checkbox")).toBeChecked();
          if (host === "report") {
            const endpoint = "**/api/v1/archimate/dependency-view/diagrams";
            await page.route(endpoint, (route) => route.fulfill({ status: 503, json: { detail: "E2E temporary failure" } }));
            await dialog.getByRole("button", { name: t("reports:dependency.nativeCreate.submit"), exact: true }).click();
            await expect(dialog.getByRole("alert").filter({ hasText: t("reports:dependency.nativeCreate.failed") })).toBeVisible();
            await expect(dialog.getByRole("checkbox")).toBeChecked();
            await blockedCreator(dialog);
            await captureProfile(page, info, "M6-report-retry-retained-review", dialog);
            await page.unroute(endpoint);
          }
        });
        if (host === "report") {
          expect(submissions).toHaveLength(2);
          expect(submissions[1]).toEqual(submissions[0]);
        }
        const created = await json<{ archimate_version: string }>(await request.get(`/api/v1/diagrams/${saved.id}`));
        expect(created.archimate_version).toBe("3.2");
        await page.reload({ waitUntil: "domcontentloaded" });
        const label = await storedProfile(page);
        await expect(page.getByRole("img", { name: new RegExp(`^${graph.hardwareName}`) })).toBeVisible();
        await expect(page.getByRole("img", { name: new RegExp(`^${graph.softwareName}`) })).toBeVisible();
        await captureProfile(page, info, `M7-${host}-native-reopen`, label);
        expect(version4Requests).toHaveLength(0);
      } finally {
        await graph.dispose();
      }
    });
  });
}

test("standard dependency creation remains DrawIO and omits the native profile", async ({ page, request }) => {
  requireDisposableStack();
  const graph = await nativeDependencyGraph(request);
  try {
    await gotoApp(page, `/reports/dependencies?center=${graph.hardwareId}`);
    await notation(page, "standard");
    await page.getByRole("button", { name: t("reports:dependency.createDiagram"), exact: true }).click();
    const dialog = page.getByRole("dialog", { name: t("reports:dependency.createDiagramTitle"), exact: true });
    await expect(dialog.getByRole("group", { name: t("archimate:version.label"), exact: true })).toHaveCount(0);
    const name = `E2E DrawIO ${Date.now().toString(36)}`;
    await dialog.getByRole("textbox", { name: t("reports:dependency.createDiagramNameLabel"), exact: true }).fill(name);
    const pending = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/diagrams" && response.request().method() === "POST");
    await dialog.getByRole("button", { name: t("reports:dependency.createDiagramSubmit"), exact: true }).click();
    const response = await pending;
    expect(response.ok(), await response.text()).toBeTruthy();
    const created = await response.json() as { id: string; kind: string };
    graph.trackDiagram(created.id);
    expect(created.kind).toBe("drawio");
    expect(response.request().postDataJSON()).not.toHaveProperty("archimate_version");
    await page.waitForURL(new RegExp(`/diagrams/${created.id}/edit$`));
    await expect(page.getByText(name, { exact: true })).toBeVisible();
    await expect(page.getByText(t("archimate:version.readOnly", { version: "3.2" }), { exact: true })).toHaveCount(0);
  } finally {
    await graph.dispose();
  }
});
