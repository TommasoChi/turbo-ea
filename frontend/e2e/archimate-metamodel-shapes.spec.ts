import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page, Response } from "@playwright/test";
import type { ArchimateLdvScope, CardType, EnterpriseObject } from "../src/types";
import {
  captureProfile,
  profileLocale,
  profileName,
  watchVersion4,
} from "./archimate-profile-support";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test, VIEWER_STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

async function savedResponse(pending: Promise<Response>) {
  const response = await pending;
  expect(response.ok(), await response.text()).toBeTruthy();
}

const shapeLabel = () => t("admin:metamodel.archimateShape.label");
const drawShapeLabel = () => t("admin:metamodel.archimate.element");
const drawShapeName = (id: string) => t(`common:archimate.elements.${id}`);
const exact = (name: string) => ({
  name: new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$"),
  exact: false,
});
test.use({ actionTimeout: 20_000 });

async function openPalette(page: Page, preset: "archimate" | "default" = "archimate") {
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("button", exact(t("admin:metamodel.archimate.more"))).click();
  const action = preset === "archimate" ? "applyColours" : "restoreColours";
  await page.getByRole("menuitem", exact(t(`admin:metamodel.archimate.${action}`))).click();
  return page.getByRole("dialog");
}

function profile(form: Locator, version: "3.2" | "4.0") {
  return form
    .getByRole("group", exact(t("archimate:version.label")))
    .getByRole("button", { name: version, exact: true });
}

function typeWrites(page: Page, key: string) {
  const calls: { kind: "role" | "type"; body: unknown }[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    const typePath = `/api/v1/metamodel/types/${key}`;
    if (path === typePath && request.method() === "PATCH") {
      calls.push({ kind: "type", body: request.postDataJSON() });
    }
    if (path === `${typePath}/stakeholder-roles` && request.method() === "POST") {
      calls.push({ kind: "role", body: request.postDataJSON() });
    }
  });
  return calls;
}

async function types(request: APIRequestContext) {
  return json<CardType[]>(await request.get("/api/v1/metamodel/types"));
}
async function scope(request: APIRequestContext, key: string, subtype: string | null) {
  const rows = await json<ArchimateLdvScope[]>(await request.get("/api/v1/metamodel/archimate-ldv/scopes"));
  return rows.find((row) => row.card_type_key === key && row.card_subtype_key === subtype);
}
async function choose(page: Page, form: Locator, name: string, label = shapeLabel()) {
  const picker = form.getByRole("combobox", exact(label)).last();
  await expect(picker).toBeEnabled();
  await picker.fill(name);
  await page.getByRole("option", exact(name)).click();
}
async function save(page: Page, form: Locator, key: string) {
  const response = page.waitForResponse((response) => response.url().endsWith(`/metamodel/types/${key}`) && response.request().method() === "PATCH");
  await form.getByRole("button", exact(t("common:actions.save"))).click();
  await savedResponse(response);
}
async function openType(page: Page, name: string) {
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("paragraph").filter({ hasText: new RegExp(`^${name}$`) }).click();
  const form = page.getByRole("dialog");
  await expect(form.getByRole("combobox", exact(shapeLabel()))).toBeEnabled();
  return form;
}
async function subtypeForm(page: Page, drawer: Locator, subtype: string) {
  await drawer.getByRole("button", { name: new RegExp(`${subtype} \\(`) }).click();
  const form = page.getByRole("dialog", exact(t("admin:metamodel.typeDrawer.subtypeTemplate", { name: subtype })));
  await expect(form.getByRole("combobox", exact(shapeLabel()))).toBeEnabled();
  return form;
}
async function nativeShape(page: Page, cardName: string, element: string) {
  const card = page.getByRole("button", { name: new RegExp(cardName) });
  await expect(card).toBeVisible();
  // The native SVG is aria-hidden and has no accessible locator; probe its marker from the card button.
  await expect.poll(() => card.evaluate((node) => node.querySelector("[data-archimate-element]")?.getAttribute("data-archimate-element"))).toBe(element);
}
async function archimateNotation(page: Page) {
  await page.getByRole("button", exact(t("reports:dependency.viewSettings"))).click();
  await page.getByRole("group", exact(t("reports:dependency.notation")))
    .getByRole("button", exact(t("reports:dependency.viewArchimate32"))).click();
  await page.keyboard.press("Escape");
}

let wasEnabled: boolean | undefined;
test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  const request = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  wasEnabled = (await json<{ enabled: boolean }>(await request.get("/api/v1/settings/archimate-enabled"))).enabled;
  await json(await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } }));
  await request.dispose();
});
test.afterAll(async ({ playwright }) => {
  if (wasEnabled === undefined) return;
  const request = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  if (wasEnabled !== undefined) await json(await request.patch("/api/v1/settings/archimate-enabled", { data: { enabled: wasEnabled } }));
  await request.dispose();
});

