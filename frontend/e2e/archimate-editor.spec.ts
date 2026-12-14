/**
 * The ArchiMate sandbox and editor (diagram-js): with the module enabled through the API, an admin
 * creates a diagram on /admin/architectureStudio, opens it, drops a Business Actor from the palette with the
 * keyboard, names it, sees the autosave land, reloads and finds the element again, then deletes the
 * diagram through the UI. The module flag is put back and the diagram removed by `afterAll`, even
 * when the spec fails half way.
 */
import { blockedCreator, captureProfile, storedProfile, watchVersion4 } from "./archimate-profile-support";
import { json, requireDisposableStack, Scratch } from "./ppm-support";
import { expect, gotoApp, test, BASE_URL, STORAGE_STATE } from "./fixtures";
import { t } from "./i18n";
import { createReviewedDependency, exchangeContents, exportExchange, nativeDependencyGraph, reimportExchange } from "./native-dependency-support";

test.describe.configure({ mode: "serial" });

test.describe("ArchiMate editor", () => {
  let wasEnabled = false;
  let diagramId: string | null = null;

  test.beforeAll(async ({ playwright }) => {
    requireDisposableStack();
    const api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    const current = await api.get("/api/v1/settings/archimate-enabled");
    expect(current.ok(), `GET /settings/archimate-enabled answered ${current.status()}`).toBeTruthy();
    wasEnabled = ((await current.json()) as { enabled: boolean }).enabled;
    const enabled = await api.patch("/api/v1/settings/archimate-enabled", { data: { enabled: true } });
    expect(enabled.ok(), `PATCH /settings/archimate-enabled answered ${enabled.status()}`).toBeTruthy();
    await api.dispose();
  });

  test.beforeEach(({ page }) => {
    // The editor's beforeunload guard fires while a change is pending.
    page.on("dialog", (dialog) => dialog.accept().catch(() => {}));
  });

  test.afterAll(async ({ playwright }) => {
    const api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    // Already gone when the spec reached its last step; a 404 here is fine.
    if (diagramId) await api.delete(`/api/v1/diagrams/${diagramId}`);
    await api.patch("/api/v1/settings/archimate-enabled", { data: { enabled: wasEnabled } });
    await api.dispose();
  });

  test("a reviewed report snapshot exports and reimports native types, layout, connections and real card links", async ({ page, request }) => {
    test.setTimeout(120_000);
    const graph = await nativeDependencyGraph(request);
    try {
      await gotoApp(page, `/reports/dependencies?center=${graph.hardwareId}`);
      const saved = await createReviewedDependency(page, request, graph, `E2E report snapshot ${Date.now().toString(36)}`);
      const exported = await exportExchange(page);
      expect(await exchangeContents(page, exported)).toEqual(saved.contents);
      await reimportExchange(page, exported);
      expect(await exchangeContents(page, await exportExchange(page))).toEqual(saved.contents);
    } finally {
      await graph.dispose();
    }
  });

  test("creates a diagram, drops a Business Actor, saves, reloads and deletes it", async ({ page }) => {
    const name = `E2E ArchiMate ${Date.now().toString(36)}`;
    const actorName = `Customer ${Date.now().toString(36)}`;
    const actor = page.getByRole("img", { name: new RegExp(`^${actorName}(?: —|$)`) });

    await gotoApp(page, "/admin/architectureStudio");
    await expect(page.getByRole("heading", { name: t("archimate:sandbox.title") })).toBeVisible();
    await expect(page.getByText(t("archimate:trademark"))).toBeVisible();

    // Create: name the diagram, pick a Viewpoint that allows a Business Actor
    // ("Organization"), then start from its blank card.
    await page.getByRole("button", { name: t("archimate:sandbox.newDiagram") }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel(t("archimate:sandbox.name")).fill(name);
    await dialog.getByRole("combobox").click();
    await page.getByRole("option", { name: "Organization", exact: true }).click();
    await dialog.getByText(t("diagrams:archimatePicker.blank")).click();
    await page.waitForURL(/\/admin\/architectureStudio\/[^/]+$/);
    diagramId = page.url().split("/").pop() ?? null;
    expect(diagramId, "the id in the editor URL").toBeTruthy();

    // Drop a Business Actor from the palette with the keyboard (Enter on the focused entry), name it
    // in the label box that opens, and confirm with Enter.
    await expect(page.locator(".djs-container")).toBeVisible();
    await expect(page.locator(".djs-palette")).toBeVisible();
    const saved = page.waitForResponse(
      (r) =>
        r.url().includes(`/api/v1/diagrams/${diagramId}`) &&
        r.request().method() === "PATCH" &&
        (r.request().postData() ?? "").includes(actorName),
      { timeout: 30_000 },
    );
    await page.locator('.archimate-palette-entry[data-archimate-type="BusinessActor"]').press("Enter");
    const labelBox = page.locator(".djs-direct-editing-content");
    await expect(labelBox).toBeVisible();
    await page.keyboard.type(actorName);
    await page.keyboard.press("Enter");
    await expect(actor).toBeVisible();

    // The autosave PATCHes the Exchange XML, then the toolbar reads Saved.
    const response = await saved;
    expect(response.ok(), `PATCH /diagrams answered ${response.status()}`).toBeTruthy();
    await expect(page.getByRole("status").filter({ hasText: t("archimate:status.saved") })).toBeVisible();

    // The element survives a reload (it was read back from the server).
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(actor).toBeVisible();

    // Back to the list, then delete through the confirm dialog.
    await page.getByRole("button", { name: t("archimate:toolbar.back") }).click();
    await page.waitForURL(/\/admin\/architectureStudio$/);
    const row = page.getByRole("listitem").filter({ hasText: name });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: t("archimate:sandbox.delete") }).click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: t("archimate:sandbox.delete") })
      .click();
    await expect(page.getByText(t("archimate:sandbox.deleted"))).toBeVisible();
    await expect(row).toHaveCount(0);
  });

  for (const [host, url, tab] of [
    ["gallery", "/diagrams", null],
    ["business", "/business-architecture/diagram", "business"],
    ["application", "/application-architecture/diagram", "application"],
    ["technology", "/technology-architecture/diagram", "technology"],
    ["studio", "/admin/architectureStudio", null],
    ["delivery", "/reports/ea-delivery", null],
  ] as const) {
    test.describe(host, () => {
      test("creates and reopens a native 3.2 diagram", async ({ page, request }, info) => {
        requireDisposableStack();
        test.setTimeout(120_000);
        const version4Requests = watchVersion4(page);
        const name = `E2E ${host} profile ${Date.now().toString(36)}`;
        let createdId: string | undefined;
        try {
          await gotoApp(page, url);
          if (host === "delivery") {
            await page.getByRole("button", { name: t("delivery:header.newArtefact"), exact: true }).click();
            await page.getByRole("menuitem", { name: t("delivery:header.newDiagram"), exact: true }).click();
          } else {
            await page.getByRole("button", { name: t(host === "studio" ? "archimate:sandbox.newDiagram" : "diagrams:gallery.newDiagram"), exact: true }).click();
          }
          const form = page.getByRole("dialog");
          const nameInput = form.getByRole("textbox", { name: t(host === "studio" ? "archimate:sandbox.name" : "common:labels.name"), exact: true });
          await nameInput.fill(name);
          if (host !== "studio") {
            await form.getByRole("button", { name: t("diagrams:gallery.diagramTypeArchimate"), exact: true }).click();
            await blockedCreator(form);
            await form.getByRole("button", { name: t("diagrams:gallery.diagramTypeDrawio"), exact: true }).click();
            await expect(form.getByRole("group", { name: t("archimate:version.label"), exact: true })).toHaveCount(0);
            await expect(nameInput).toHaveValue(name);
            await form.getByRole("button", { name: t("diagrams:gallery.diagramTypeArchimate"), exact: true }).click();
          }
          await blockedCreator(form);
          const choices = await json<{ key: string; name: string }[]>(await request.get(tab ? `/api/v1/diagrams/viewpoints-for-tab?tab=${tab}&archimate_version=3.2` : "/api/v1/metamodel/viewpoints?archimate_version=3.2"));
          expect(choices.length).toBeGreaterThan(0);
          const viewpoint = choices.find((choice) => choice.key === (tab === "technology" ? "technology" : tab === "application" ? "application_structure" : "organization")) ?? choices[0];
          await form.getByRole("combobox", { name: t("diagrams:archimatePicker.viewpoint"), exact: true }).fill(viewpoint.name);
          await page.getByRole("option", { name: viewpoint.name, exact: true }).click();
          await expect(form.getByRole("button", { name: t("diagrams:archimatePicker.blank"), exact: true })).toBeVisible();
          await captureProfile(page, info, `M5-${host}-disabled-creator`, form);
          const pending = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/diagrams" && response.request().method() === "POST");
          await form.getByRole("button", { name: t("diagrams:archimatePicker.blank"), exact: true }).press("Enter");
          const response = await pending;
          expect(response.ok(), await response.text()).toBeTruthy();
          const created = await response.json() as { id: string; archimate_version: string; viewpoint_key: string };
          createdId = created.id;
          expect(created.archimate_version).toBe("3.2");
          expect(created.viewpoint_key).toBe(viewpoint.key);
          expect(response.request().postDataJSON().archimate_version).toBe("3.2");
          await page.waitForURL(new RegExp(`/admin/architectureStudio/${created.id}$`));
          await storedProfile(page);
          await page.reload({ waitUntil: "domcontentloaded" });
          const label = await storedProfile(page);
          await expect(page.getByText(name, { exact: true })).toBeVisible();
          await captureProfile(page, info, `M7-${host}-reopened-32`, label);
          expect(version4Requests).toHaveLength(0);
        } finally {
          if (createdId) expect((await request.delete(`/api/v1/diagrams/${createdId}`)).ok()).toBeTruthy();
        }
      });
    });
  }

  test("creator errors preserve name and profile for retry and linked cards survive reopen", async ({ page, request }, info) => {
    requireDisposableStack();
    test.setTimeout(120_000);
    const version4Requests = watchVersion4(page);
    const scratch = new Scratch(request);
    const name = `E2E retry ${Date.now().toString(36)}`;
    let id: string | undefined;
    let fail = true;
    const endpoint = "**/api/v1/diagrams";
    await page.route(endpoint, async (route) => {
      if (route.request().method() === "POST" && fail) {
        fail = false;
        await route.fulfill({ status: 503, json: { detail: "E2E temporary failure" } });
      } else await route.continue();
    });
    try {
      const viewpoints = await json<{ key: string; name: string }[]>(await request.get("/api/v1/metamodel/viewpoints"));
      const viewpoint = viewpoints.find((row) => row.key === "organization")!;
      const suggested = await json<{ card_type_key: string }[]>(await request.get(`/api/v1/diagrams/viewpoints-for-tab/${viewpoint.key}/suggested-cards?archimate_version=3.2`));
      expect(suggested.length).toBeGreaterThan(0);
      const cardName = `E2E linked ${Date.now().toString(36)}`;
      const cardId = await scratch.card(suggested[0].card_type_key, cardName);
      await gotoApp(page, "/diagrams");
      await page.getByRole("button", { name: t("diagrams:gallery.newDiagram"), exact: true }).click();
      const form = page.getByRole("dialog");
      await form.getByRole("textbox", { name: t("common:labels.name"), exact: true }).fill(name);
      await form.getByRole("button", { name: t("diagrams:gallery.diagramTypeArchimate"), exact: true }).click();
      await form.getByRole("combobox", { name: t("diagrams:archimatePicker.viewpoint"), exact: true }).fill(viewpoint.name);
      await page.getByRole("option", { name: viewpoint.name, exact: true }).click();
      await form.getByRole("combobox", { name: t("diagrams:gallery.linkedCards"), exact: true }).fill(cardName);
      await page.getByRole("option", { name: cardName, exact: true }).click();
      await page.keyboard.press("Escape");
      await form.getByRole("button", { name: t("diagrams:archimatePicker.blank"), exact: true }).click();
      await expect(form.getByRole("alert")).toContainText("E2E temporary failure");
      await blockedCreator(form);
      await expect(form.getByRole("textbox", { name: t("common:labels.name"), exact: true })).toHaveValue(name);
      await captureProfile(page, info, "M5-create-error-retry", form);
      const pending = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/diagrams" && response.request().method() === "POST");
      await form.getByRole("button", { name: t("diagrams:archimatePicker.blank"), exact: true }).click();
      const response = await pending;
      expect(response.ok(), await response.text()).toBeTruthy();
      const created = await response.json() as { id: string; archimate_version: string };
      id = created.id;
      expect(created.archimate_version).toBe("3.2");
      await page.waitForURL(new RegExp(`/admin/architectureStudio/${id}$`));
      await page.reload({ waitUntil: "domcontentloaded" });
      await storedProfile(page);
      await expect(page.getByRole("img", { name: new RegExp(`^${cardName}`) })).toBeVisible();
      const stored = await json<{ card_ids: string[] }>(await request.get(`/api/v1/diagrams/${id}`));
      expect(stored.card_ids).toContain(cardId);
      expect(version4Requests).toHaveLength(0);
    } finally {
      await page.unroute(endpoint);
      if (id) await request.delete(`/api/v1/diagrams/${id}`);
      await scratch.dispose();
    }
  });

  test("a real filtered native view retains its 3.2 label without write actions", async ({ page, request }, info) => {
    requireDisposableStack();
    const scratch = new Scratch(request);
    let id: string | undefined;
    let missingId: string | undefined;
    try {
      const visibleName = `E2E visible ${Date.now().toString(36)}`;
      const visible = await scratch.card("ITComponent", visibleName);
      const missing = (await json<{ id: string }>(await request.post("/api/v1/cards", { data: { type: "ITComponent", name: `E2E missing ${Date.now().toString(36)}` } }))).id;
      missingId = missing;
      const node = (key: string, label: string, cardId: string) => `<element identifier="${key}" xsi:type="Device"><name>${label}</name><properties><property propertyDefinitionRef="propid-turboea-cardId"><value>${cardId}</value></property></properties></element>`;
      const xml = `<?xml version="1.0"?><model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="e2e-filtered"><name>E2E filtered</name><elements>${node("visible", visibleName, visible)}${node("hidden", "E2E secret", missing)}</elements><propertyDefinitions><propertyDefinition identifier="propid-turboea-cardId" type="string"><name>turboea:cardId</name></propertyDefinition></propertyDefinitions><views><diagrams><view identifier="view" xsi:type="Diagram"><node identifier="visible-node" xsi:type="Element" elementRef="visible" x="30" y="30" w="160" h="80"/><node identifier="hidden-node" xsi:type="Element" elementRef="hidden" x="250" y="30" w="160" h="80"/></view></diagrams></views></model>`;
      const created = await json<{ id: string; archimate_version: string }>(await request.post("/api/v1/diagrams", { data: { name: "E2E filtered profile", kind: "archimate", viewpoint_key: "technology", data: { format: "archimate-exchange-3.1", xml } } }));
      id = created.id;
      expect(created.archimate_version).toBe("3.2"); // legacy client omitted the field
      await json(await request.delete(`/api/v1/cards/${missing}`));
      missingId = undefined;
      await gotoApp(page, `/admin/architectureStudio/${id}`);
      const image = page.getByRole("img", { name: t("archimate:restricted.title"), exact: true });
      await expect(image).toBeVisible();
      await expect(image).toContainText(visibleName);
      await expect(image).not.toContainText("E2E secret");
      await storedProfile(page);
      await expect(page.getByRole("button", { name: t("archimate:toolbar.save"), exact: true })).toHaveCount(0);
      await expect(page.getByRole("button", { name: t("archimate:toolbar.exportXml"), exact: true })).toHaveCount(0);
      await page.reload({ waitUntil: "domcontentloaded" });
      await storedProfile(page);
      await captureProfile(page, info, "M7-filtered-32", image);
      const filtered = await json<{ native_access: string; archimate_version: string; data?: unknown }>(await request.get(`/api/v1/diagrams/${id}`));
      expect(filtered.native_access).toBe("filtered");
      expect(filtered.archimate_version).toBe("3.2");
      expect(filtered).not.toHaveProperty("data");
    } finally {
      if (missingId) await request.delete(`/api/v1/cards/${missingId}`);
      if (id) await request.delete(`/api/v1/diagrams/${id}`);
      await scratch.dispose();
    }
  });


  test("example loading recovers without linked suggestions and double submission", async ({ page, request }, info) => {
    requireDisposableStack();
    const version4Requests = watchVersion4(page);
    const choices = await json<{ key: string; name: string; examples: { id: string; name: string }[] }[]>(await request.get("/api/v1/metamodel/viewpoints"));
    const viewpoint = choices.find((row) => row.examples.length > 0)!;
    expect(viewpoint).toBeTruthy();
    const example = viewpoint.examples[0];
    let id: string | undefined;
    let writes = 0;
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === "/api/v1/diagrams" && request.method() === "POST") writes++;
    });
    const suggestions = `**/api/v1/diagrams/viewpoints-for-tab/${viewpoint.key}/suggested-cards?*`;
    const exampleUrl = `**/api/v1/diagrams/viewpoints-for-tab/${viewpoint.key}/examples/${example.id}?*`;
    await page.route(suggestions, (route) => route.fulfill({ json: [] }));
    await page.route(exampleUrl, (route) => route.fulfill({ status: 503, json: { detail: "E2E example unavailable" } }));
    try {
      await gotoApp(page, "/diagrams");
      await page.getByRole("button", { name: t("diagrams:gallery.newDiagram"), exact: true }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: t("diagrams:gallery.diagramTypeArchimate"), exact: true }).click();
      await dialog.getByRole("combobox", { name: t("diagrams:archimatePicker.viewpoint"), exact: true }).fill(viewpoint.name);
      const suggested = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith(`/${viewpoint.key}/suggested-cards`));
      await page.getByRole("option", { name: viewpoint.name, exact: true }).click();
      await suggested;
      await expect(dialog.getByRole("combobox", { name: t("diagrams:gallery.linkedCards"), exact: true })).toHaveCount(0);
      await dialog.getByRole("button", { name: example.name, exact: true }).click();
      await expect(dialog.getByRole("alert")).toContainText(t("diagrams:archimatePicker.exampleLoadFailed"));
      expect(writes).toBe(0);
      await blockedCreator(dialog);
      await captureProfile(page, info, "M5-example-failed", dialog);
      await page.unroute(exampleUrl);
      const pending = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/diagrams" && response.request().method() === "POST");
      await dialog.getByRole("button", { name: example.name, exact: true }).dblclick();
      const response = await pending;
      expect(response.ok(), await response.text()).toBeTruthy();
      const created = await response.json() as { id: string; archimate_version: string; name: string };
      id = created.id;
      expect(created.archimate_version).toBe("3.2");
      expect(created.name).toBe(viewpoint.name); // shared gallery keeps its viewpoint-name fallback
      await page.waitForURL(new RegExp(`/admin/architectureStudio/${id}$`));
      await storedProfile(page);
      expect(writes).toBe(1);
      expect(version4Requests).toHaveLength(0);
    } finally {
      await page.unroute(suggestions);
      await page.unroute(exampleUrl);
      if (id) await request.delete(`/api/v1/diagrams/${id}`);
    }
  });

});
