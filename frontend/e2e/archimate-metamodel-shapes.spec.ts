import { captureProfile, profileLocale, profileName, watchVersion4 } from "./archimate-profile-support";
import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page, Response } from "@playwright/test";
import type { ArchimateLdvScope, CardType, EnterpriseObject } from "../src/types";
import { expect, gotoApp, test, VIEWER_STORAGE_STATE, BASE_URL, STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

async function savedResponse(pending: Promise<Response>) {
  const response = await pending;
  expect(response.ok(), await response.text()).toBeTruthy();
}

const shapeLabel = () => t("admin:metamodel.archimateShape.label");
const exact = (name: string) => ({ name: new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$"), exact: false });
test.use({ actionTimeout: 20_000 });

async function types(request: APIRequestContext) {
  return json<CardType[]>(await request.get("/api/v1/metamodel/types"));
}
async function scope(request: APIRequestContext, key: string, subtype: string | null) {
  const rows = await json<ArchimateLdvScope[]>(await request.get("/api/v1/metamodel/archimate-ldv/scopes"));
  return rows.find((row) => row.card_type_key === key && row.card_subtype_key === subtype);
}
async function choose(page: Page, form: Locator, name: string) {
  const picker = form.getByRole("combobox", exact(shapeLabel())).last();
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
    .getByRole("button", exact(t("reports:dependency.createDiagramArchimate"))).click();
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

test("shaded palette preview cancels without writes, applies persisted colours and restores a built-in", async ({ page, request }) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const original = await types(request);
  const builtIn = original.find((type) => type.key === "Application" && type.default_color)!;
  const palette = async (preset: "archimate" | "default") => {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("button", exact(t("admin:metamodel.archimate.more"))).click();
    await page.getByRole("menuitem", exact(t(`admin:metamodel.archimate.${preset === "archimate" ? "applyColours" : "restoreColours"}`))).click();
    return page.getByRole("dialog");
  };
  try {
    let dialog = await palette("archimate");
    await dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.shadeLayers"))).check();
    const after = dialog.getByRole("img", exact(t("admin:metamodel.archimate.after", { name: builtIn.label })));
    await expect(after).toBeVisible();
    const expectedColor = await after.getAttribute("title");
    const count = await dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList"))).getByRole("listitem").count();
    await dialog.getByRole("button", exact(t("common:actions.cancel"))).click();
    expect((await types(request)).map(({ key, color }) => ({ key, color }))).toEqual(original.map(({ key, color }) => ({ key, color })));
    dialog = await palette("archimate");
    await dialog.getByRole("checkbox", exact(t("admin:metamodel.archimate.shadeLayers"))).check();
    await dialog.getByRole("button", exact(t("admin:metamodel.archimate.applyCount", { count }))).click();
    await expect(dialog).toBeHidden({ timeout: 60_000 });
    await page.reload({ waitUntil: "domcontentloaded" });
    expect((await types(request)).find((type) => type.key === builtIn.key)!.color).toBe(expectedColor);
    const appliedType = await openType(page, builtIn.label);
    await expect(appliedType.getByRole("paragraph").filter({ hasText: new RegExp(`^${expectedColor}$`) })).toBeVisible();
    dialog = await palette("default");
    await expect(dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList")))).toBeVisible();
    const restoreCount = await dialog.getByRole("list", exact(t("admin:metamodel.archimate.changesList"))).getByRole("listitem").count();
    await expect(dialog.getByRole("img", exact(t("admin:metamodel.archimate.after", { name: builtIn.label })))).toHaveAttribute("title", builtIn.default_color!);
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


test("3.2 preferences survive the 4.0 preview", async ({ page, request }, info) => {
  requireDisposableStack();
  test.setTimeout(240_000);
  const version4Requests = watchVersion4(page);
  const key = `E2eProfile${randomUUID().replaceAll("-", "").slice(0, 8)}`;
  const name = `E2E Profile ${key}`;
  const objects = await json<EnterpriseObject[]>(await request.get("/api/v1/metamodel/enterprise-objects"));
  const objectName = (element: string) => objects.find((object) => object.key === element)!.name;
  const version = (form: Locator, value: string) => form.getByRole("group", exact(t("archimate:version.label"))).getByRole("button", { name: value, exact: true });
  const pending = () => page.getByRole("dialog", exact(t("archimate:version.discardTitle")));
  let created = false;
  try {
    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("button", exact(t("admin:metamodel.newType"))).click();
    const form = page.getByRole("dialog", exact(t("admin:metamodel.createCardType")));
    await form.getByRole("textbox", exact(t("admin:metamodel.keyLabel"))).fill(key);
    await form.getByRole("textbox", exact(t("common:labels.name"))).fill(name);
    await version(form, "4.0").click();
    await expect(form.getByText(t("archimate:version.catalogPending"), { exact: true })).toBeVisible();
    await expect(form.getByRole("combobox", exact(shapeLabel()))).toHaveCount(0);
    await captureProfile(page, info, "M1-new-type-4-preview", form);
    await version(form, "3.2").click();
    await choose(page, form, objectName("Node"));
    const posted = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/metamodel/types") && response.request().method() === "POST");
    await form.getByRole("button", exact(t("common:actions.create"))).click();
    await savedResponse(posted);
    created = true;
    await expect(form).toBeHidden();
    let drawer = await openType(page, name);
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await captureProfile(page, info, "M1-type-32-saved", drawer);
    await choose(page, drawer, objectName("Device"));
    await version(drawer, "4.0").click();
    await expect(pending()).toBeVisible();
    await expect(pending().getByRole("button", exact(t("archimate:version.keepEditing")))).toBeFocused();
    await captureProfile(page, info, "M1-pending-confirmation", pending());
    await pending().getByRole("button", exact(t("archimate:version.keepEditing"))).click();
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Device"));
    await version(drawer, "4.0").click();
    await pending().getByRole("button", exact(t("archimate:version.discardSwitch"))).click();
    await expect(version(drawer, "4.0")).toHaveAttribute("aria-pressed", "true");
    await version(drawer, "3.2").click();
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await choose(page, drawer, objectName("Device"));
    await save(page, drawer, key);
    drawer = await openType(page, name);
    await expect(drawer.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Device"));
    await drawer.getByRole("button", exact(t("admin:metamodel.typeDrawer.addSubtype"))).click();
    await drawer.getByRole("textbox", { name: new RegExp(`^${t("admin:metamodel.typeDrawer.key")}`) }).fill("child");
    await drawer.getByRole("textbox", exact(t("admin:metamodel.typeDrawer.label"))).fill("Profile child");
    await choose(page, drawer, objectName("Node"));
    const patched = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith(`/metamodel/types/${key}`) && response.request().method() === "PATCH");
    await drawer.getByRole("button", exact(t("common:actions.add"))).click();
    await savedResponse(patched);
    await version(drawer, "4.0").click();
    await drawer.getByRole("button", { name: /Profile child \(/ }).click();
    let child = page.getByRole("dialog", exact(t("admin:metamodel.typeDrawer.subtypeTemplate", { name: "Profile child" })));
    await expect(version(child, "4.0")).toHaveAttribute("aria-pressed", "true");
    await captureProfile(page, info, "M2-subtype-inherited-4-preview", child);
    await version(child, "3.2").click();
    await expect(child.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    await choose(page, child, objectName("Device"));
    await save(page, child, key);
    await expect(child).toBeHidden();
    await expect(version(drawer, "4.0")).toHaveAttribute("aria-pressed", "true");
    await version(drawer, "3.2").click();
    child = await subtypeForm(page, drawer, "Profile child");
    await expect(child.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Device"));
    await captureProfile(page, info, "M2-subtype-32-saved", child);
    await version(child, "4.0").click();
    await child.getByRole("button", exact(t("common:actions.cancel"))).click();
    await expect(version(drawer, "3.2")).toHaveAttribute("aria-pressed", "true");

    // Both All and exact-subtype preferences written in the form are visible in Mapping,
    // then edits in Mapping must round-trip back to those same two forms.
    for (const [subtype, subtypeLabel] of [[null, t("admin:metamodel.cardMappingAllSubtypes")], ["child", "Profile child"]] as const) {
      await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
      await page.getByRole("row").filter({ has: page.getByRole("button", exact(objectName("Device"))) })
        .getByRole("button", exact(t("admin:metamodel.cardMappingExpandLabel"))).click();
      const cell = page.getByRole("cell").filter({ has: page.getByRole("paragraph").filter({ hasText: `${name} — ${subtypeLabel}` }) });
      const associationLabel = `${name} — ${subtypeLabel}`;
      await expect(cell.getByRole("paragraph").filter({ hasText: associationLabel })).toHaveText(associationLabel);
      const labels = await cell.getByRole("paragraph").filter({ hasText: " — " }).allTextContents();
      const associationIndex = labels.indexOf(associationLabel);
      expect(associationIndex, `preference association ${associationLabel}`).toBeGreaterThanOrEqual(0);
      await cell.getByRole("button", exact(t("admin:metamodel.ldvEditDefault"))).nth(associationIndex).click();
      const select = page.getByRole("combobox", exact(t("admin:metamodel.ldvDefaultShape")));
      await expect(select).toContainText(objectName("Device"));
      await select.click();
      await page.getByRole("option", exact(objectName("Node"))).click();
      await page.getByRole("button", { name: "4.0", exact: true }).click();
      await expect(pending()).toBeVisible();
      await pending().getByRole("button", exact(t("archimate:version.keepEditing"))).click();
      await expect(select).toContainText(objectName("Node"));
      const saved = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/archimate-ldv/default") && response.request().method() === "PUT");
      await page.getByRole("button", exact(t("admin:metamodel.ldvSaveDefault"))).click();
      await savedResponse(saved);
      await captureProfile(page, info, `M3-mapping-${subtype ?? "all"}-saved`, page.getByRole("button", { name: "4.0", exact: true }));
      const row = (await scope(request, key, subtype))!;
      expect(row.candidates.find((candidate) => candidate.mapping_id === row.default_mapping_id)?.element_type).toBe("Node");
      drawer = await openType(page, name);
      const reopened = subtype ? await subtypeForm(page, drawer, "Profile child") : drawer;
      await expect(reopened.getByRole("combobox", exact(shapeLabel()))).toHaveValue(objectName("Node"));
    }
    await gotoApp(page, "/admin/metamodel?tab=architectureStudio");
    await page.getByRole("button", { name: "4.0", exact: true }).click();
    await expect(page.getByText(t("archimate:version.catalogPending"), { exact: true })).toBeVisible();
    await captureProfile(page, info, "M3-mapping-4-preview", page.getByText(t("archimate:version.catalogPending"), { exact: true }));
    await page.getByRole("tab", exact(t("admin:metamodel.tabs.architectureStudioSub.viewpointCatalog"))).click();
    await expect(page.getByRole("button", { name: "4.0", exact: true })).toHaveAttribute("aria-pressed", "true");
    await captureProfile(page, info, "M4-catalog-4-preview", page.getByText(t("archimate:version.catalogPending"), { exact: true }));
    await page.getByRole("button", exact(t("archimate:version.return32"))).click();
    await expect(page.getByRole("table")).toBeVisible();
    await captureProfile(page, info, "M4-catalog-32", page.getByRole("table"));
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: "3.2", exact: true })).toHaveAttribute("aria-pressed", "true");
    expect(version4Requests).toHaveLength(0);
  } finally {
    if (created) expect((await request.delete(`/api/v1/metamodel/types/${key}?delete_cards=true`)).ok()).toBeTruthy();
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