test("native forms and Card Mapping share exact defaults while siblings, clear and inheritance stay independent", async ({ page, request }) => {
  requireDisposableStack();
  test.setTimeout(180_000);
  const suffix = randomUUID().replaceAll("-", "").slice(0, 8);
  const key = `E2eShape${suffix}`;
  const name = `E2E Shape ${suffix}`;
  const scratch = new Scratch(request);
  let created = false;
  const objects = await json<EnterpriseObject[]>(await request.get("/api/v1/metamodel/enterprise-objects?include_hidden=true"));
  const objectName = (key: string) => objects.find((object) => object.key === key)!.name;
  try {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("button", exact(t("admin:metamodel.newType"))).click();
    const create = page.getByRole("dialog", exact(t("admin:metamodel.createCardType")));
    await create.getByRole("textbox", exact(t("admin:metamodel.keyLabel"))).fill(key);
    await create.getByRole("textbox", exact(t("common:labels.name"))).fill(name);
    await choose(page, create, objectName("Node"));
    const posted = page.waitForResponse((response) => response.url().endsWith("/metamodel/types") && response.request().method() === "POST");
    await create.getByRole("button", exact(t("common:actions.create"))).click();
    await savedResponse(posted);
    created = true;
    await expect(create).toBeHidden();
    let drawer = await openType(page, name);
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    for (const [subKey, label, element] of [["hardware", "Hardware", "Device"], ["software", "Software", "SystemSoftware"]] as const) {
      await drawer.getByRole("button", exact(t("admin:metamodel.typeDrawer.addSubtype"))).click();
      await drawer.getByRole("textbox", { name: new RegExp(`^${t("admin:metamodel.typeDrawer.key")}`) }).fill(subKey);
      await drawer.getByRole("textbox", exact(t("admin:metamodel.typeDrawer.label"))).fill(label);
      await choose(page, drawer, objectName(element));
      const patched = page.waitForResponse((response) => response.url().endsWith(`/metamodel/types/${key}`) && response.request().method() === "PATCH");
      await drawer.getByRole("button", exact(t("common:actions.add"))).click();
      await savedResponse(patched);
      await expect(drawer.getByRole("button", { name: new RegExp(`${label} \\(`) })).toBeVisible();
    }
    const hardwareDefault = (await scope(request, key, "hardware"))!.default_mapping_id;
    expect(hardwareDefault).toBeTruthy();
    const softwareDefault = (await scope(request, key, "software"))!.default_mapping_id;
    // Add a second eligible association without changing the saved Device preference.
    const nodeMapping = await json<{ id: string }>(await request.post("/api/v1/metamodel/enterprise-objects/Node/card-mappings", { data: { card_type_key: key, card_subtype_key: "hardware" } }));
    await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
    await page.getByRole("row").filter({ has: page.getByRole("button", exact(objectName("Device"))) })
      .getByRole("button", exact(t("admin:metamodel.cardMappingExpandLabel"))).click();
    const hardwareLabel = `${name} — Hardware`;
    const mappingCell = page.getByRole("cell").filter({
      has: page.getByRole("paragraph").filter({ hasText: new RegExp(`^${hardwareLabel}$`) }),
    });
    await expect(mappingCell).toHaveCount(1);
    const associationLabels = await mappingCell.getByRole("paragraph").filter({ hasText: " — " }).allTextContents();
    expect(associationLabels.filter((label) => label === hardwareLabel)).toHaveLength(1);
    const editors = mappingCell.getByRole("button", exact(t("admin:metamodel.ldvEditDefault")));
    await expect(editors).toHaveCount(associationLabels.length);
    await editors.nth(associationLabels.indexOf(hardwareLabel)).click();
    const preference = page.getByRole("combobox", exact(t("admin:metamodel.ldvDefaultShape")));
    await expect(preference).toContainText(objectName("Device"));
    await preference.click();
    await page.getByRole("option", exact(objectName("Node"))).click();
    const saved = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/archimate-ldv/default") && response.request().method() === "PUT");
    await page.getByRole("button", exact(t("admin:metamodel.ldvSaveDefault"))).click();
    await savedResponse(saved);
    expect((await scope(request, key, "hardware"))!.default_mapping_id).toBe(nodeMapping.id);
    expect((await scope(request, key, "software"))!.default_mapping_id).toBe(softwareDefault);
    drawer = await openType(page, name);
    let hardware = await subtypeForm(page, drawer, "Hardware");
    await expect(hardware.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    // Cancel a local draft; reopening must retain the saved Node preference.
    await choose(page, hardware, objectName("Device"));
    await hardware.getByRole("button", exact(t("common:actions.cancel"))).click();
    hardware = await subtypeForm(page, drawer, "Hardware");
    await expect(hardware.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    // Clearing removes the preference, retaining both associations and ambiguity.
    // MUI supplies its standard Clear accessible name for this native control.
    await hardware.getByRole("combobox", exact(shapeLabel())).hover();
    await hardware.getByRole("button", { name: "Clear", exact: true }).click();
    await save(page, hardware, key);
    const cleared = (await scope(request, key, "hardware"))!;
    expect(cleared.default_mapping_id).toBeNull();
    expect(cleared.candidates).toHaveLength(2);
    hardware = await subtypeForm(page, drawer, "Hardware");
    await expect(hardware.getByRole("paragraph").filter({ hasText: t("admin:metamodel.archimateShape.ambiguous") })).toBeVisible();
    await choose(page, hardware, objectName("Device"));
    await save(page, hardware, key);
    expect((await scope(request, key, "hardware"))!.default_mapping_id).toBe(hardwareDefault);
    const hardwareId = await scratch.card(key, `${name} Hardware`, { subtype: "hardware" });
    const softwareId = await scratch.card(key, `${name} Software`, { subtype: "software" });
    for (const [id, label, element] of [[hardwareId, `${name} Hardware`, "Device"], [softwareId, `${name} Software`, "SystemSoftware"]]) {
      await gotoApp(page, `/reports/dependencies?center=${id}`);
      await archimateNotation(page);
      await nativeShape(page, label, element);
      await page.reload({ waitUntil: "domcontentloaded" });
      await nativeShape(page, label, element);
      await gotoApp(page, `/cards/${id}`);
      await nativeShape(page, label, element);
    }
    // Remove Hardware's final associations; it follows All, while Software keeps its own choice.
    for (const candidate of (await scope(request, key, "hardware"))!.candidates) {
      expect((await request.delete(`/api/v1/metamodel/enterprise-objects/${candidate.element_type}/card-mappings/${candidate.mapping_id}`)).ok()).toBeTruthy();
    }
    drawer = await openType(page, name);
    hardware = await subtypeForm(page, drawer, "Hardware");
    await expect(hardware.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await expect(hardware.getByRole("paragraph").filter({ hasText: t("admin:metamodel.archimateShape.inherited") })).toBeVisible();
    expect((await scope(request, key, "software"))!.default_mapping_id).toBe(softwareDefault);
    await gotoApp(page, `/reports/dependencies?center=${hardwareId}`);
    await nativeShape(page, `${name} Hardware`, "Node");
    await gotoApp(page, `/cards/${hardwareId}`);
    await nativeShape(page, `${name} Hardware`, "Node");
  } finally {
    await scratch.dispose();
    if (created) expect((await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok()).toBeTruthy();
  }
});

test("shaded palette preview cancels without writes, applies persisted colours and restores a built-in", async ({ page, request }, info) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const original = await types(request);
  const builtIn = original.find((type) => type.key === "Application" && type.default_color)!;
  try {
    let dialog = await openPalette(page);
    await dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.shadeLayers"))).check();
    const after = dialog.getByRole("img", exact(t("admin:metamodel.archimate.after", { name: builtIn.label })));
    await expect(after).toBeVisible();
    const expectedColor = await after.getAttribute("title");
    await captureProfile(page, info, "T04-palette-shades", after, {
      reveal: () => after.scrollIntoViewIfNeeded(),
    });
    const count = await dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList"))).getByRole("listitem").count();
    await dialog.getByRole("button", exact(t("common:actions.cancel"))).click();
    expect((await types(request)).map(({ key, color }) => ({ key, color }))).toEqual(original.map(({ key, color }) => ({ key, color })));
    dialog = await openPalette(page);
    await dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.shadeLayers"))).check();
    await dialog.getByRole("button", exact(t("admin:metamodel.archimate.applyCount", { count }))).click();
    await expect(dialog).toBeHidden({ timeout: 60_000 });
    await page.reload({ waitUntil: "domcontentloaded" });
    expect((await types(request)).find((type) => type.key === builtIn.key)!.color).toBe(expectedColor);
    const appliedType = await openType(page, builtIn.label);
    await expect(appliedType.getByRole("paragraph").filter({ hasText: new RegExp(`^${expectedColor}$`) })).toBeVisible();
    dialog = await openPalette(page, "default");
    await expect(dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList")))).toBeVisible();
    const restoreCount = await dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList"))).getByRole("listitem").count();
    await expect(dialog.getByRole("img", exact(t("admin:metamodel.archimate.after", { name: builtIn.label })))).toHaveAttribute("title", builtIn.default_color!);
    await captureProfile(page, info, "T04-palette-restore", dialog);
    await dialog.getByRole("button", exact(t("admin:metamodel.archimate.restoreCount", { count: restoreCount }))).click();
    await expect(dialog).toBeHidden({ timeout: 60_000 });
    await page.reload({ waitUntil: "domcontentloaded" });
    expect((await types(request)).find((type) => type.key === builtIn.key)!.color).toBe(builtIn.default_color);
    const restoredType = await openType(page, builtIn.label);
    await expect(restoredType.getByRole("paragraph").filter({ hasText: new RegExp(`^${builtIn.default_color}$`) })).toBeVisible();
  } finally {
    const current = await types(request);
    for (const old of original) {
      if (current.find((type) => type.key === old.key)?.color !== old.color)
        await json(await request.patch(`/api/v1/metamodel/types/${old.key}`, { data: { color: old.color } }));
    }
  }
});



test("failed shape discovery permits ordinary creation without a shape and recovers after Retry", async ({ page, request }) => {
  requireDisposableStack();
  const suffix = randomUUID().replaceAll("-", "").slice(0, 8);
  const key = `E2eRetry${suffix}`;
  const name = `E2E Retry ${suffix}`;
  const objects = await json<EnterpriseObject[]>(await request.get("/api/v1/metamodel/enterprise-objects?include_hidden=true"));
  const nodeName = objects.find((object) => object.key === "Node")!.name;
  let created = false;
  await page.route("**/api/v1/metamodel/archimate-ldv/scopes?*", (route) => route.fulfill({ status: 503, json: { detail: "Discovery temporarily unavailable" } }));
  try {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("button", exact(t("admin:metamodel.newType"))).click();
    let form = page.getByRole("dialog", exact(t("admin:metamodel.createCardType")));
    await form.getByRole("textbox", exact(t("admin:metamodel.keyLabel"))).fill(key);
    await form.getByRole("textbox", exact(t("common:labels.name"))).fill(name);
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toBeDisabled();
    await expect(form.getByRole("alert")).toContainText(t("admin:metamodel.ldvDefaultLoadError"));
    const create = form.getByRole("button", exact(t("common:actions.create")));
    await expect(create).toBeEnabled();
    const posted = page.waitForResponse((response) => response.url().endsWith("/metamodel/types") && response.request().method() === "POST");
    await create.click();
    const response = await posted;
    await savedResponse(Promise.resolve(response));
    created = true;
    expect(response.request().postDataJSON()).toMatchObject({ key, label: name });
    expect(response.request().postDataJSON()).not.toHaveProperty("archimate_shape_choice");
    await expect(form).toBeHidden();
    expect((await types(request)).some((type) => type.key === key)).toBeTruthy();

    await page.getByRole("button", exact(t("admin:metamodel.newType"))).click();
    form = page.getByRole("dialog", exact(t("admin:metamodel.createCardType")));
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toBeDisabled();
    await expect(form.getByRole("alert")).toContainText(t("admin:metamodel.ldvDefaultLoadError"));
    await page.unroute("**/api/v1/metamodel/archimate-ldv/scopes?*");
    await form.getByRole("button", exact(t("common:actions.retry"))).click();
    await choose(page, form, nodeName);
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toHaveValue(nodeName);
    await form.getByRole("button", exact(t("common:actions.cancel"))).click();
  } finally {
    if (created) expect((await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok()).toBeTruthy();
  }
});
test.describe("Viewer cannot configure shapes or colours", () => {
  test.use({ storageState: VIEWER_STORAGE_STATE });
  test("metamodel administration remains restricted", async ({ page }) => {
    await gotoApp(page, "/admin/metamodel");
    await expect(page.getByRole("heading", exact(t("common:accessDenied.title")))).toBeVisible();
    await expect(page.getByRole("button", exact(t("admin:metamodel.archimate.more")))).toHaveCount(0);
    await expect(page.getByRole("combobox", exact(shapeLabel()))).toHaveCount(0);
  });
});


test("type and subtype forms keep two drafts and native Card Mapping round-trips", async ({
  page,
  request,
}, info) => {
  requireDisposableStack();
  test.setTimeout(240_000);
  const key = `E2eProfile${randomUUID().replaceAll("-", "").slice(0, 8)}`;
  const name = `E2E Profile ${key}`;
  const childLabel = "Profile child";
  const objects = await json<EnterpriseObject[]>(
    await request.get("/api/v1/metamodel/enterprise-objects"),
  );
  const objectName = (element: string) => objects.find((object) => object.key === element)!.name;
  const pending = () => page.getByRole("dialog", exact(t("archimate:version.discardTitle")));
  const calls = typeWrites(page, key);
  let created = false;
  try {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("button", exact(t("admin:metamodel.newType"))).click();
    const form = page.getByRole("dialog", exact(t("admin:metamodel.createCardType")));
    await form.getByRole("textbox", exact(t("admin:metamodel.keyLabel"))).fill(key);
    await form.getByRole("textbox", exact(t("common:labels.name"))).fill(name);
    await expect(profile(form, "3.2")).toHaveAttribute("aria-pressed", "true");
    await choose(page, form, objectName("Node"));
    await profile(form, "4.0").click();
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toHaveCount(0);
    await choose(page, form, drawShapeName("business-actor"), drawShapeLabel());
    await captureProfile(page, info, "T04-M1-new-type-40-draft", form);
    await profile(form, "3.2").click();
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));

    const posted = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === "/api/v1/metamodel/types" &&
        response.request().method() === "POST",
    );
    await form.getByRole("button", exact(t("common:actions.create"))).click();
    const createdResponse = await posted;
    await savedResponse(Promise.resolve(createdResponse));
    created = true;
    expect(createdResponse.request().postDataJSON()).toMatchObject({
      archimate_element: "business-actor",
      archimate_shape_choice: { element_key: "Node", subtype_key: null },
    });
    await expect(form).toBeHidden();
    let drawer = await openType(page, name);
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await captureProfile(page, info, "T04-M1-type-32-saved", drawer);
    await choose(page, drawer, objectName("Device"));
    await profile(drawer, "4.0").click();
    await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
      drawShapeName("business-actor"),
    );
    await choose(page, drawer, drawShapeName("data-object"), drawShapeLabel());
    await profile(drawer, "3.2").click();
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(
      objectName("Device"),
    );
    expect(calls).toHaveLength(0);
    await save(page, drawer, key);
    expect(calls).toHaveLength(1);
    expect(calls[0]?.body).toMatchObject({
      archimate_element: "data-object",
      archimate_shape_choice: { element_key: "Device", subtype_key: null },
    });

    drawer = await openType(page, name);
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(
      objectName("Device"),
    );
    await profile(drawer, "4.0").click();
    await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
      drawShapeName("data-object"),
    );
    await drawer.getByRole("button", exact(t("admin:metamodel.typeDrawer.addSubtype"))).click();
    await drawer
      .getByRole("textbox", { name: new RegExp(`^${t("admin:metamodel.typeDrawer.key")}`) })
      .fill("child");
    await drawer
      .getByRole("textbox", exact(t("admin:metamodel.typeDrawer.label")))
      .fill(childLabel);
    // The inline creation form is a separate scope below the type's selector.
    const addVersion = drawer.getByRole("group", exact(t("archimate:version.label"))).last();
    await choose(page, drawer, objectName("Node"));
    await addVersion.getByRole("button", { name: "4.0", exact: true }).click();
    const drawPickers = drawer.getByRole("combobox", exact(drawShapeLabel()));
    await expect(drawPickers).toHaveCount(2);
    await choose(page, drawer, drawShapeName("node"), drawShapeLabel());
    await expect(drawPickers.first()).toHaveValue(drawShapeName("data-object"));
    await expect(drawPickers.nth(1)).toHaveValue(drawShapeName("node"));
    const patched = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith(`/metamodel/types/${key}`) &&
        response.request().method() === "PATCH",
    );
    await drawer.getByRole("button", exact(t("common:actions.add"))).click();
    await savedResponse(patched);
    expect(calls[1]?.body).toMatchObject({
      archimate_shape_choice: { element_key: "Node", subtype_key: "child" },
      subtypes: [{ key: "child", archimate_element: "node" }],
    });

    let child = await subtypeForm(page, drawer, childLabel);
    await expect(profile(child, "3.2")).toHaveAttribute("aria-pressed", "true");
    await expect(child.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await choose(page, child, objectName("Device"));
    await profile(child, "4.0").click();
    await expect(child.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
      drawShapeName("node"),
    );
    await choose(page, child, drawShapeName("application-component"), drawShapeLabel());
    await captureProfile(page, info, "T04-M2-subtype-40-draft", child);
    await child.getByRole("button", exact(t("common:actions.cancel"))).click();
    await expect(child).toBeHidden();
    expect(calls).toHaveLength(2);

    child = await subtypeForm(page, drawer, childLabel);
    await expect(child.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await choose(page, child, objectName("Device"));
    await profile(child, "4.0").click();
    await expect(child.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
      drawShapeName("node"),
    );
    await choose(page, child, drawShapeName("application-component"), drawShapeLabel());
    await save(page, child, key);
    await expect(child).toBeHidden();
    expect(calls).toHaveLength(3);
    expect(calls[2]?.body).toMatchObject({
      archimate_shape_choice: { element_key: "Device", subtype_key: "child" },
      subtypes: [{ key: "child", archimate_element: "application-component" }],
    });
    await expect(profile(drawer, "4.0")).toHaveAttribute("aria-pressed", "true");
    drawer = await openType(page, name);
    child = await subtypeForm(page, drawer, childLabel);
    await expect(child.getByRole("combobox", exact(shapeLabel()))).toHaveValue(
      objectName("Device"),
    );
    await captureProfile(page, info, "T04-M2-subtype-32-saved", child);
    await profile(child, "4.0").click();
    await expect(child.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
      drawShapeName("application-component"),
    );
    await child.getByRole("button", exact(t("common:actions.cancel"))).click();
    await expect(profile(drawer, "3.2")).toHaveAttribute("aria-pressed", "true");

    const version4Requests = watchVersion4(page);
    // Both All and exact-subtype preferences written in the form are visible in Mapping,
    // then edits in Mapping must round-trip back to those same two forms.
    for (const [subtype, subtypeLabel] of [
      [null, t("admin:metamodel.cardMappingAllSubtypes")],
      ["child", "Profile child"],
    ] as const) {
      await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
      await page
        .getByRole("row")
        .filter({ has: page.getByRole("button", exact(objectName("Device"))) })
        .getByRole("button", exact(t("admin:metamodel.cardMappingExpandLabel")))
        .click();
      const cell = page
        .getByRole("cell")
        .filter({
          has: page.getByRole("paragraph").filter({ hasText: `${name} — ${subtypeLabel}` }),
        });
      const associationLabel = `${name} — ${subtypeLabel}`;
      await expect(cell.getByRole("paragraph").filter({ hasText: associationLabel })).toHaveText(
        associationLabel,
      );
      const labels = await cell.getByRole("paragraph").filter({ hasText: " — " }).allTextContents();
      const associationIndex = labels.indexOf(associationLabel);
      expect(associationIndex, `preference association ${associationLabel}`).toBeGreaterThanOrEqual(
        0,
      );
      await cell
        .getByRole("button", exact(t("admin:metamodel.ldvEditDefault")))
        .nth(associationIndex)
        .click();
      const select = page.getByRole("combobox", exact(t("admin:metamodel.ldvDefaultShape")));
      await expect(select).toContainText(objectName("Device"));
      await select.click();
      await page.getByRole("option", exact(objectName("Node"))).click();
      await page.getByRole("button", { name: "4.0", exact: true }).click();
      await expect(pending()).toBeVisible();
      await pending()
        .getByRole("button", exact(t("archimate:version.keepEditing")))
        .click();
      await expect(select).toContainText(objectName("Node"));
      const saved = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname.endsWith("/archimate-ldv/default") &&
          response.request().method() === "PUT",
      );
      await page.getByRole("button", exact(t("admin:metamodel.ldvSaveDefault"))).click();
      await savedResponse(saved);
      await captureProfile(
        page,
        info,
        `M3-mapping-${subtype ?? "all"}-saved`,
        page.getByRole("button", { name: "4.0", exact: true }),
      );
      const row = (await scope(request, key, subtype))!;
      expect(
        row.candidates.find((candidate) => candidate.mapping_id === row.default_mapping_id)
          ?.element_type,
      ).toBe("Node");
      drawer = await openType(page, name);
      const reopened = subtype ? await subtypeForm(page, drawer, "Profile child") : drawer;
      await expect(reopened.getByRole("combobox", exact(shapeLabel()))).toHaveValue(
        objectName("Node"),
      );
    }
    await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
    await page.getByRole("button", { name: "4.0", exact: true }).click();
    await expect(
      page.getByText(t("archimate:version.catalogPending"), { exact: true }),
    ).toBeVisible();
    await captureProfile(
      page,
      info,
      "M3-mapping-4-preview",
      page.getByText(t("archimate:version.catalogPending"), { exact: true }),
    );
    await page
      .getByRole("tab", exact(t("admin:metamodel.tabs.architectureStudioSub.viewpointCatalog")))
      .click();
    await expect(page.getByRole("button", { name: "4.0", exact: true })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await captureProfile(
      page,
      info,
      "M4-catalog-4-preview",
      page.getByText(t("archimate:version.catalogPending"), { exact: true }),
    );
    await page.getByRole("button", exact(t("archimate:version.return32"))).click();
    await expect(page.getByRole("table")).toBeVisible();
    await captureProfile(page, info, "M4-catalog-32", page.getByRole("table"));
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: "3.2", exact: true })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(version4Requests).toHaveLength(0);
  } finally {
    if (created)
      expect(
        (await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok(),
      ).toBeTruthy();
  }
});

for (const locale of ["de", "ar"] as const) {
  test(`preview and disabled creator wrap in ${locale}`, async ({ page, request }, info) => {
    requireDisposableStack();
    const scratch = new Scratch(request);
    try {
      const user = await scratch.user("admin");
      await json(await request.patch(`/api/v1/users/${user.id}`, { data: { locale } }));
      await json(await page.request.post("/api/v1/auth/login", { data: { email: user.email, password: user.password } }));
      const archimate = profileLocale(locale, "archimate");
      const admin = profileLocale(locale, "admin");
      const version4Requests = watchVersion4(page);
      await page.addInitScript((language) => localStorage.setItem("turboea-locale", language), locale);
      await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
      await expect.poll(() => page.evaluate(() => document.documentElement.lang)).toBe(locale);
      const version4 = page.getByRole("button", { name: "4.0", exact: true });
      await version4.focus();
      await version4.press("Space");
      await expect(version4).toHaveAttribute("aria-pressed", "true");
      await page.getByRole("tab", { name: profileName(admin("metamodel.tabs.architectureStudioSub.viewpointCatalog")) }).click();
      await expect.poll(() => page.evaluate(() => document.documentElement.dir)).toBe(locale === "ar" ? "rtl" : "ltr");
      await captureProfile(page, info, `M4-${locale}-catalog-4-preview`, page.getByText(archimate("version.catalogPending"), { exact: true }));
      await gotoApp(page, "/admin/architectureStudio");
      await page.getByRole("button", { name: profileName(archimate("sandbox.newDiagram")) }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("button", { name: "4.0", exact: true })).toBeDisabled();
      await captureProfile(page, info, `M5-${locale}-disabled-creator`, dialog.getByText(archimate("version.createUnavailable"), { exact: true }));
      expect(version4Requests).toHaveLength(0);
    } finally {
      await scratch.dispose();
    }
  });
}

for (const mode of ["light", "dark"] as const) {
  test(`palette sources preview type-wide colours and retry a concurrent edit after refresh in ${mode}`, async ({
    page,
    request,
  }, info) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    requireDisposableStack();
    test.setTimeout(120_000);
    const suffix = randomUUID().slice(0, 8);
    const stale = { key: `E2ePaletteA${suffix}`, label: "E2E Palette A · dual mapping" };
    const clean = { key: `E2ePaletteB${suffix}`, label: "E2E Palette B · other type" };
    const unresolved = { key: `E2ePaletteC${suffix}`, label: "E2E Palette C · subtype only" };
    const initialColor = "#345678";
    const concurrentColor = "#765432";
    const technology = "#4f9132";
    const business = "#a99a1b";
    const created: string[] = [];
    const preview = (dialog: Locator, direction: "before" | "after", name: string) =>
      dialog.getByRole("img", exact(t(`admin:metamodel.archimate.${direction}`, { name })));
    const colors = async () => {
      const rows = await types(request);
      return [stale, clean, unresolved].map(({ key }) => rows.find((row) => row.key === key)?.color);
    };
    const staleCalls = typeWrites(page, stale.key);
    const cleanCalls = typeWrites(page, clean.key);
    const unresolvedCalls = typeWrites(page, unresolved.key);
    try {
      for (const data of [
        {
          ...stale,
          archimate_element: "business-actor",
          archimate_shape_choice: {
            archimate_version: "3.2",
            subtype_key: null,
            element_key: "Node",
            expected_default_mapping_id: null,
          },
        },
        { ...clean, archimate_element: "node" },
        {
          ...unresolved,
          subtypes: [{ key: "child", label: "Synthetic child", archimate_element: "business-actor" }],
        },
      ]) {
        await json(
          await request.post("/api/v1/metamodel/types", { data: { ...data, color: initialColor } }),
        );
        created.push(data.key);
      }
      // Narrow the batch preview to these three real types so Apply only writes synthetic records.
      await page.route("**/api/v1/metamodel/types?include_hidden=true", async (route) => {
        const response = await route.fetch();
        const rows = (await response.json()) as CardType[];
        await route.fulfill({ response, json: rows.filter((row) => created.includes(row.key)) });
      });
      const dialog = await openPalette(page);
      await expect(profile(dialog, "3.2")).toHaveAttribute("aria-pressed", "true");
      await expect(preview(dialog, "after", stale.label)).toHaveAttribute("title", technology);
      await expect(dialog.getByRole("alert")).toContainText(
        t("admin:metamodel.archimate.skippedTypes", { count: 2 }),
      );
      await captureProfile(page, info, "T04-palette-source-32", dialog);

      await profile(dialog, "4.0").click();
      await expect(preview(dialog, "after", stale.label)).toHaveAttribute("title", business);
      await expect(preview(dialog, "after", clean.label)).toHaveAttribute("title", technology);
      await expect(preview(dialog, "after", unresolved.label)).toHaveCount(0);
      await expect(dialog.getByRole("alert")).toContainText(
        t("admin:metamodel.archimate.skippedTypes", { count: 1 }),
      );
      await captureProfile(page, info, "T04-palette-source-40-unresolved", dialog);
      expect([staleCalls, cleanCalls, unresolvedCalls]).toEqual([[], [], []]);
      expect(await colors()).toEqual([initialColor, initialColor, initialColor]);

      await json(
        await request.patch(`/api/v1/metamodel/types/${stale.key}`, {
          data: { color: concurrentColor },
        }),
      );
      const rejected = page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === `/api/v1/metamodel/types/${stale.key}` &&
          response.request().method() === "PATCH",
      );
      await dialog
        .getByRole("button", exact(t("admin:metamodel.archimate.applyCount", { count: 2 })))
        .click();
      const conflict = await rejected;
      expect(conflict.status()).toBe(409);
      expect(await conflict.json()).toMatchObject({ detail: "type_color_changed" });
      const warning = dialog
        .getByRole("alert")
        .filter({ hasText: t("admin:metamodel.archimate.colorConflict") });
      await expect(warning).toContainText(stale.label);
      await expect(preview(dialog, "before", stale.label)).toHaveAttribute("title", concurrentColor);
      await expect(preview(dialog, "after", clean.label)).toHaveCount(0);
      expect(await colors()).toEqual([concurrentColor, technology, initialColor]);
      expect(staleCalls).toEqual([
        { kind: "type", body: { color: business, expected_color: initialColor } },
      ]);
      expect(cleanCalls).toEqual([
        { kind: "type", body: { color: technology, expected_color: initialColor } },
      ]);
      await captureProfile(page, info, "T04-palette-conflict-refreshed", dialog);

      await dialog
        .getByRole("button", exact(t("admin:metamodel.archimate.applyCount", { count: 1 })))
        .click();
      await expect(dialog).toBeHidden();
      expect(staleCalls[1]).toEqual({
        kind: "type",
        body: { color: business, expected_color: concurrentColor },
      });
      expect(cleanCalls).toHaveLength(1);
      expect(unresolvedCalls).toHaveLength(0);
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(page.getByRole("paragraph").filter({ hasText: stale.label })).toBeVisible();
      expect(await colors()).toEqual([business, technology, initialColor]);
      await captureProfile(page, info, `T04-palette-persisted-${mode}`, page.getByRole("paragraph").filter({ hasText: stale.label }));
    } finally {
      for (const key of created) {
        expect(
          (await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok(),
        ).toBeTruthy();
      }
    }
  });
}

for (const mode of ["light", "dark"] as const) {
  test(`mixed role drafts require a decision and a separate save of both profile drafts in ${mode}`, async ({
    page,
    request,
  }, info) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    requireDisposableStack();
    test.setTimeout(180_000);
    const suffix = randomUUID().slice(0, 8);
    const key = `E2eRole${suffix}`;
    const name = "E2E Role Draft";
    const role = "Synthetic Data Steward";
    const roleKey = "syntheticDataSteward";
    const description = "Synthetic metamodel description";
    const typeUrl = `/api/v1/metamodel/types/${key}`;
    const roleUrl = `${typeUrl}/stakeholder-roles`;
    const objects = await json<EnterpriseObject[]>(
      await request.get("/api/v1/metamodel/enterprise-objects"),
    );
    const nodeName = objects.find((object) => object.key === "Node")!.name;
    const calls = typeWrites(page, key);
    const order = () => calls.map(({ kind }) => kind);
    const invalidMessage = t("admin:metamodel.stakeholderPanel.failedToCreate");
    const roleFailure = "E2E role temporarily unavailable";
    await json(await request.post("/api/v1/metamodel/types", { data: { key, label: name } }));
    try {
      let drawer = await openType(page, name);
      const properties = () =>
        drawer.getByRole("tab", exact(t("admin:metamodel.typeDrawer.tabMain")));
      const stakeholders = () =>
        drawer.getByRole("tab", exact(t("admin:metamodel.stakeholderPanel.title")));
      const typeDescription = () =>
        drawer.getByRole("textbox", {
          name: new RegExp(`^${t("admin:metamodel.typeDrawer.description")} `),
        });
      const addRole = () =>
        drawer.getByRole("button", exact(t("admin:metamodel.stakeholderPanel.addRole")));
      const roleLabel = () =>
        drawer.getByRole("textbox", exact(t("admin:metamodel.stakeholderPanel.labelLabel")));
      const roleKeyField = () =>
        drawer.getByRole("textbox", exact(t("admin:metamodel.stakeholderPanel.keyLabel")));
      const saveHeader = () =>
        drawer.getByRole("button", { name: t("common:actions.save"), exact: true }).click();
      const prompt = () =>
        page.getByRole("dialog", exact(t("admin:metamodel.archimate.roleQuestion", { role })));
      const saveRole = () =>
        prompt()
          .getByRole("button", exact(t("admin:metamodel.archimate.saveRole")))
          .click();

      await typeDescription().fill(description);
      await choose(page, drawer, nodeName);
      await profile(drawer, "4.0").click();
      await choose(page, drawer, drawShapeName("business-actor"), drawShapeLabel());
      await profile(drawer, "3.2").click();
      await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(nodeName);
      const callsAfterSwitch = order();
      await stakeholders().click();
      await addRole().click();
      await roleLabel().fill(role);
      await roleKeyField().fill("");
      await saveHeader();
      await expect(prompt().getByRole("button", exact(t("common:actions.cancel")))).toBeFocused();
      await captureProfile(page, info, "T04-role-decision", prompt());
      await prompt()
        .getByRole("button", exact(t("common:actions.cancel")))
        .click();
      await expect(prompt()).toBeHidden();
      await expect(roleLabel()).toHaveValue(role);
      expect(order()).toEqual([]);

      await saveHeader();
      await saveRole();
      await expect(prompt()).toBeHidden();
      const invalid = drawer.getByRole("alert").filter({ hasText: invalidMessage });
      await expect(invalid).toBeVisible();
      await expect(roleKeyField()).toHaveValue("");
      await expect(roleLabel()).toHaveValue(role);
      await captureProfile(page, info, "T04-role-invalid", invalid);
      expect(order()).toEqual([]);

      await saveHeader();
      await prompt()
        .getByRole("button", exact(t("admin:metamodel.archimate.discardRole")))
        .click();
      await expect(prompt()).toBeHidden();
      await expect(properties()).toHaveAttribute("aria-selected", "true");
      await expect(typeDescription()).toHaveValue(description);
      await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(nodeName);
      await profile(drawer, "4.0").click();
      await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
        drawShapeName("business-actor"),
      );
      await captureProfile(page, info, "T04-role-discard-type-drafts-retained", drawer);
      await stakeholders().click();
      await expect(roleLabel()).toHaveCount(0);
      expect(order()).toEqual([]);

      await addRole().click();
      await roleLabel().fill(role);
      await roleKeyField().fill(roleKey);
      await page.route(`**${roleUrl}`, (route) =>
        route.request().method() === "POST"
          ? route.fulfill({ status: 503, json: { detail: roleFailure } })
          : route.fallback(),
      );
      await saveHeader();
      await saveRole();
      const roleError = drawer.getByRole("alert").filter({ hasText: roleFailure });
      await expect(roleError).toBeVisible();
      await expect(roleLabel()).toHaveValue(role);
      await captureProfile(page, info, "T04-role-save-error", roleError);
      expect(order()).toEqual(["role"]);
      await page.unroute(`**${roleUrl}`);

      calls.length = 0;
      await saveHeader();
      await saveRole();
      await expect(properties()).toHaveAttribute("aria-selected", "true");
      await expect(typeDescription()).toHaveValue(description);
      const callsAfterRole = order();
      expect(calls[0]?.body).toMatchObject({ key: roleKey, label: role });
      expect(await json(await request.get(`${roleUrl}/${roleKey}`))).toMatchObject({ label: role });
      expect((await types(request)).find((type) => type.key === key)?.archimate_element).toBeNull();

      await page.route(`**${typeUrl}`, (route) =>
        route.request().method() === "PATCH"
          ? route.fulfill({ status: 409, json: { detail: "mapping_changed: 4.0 type" } })
          : route.fallback(),
      );
      await profile(drawer, "3.2").click();
      await saveHeader();
      const typeConflict = drawer
        .getByRole("alert")
        .filter({ hasText: t("admin:metamodel.archimate.conflict") });
      await expect(typeConflict).toBeVisible();
      await expect(profile(drawer, "4.0")).toHaveAttribute("aria-pressed", "true");
      await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toBeFocused();
      await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
        drawShapeName("business-actor"),
      );
      await expect(typeDescription()).toHaveValue(description);
      await captureProfile(page, info, "T04-type-conflict-after-role-saved", typeConflict);
      await profile(drawer, "3.2").click();
      await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(nodeName);
      expect(await json(await request.get(`${roleUrl}/${roleKey}`))).toMatchObject({ label: role });
      await page.unroute(`**${typeUrl}`);

      await save(page, drawer, key);
      const callsAfterRetry = order();
      expect([callsAfterSwitch, callsAfterRole, callsAfterRetry]).toEqual([
        [],
        ["role"],
        ["role", "type", "type"],
      ]);
      const combined = {
        description,
        archimate_element: "business-actor",
        archimate_shape_choice: { element_key: "Node", expected_default_mapping_id: null },
        expected_mappings: {
          "3.2": { type: { default_mapping_id: null } },
          "4.0": { type: { archimate_element: null } },
        },
      };
      expect(calls[1]?.body).toMatchObject(combined);
      expect(calls[2]?.body).toMatchObject(combined);

      drawer = await openType(page, name);
      await expect(typeDescription()).toHaveValue(description);
      await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(nodeName);
      await profile(drawer, "4.0").click();
      await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(
        drawShapeName("business-actor"),
      );
      await captureProfile(page, info, "T04-type-both-profiles-saved", drawer);
      await stakeholders().click();
      await expect(drawer.getByText(role, { exact: true })).toBeVisible();
      await captureProfile(page, info, "T04-role-persisted", drawer, {
        reveal: async () => {
          const saveButton = drawer.getByRole("button", { name: t("common:actions.save"), exact: true });
          const required = drawer.getByRole("checkbox", { name: t("admin:metamodel.stakeholderPanel.required"), exact: true });
          await expect(saveButton).toBeInViewport({ ratio: 1 });
          expect(await required.count()).toBeGreaterThan(0);
          for (const control of await required.all()) {
            // MUI's transparent input extends beyond the visible switch; its real label is the hit target.
            await expect.poll(() => control.evaluate((input) => {
              const label = input.closest("label");
              if (!label) return false;
              const bounds = label.getBoundingClientRect();
              const dialog = input.closest('[role="dialog"]')!.getBoundingClientRect();
              return bounds.left >= Math.max(0, dialog.left) && bounds.right <= Math.min(innerWidth, dialog.right) &&
                bounds.top >= Math.max(0, dialog.top) && bounds.bottom <= Math.min(innerHeight, dialog.bottom);
            })).toBe(true);
            await control.click({ trial: true });
          }
          for (const label of await drawer.getByText(t("admin:metamodel.stakeholderPanel.required"), { exact: true }).all()) {
            await expect(label).toBeInViewport({ ratio: 1 });
          }
        },
      });
    } finally {
      expect((await request.delete(`${typeUrl}?delete_cards=true`)).ok()).toBeTruthy();
    }
  });
}

test("relation mapping preserves native Access direction and saves independent Draw.io CRUD", async ({
  page,
  request,
}, info) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const suffix = randomUUID().slice(0, 8);
  const source = {
    key: `E2eRelSource${suffix}`,
    label: "E2E Application",
    archimate_element: "application-component",
  };
  const target = {
    key: `E2eRelTarget${suffix}`,
    label: "E2E Data",
    archimate_element: "data-object",
  };
  const key = `E2eRelation${suffix}`;
  const url = `/api/v1/metamodel/relation-types/${key}`;
  const created: string[] = [];
  let relationCreated = false;
  try {
    for (const data of [source, target]) {
      await json(await request.post("/api/v1/metamodel/types", { data }));
      created.push(data.key);
    }
    await json(
      await request.post("/api/v1/metamodel/relation-types", {
        data: {
          key,
          label: "reads fixture data",
          reverse_label: "is read by fixture",
          source_type_key: source.key,
          target_type_key: target.key,
          archimate_type: "Access",
          archimate_access: "Read",
          archimate_reversed: true,
          archimate_relationship: "assignment",
        },
      }),
    );
    relationCreated = true;
    const openRelation = async () => {
      const drawer = await openType(page, source.label);
      await drawer.getByRole("tab", exact(t("admin:metamodel.typeDrawer.relations"))).click();
      await drawer.getByRole("button", exact(t("common:actions.edit"))).click();
      return page.getByRole("dialog", exact(t("admin:metamodel.editRelationType")));
    };
    const dialog = await openRelation();
    const relationship = (label: string) => dialog.getByLabel(t(label), { exact: true });
    const mode = () => relationship("admin:metamodel.relationsMapping.archimateAccess");
    const setOption = async (control: Locator, label: string) => {
      await control.click();
      await page.getByRole("option", { name: t(label), exact: true }).click();
    };
    const nativeInverse = dialog.getByRole(
      "checkbox",
      exact(t("admin:metamodel.relationsMapping.archimateReversed")),
    );
    await expect(profile(dialog, "3.2")).toHaveAttribute("aria-pressed", "true");
    await expect(nativeInverse).toBeDisabled();
    await expect(nativeInverse).not.toBeChecked();
    await expect(
      dialog.getByText(`${source.label} ← ${target.label}`, { exact: true }),
    ).toBeVisible();
    const canonical = dialog.getByText(t("admin:metamodel.archimate.canonical"), { exact: true });
    await expect(canonical).toBeVisible();
    await captureProfile(page, info, "T04-relation-32-native-access", canonical, {
      reveal: () => canonical.scrollIntoViewIfNeeded(),
    });
    await setOption(mode(), "archimate:access.Write");

    await profile(dialog, "4.0").click();
    const drawRelationship = relationship("admin:metamodel.archimate.relationship");
    await expect(drawRelationship).toHaveText(t("common:archimate.relationships.assignment"));
    await expect(mode()).toHaveCount(0);
    const ownership = dialog.getByText(t("admin:metamodel.archimate.ownership"), { exact: true });
    await expect(ownership).toBeVisible();
    await captureProfile(page, info, "T04-relation-40-assignment", ownership, {
      reveal: () => ownership.scrollIntoViewIfNeeded(),
    });
    await setOption(drawRelationship, "common:archimate.relationships.access");
    await setOption(mode(), "admin:metamodel.archimate.crud");
    const simulated = dialog.getByRole("group", {
      name: t("admin:metamodel.archimate.simulation"),
      exact: true,
    });
    await expect(simulated).toBeVisible();
    await expect(ownership).toBeVisible();
    await dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.inverse"))).check();
    await expect(
      dialog.getByText(`${target.label} ← ${source.label}`, { exact: true }),
    ).toBeVisible();
    await captureProfile(page, info, "T04-relation-40-simulated-crud", simulated, {
      reveal: () => simulated.scrollIntoViewIfNeeded(),
    });
    await profile(dialog, "3.2").click();
    await expect(mode()).toHaveText(t("archimate:access.Write"));
    expect(await json(await request.get(url))).toMatchObject({
      archimate_access: "Read",
      archimate_reversed: true,
      archimate_relationship: "assignment",
    });

    const patched = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === url && response.request().method() === "PATCH",
    );
    await dialog.getByRole("button", exact(t("common:actions.save"))).click();
    const result = await patched;
    await savedResponse(Promise.resolve(result));
    const mapping = {
      archimate_access: "Write",
      archimate_relationship: "access",
      archimate_access_mode: "crud",
      archimate_inverse: true,
    };
    expect(result.request().postDataJSON()).toMatchObject(mapping);
    expect(result.request().postDataJSON()).not.toHaveProperty("archimate_reversed");
    await expect(dialog).toBeHidden();
    await openRelation();
    await expect(mode()).toHaveText(t("archimate:access.Write"));
    await profile(dialog, "4.0").click();
    await expect(simulated).toBeVisible();
    await expect(
      dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.inverse"))),
    ).toBeChecked();
    expect(await json(await request.get(url))).toMatchObject({
      ...mapping,
      archimate_reversed: true,
    });
  } finally {
    if (relationCreated) expect((await request.delete(url)).ok()).toBeTruthy();
    for (const typeKey of created) {
      expect(
        (await request.delete(`/api/v1/metamodel/types/${typeKey}?delete_cards=true`)).ok(),
      ).toBeTruthy();
    }
  }
});


test("metamodel administrator saves Draw.io 4.0 type and subtype shapes while Studio 3.2 is off", async ({ page, request }, info) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const key = `E2eStudioOff${randomUUID().replaceAll("-", "").slice(0, 8)}`;
  const name = `E2E Studio off ${key}`;
  const childLabel = "Studio off child";
  const nativeReads: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (request.method() === "GET" && ["/api/v1/metamodel/enterprise-objects", "/api/v1/metamodel/archimate-ldv/scopes"].includes(path)) nativeReads.push(path);
  });
  await page.route("**/api/v1/settings/bootstrap", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), archimate_enabled: false } });
  });
  await page.route("**/api/v1/settings/archimate-enabled", (route) => route.fulfill({ json: { enabled: false } }));
  const calls = typeWrites(page, key);
  await json(await request.post("/api/v1/metamodel/types", {
    data: { key, label: name, subtypes: [{ key: "child", label: childLabel }] },
  }));
  const open = async () => {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("paragraph").filter({ hasText: new RegExp(`^${name}$`) }).click();
    return page.getByRole("dialog");
  };
  const onlyDrawio = async (form: Locator) => {
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toHaveCount(0);
    await expect(profile(form, "3.2")).toHaveCount(0);
    await expect(form.getByRole("combobox", exact(drawShapeLabel()))).toBeEnabled();
  };
  try {
    let drawer = await open();
    await onlyDrawio(drawer);
    await choose(page, drawer, drawShapeName("data-object"), drawShapeLabel());
    await save(page, drawer, key);
    expect(calls.at(-1)?.body).toMatchObject({ archimate_element: "data-object", expected_mappings: { "4.0": expect.any(Object) } });
    expect(calls.at(-1)?.body).not.toHaveProperty("archimate_shape_choice");
    drawer = await open();
    await onlyDrawio(drawer);
    await expect(drawer.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(drawShapeName("data-object"));
    await captureProfile(page, info, "studio-off-type-drawio-4-persisted", drawer);
    await drawer.getByRole("button", { name: new RegExp(`${childLabel} \\(`) }).click();
    let child = page.getByRole("dialog", exact(t("admin:metamodel.typeDrawer.subtypeTemplate", { name: childLabel })));
    await onlyDrawio(child);
    await choose(page, child, drawShapeName("application-component"), drawShapeLabel());
    await save(page, child, key);
    await expect(child).toBeHidden();
    expect(calls.at(-1)?.body).toMatchObject({ subtypes: [expect.objectContaining({ key: "child", archimate_element: "application-component" })], expected_mappings: { "4.0": expect.any(Object) } });
    expect(calls.at(-1)?.body).not.toHaveProperty("archimate_shape_choice");
    drawer = await open();
    await drawer.getByRole("button", { name: new RegExp(`${childLabel} \\(`) }).click();
    child = page.getByRole("dialog", exact(t("admin:metamodel.typeDrawer.subtypeTemplate", { name: childLabel })));
    await onlyDrawio(child);
    await expect(child.getByRole("combobox", exact(drawShapeLabel()))).toHaveValue(drawShapeName("application-component"));
    await captureProfile(page, info, "studio-off-subtype-drawio-4-persisted", child);
    expect(nativeReads).toEqual([]);
  } finally {
    expect((await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok()).toBeTruthy();
  }
});
