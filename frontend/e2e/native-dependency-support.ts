import { randomUUID } from "node:crypto";
import type { APIRequestContext, Page } from "@playwright/test";
import type { ArchimateLdvScope } from "../src/types";
import { expect, gotoApp } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

/** An isolated two-card graph with an ambiguity and a deliberately unmapped parallel line. */
export async function nativeDependencyGraph(request: APIRequestContext) {
  requireDisposableStack();
  const suffix = randomUUID().slice(0, 8);
  const scratch = new Scratch(request);
  const addedMappings: { key: string; id: string }[] = [];
  const relationTypes: string[] = [];
  const diagramIds: string[] = [];
  const scope = async (subtype: string) => {
    const scopes = await json<ArchimateLdvScope[]>(
      await request.get("/api/v1/metamodel/archimate-ldv/scopes"),
    );
    return scopes.find(
      (row) => row.card_type_key === "ITComponent" && row.card_subtype_key === subtype,
    )!;
  };
  const oldHardware = await scope("hardware");
  const oldSoftware = await scope("software");
  const defaultShape = async (subtype: string, mappingId: string | null) => {
    const current = await scope(subtype);
    await json(
      await request.put("/api/v1/metamodel/archimate-ldv/default", {
        data: {
          card_type_key: "ITComponent",
          card_subtype_key: subtype,
          mapping_id: mappingId,
          expected_mapping_id: current.default_mapping_id,
        },
      }),
    );
  };
  const dispose = async () => {
    for (const id of diagramIds)
      expect((await request.delete(`/api/v1/diagrams/${id}`)).ok()).toBeTruthy();
    await scratch.dispose();
    for (const key of relationTypes)
      expect((await request.delete(`/api/v1/metamodel/relation-types/${key}`)).ok()).toBeTruthy();
    await defaultShape("hardware", oldHardware.default_mapping_id);
    await defaultShape("software", oldSoftware.default_mapping_id);
    for (const mapping of addedMappings) {
      expect(
        (
          await request.delete(
            `/api/v1/metamodel/enterprise-objects/${mapping.key}/card-mappings/${mapping.id}`,
          )
        ).ok(),
      ).toBeTruthy();
    }
  };
  try {
    for (const subtype of ["hardware", "software"]) {
      const current = await scope(subtype);
      if (!current.candidates.some((candidate) => candidate.element_type === "Node")) {
        const mapping = await json<{ id: string }>(
          await request.post("/api/v1/metamodel/enterprise-objects/Node/card-mappings", {
            data: { card_type_key: "ITComponent", card_subtype_key: subtype },
          }),
        );
        addedMappings.push({ key: "Node", id: mapping.id });
      }
    }
    const hardwareScope = await scope("hardware");
    await defaultShape(
      "hardware",
      hardwareScope.candidates.find((candidate) => candidate.element_type === "Device")!.mapping_id,
    );
    await defaultShape("software", null);
    const hardwareName = `E2E Hardware ${suffix}`;
    const softwareName = `E2E Software ${suffix}`;
    const hardwareId = await scratch.card("ITComponent", hardwareName, { subtype: "hardware" });
    const softwareId = await scratch.card("ITComponent", softwareName, { subtype: "software" });
    for (const [label, nativeType] of [
      ["mapped", "Association"],
      ["unmapped", null],
    ] as const) {
      const key = `e2eNative${label}${suffix}`;
      await json(
        await request.post("/api/v1/metamodel/relation-types", {
          data: {
            key,
            label: `${label} ${suffix}`,
            source_type_key: "ITComponent",
            target_type_key: "ITComponent",
            archimate_type: nativeType,
          },
        }),
      );
      relationTypes.push(key);
      await json(
        await request.post("/api/v1/relations", {
          data: { type: key, source_id: hardwareId, target_id: softwareId },
        }),
      );
    }
    return {
      hardwareId,
      softwareId,
      hardwareName,
      softwareName,
      dispose,
      trackDiagram: (id: string) => {
        diagramIds.push(id);
      },
      changeHardwareDefault: () =>
        defaultShape(
          "hardware",
          hardwareScope.candidates.find((candidate) => candidate.element_type === "Node")!
            .mapping_id,
        ),
    };
  } catch (error) {
    await dispose();
    throw error;
  }
}

/** Parse independently of the product's Exchange reader so round-trip loss cannot hide itself. */
export async function exchangeContents(page: Page, xml: string) {
  return page.evaluate((source) => {
    const document = new DOMParser().parseFromString(source, "application/xml");
    if (document.querySelector("parsererror")) throw new Error("Invalid exported Exchange XML");
    const elements = [...document.getElementsByTagNameNS("*", "element")].map((element) => ({
      id: element.getAttribute("identifier"),
      type: element.getAttributeNS("http://www.w3.org/2001/XMLSchema-instance", "type"),
      cardId: [...element.getElementsByTagNameNS("*", "property")]
        .find(
          (property) => property.getAttribute("propertyDefinitionRef") === "propid-turboea-cardId",
        )
        ?.textContent?.trim(),
    }));
    const attributes = (tag: string) =>
      [...document.getElementsByTagNameNS("*", tag)].map((element) =>
        Object.fromEntries(
          [...element.attributes].map((attribute) => [attribute.name, attribute.value]),
        ),
      );
    return {
      elements,
      relationships: attributes("relationship"),
      nodes: attributes("node"),
      connections: attributes("connection"),
    };
  }, xml);
}

export async function exportExchange(page: Page) {
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: t("archimate:toolbar.exportXml"), exact: true }).click();
  const stream = await (await download).createReadStream();
  if (!stream) throw new Error("Exchange export did not produce a readable file");
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(Buffer.from(chunk));
  return Buffer.concat(chunks).toString("utf8");
}

export async function reimportExchange(page: Page, xml: string) {
  const editorUrl = page.url();
  const diagramId = new URL(editorUrl).pathname.split("/").pop();
  const diagramPath = "/api/v1/diagrams/" + diagramId;
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: t("archimate:toolbar.importXml"), exact: true }).click();
  await (await chooser).setFiles({
    name: "dependency.xml",
    mimeType: "application/xml",
    buffer: Buffer.from(xml),
  });
  const saved = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === diagramPath && response.request().method() === "PATCH",
  );
  await page
    .getByRole("dialog")
    .getByRole("button", { name: t("archimate:import.confirm"), exact: true })
    .click();
  await json(await saved);
  await expect(
    page.getByRole("status").filter({ hasText: t("archimate:status.saved") }),
  ).toBeVisible();
  // Reopen from a blank document on the coverage-recorded page. Reloading directly
  // after import stalled in CI; leaving first also drops the live model.
  await gotoApp(page, "about:blank");
  await expect(page).toHaveURL("about:blank");
  const loaded = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === diagramPath &&
      response.request().method() === "GET",
  );
  await gotoApp(page, editorUrl);
  const persisted = await json<{ data: { xml: string } }>(await loaded);
  expect(await exchangeContents(page, persisted.data.xml)).toEqual(await exchangeContents(page, xml));
  await expect(
    page.getByRole("button", { name: t("archimate:toolbar.exportXml"), exact: true }),
  ).toBeVisible();
}

export async function createReviewedDependency(
  page: Page,
  request: APIRequestContext,
  graph: Awaited<ReturnType<typeof nativeDependencyGraph>>,
  name: string,
  beforeSubmit?: () => Promise<void>,
) {
  const hardware = page.getByRole("button", { name: new RegExp(graph.hardwareName) });
  await expect(hardware).toBeVisible();
  await hardware.scrollIntoViewIfNeeded();
  await hardware.hover();
  await expect(hardware).toBeInViewport();
  await expect
    .poll(() =>
      hardware.evaluate((element) => {
        const box = element.getBoundingClientRect();
        return element.contains(
          document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2),
        );
      }),
    )
    .toBe(true);
  const start = (await hardware.boundingBox())!;
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(start.x + start.width / 2 + 70, start.y + start.height / 2 + 35, {
    steps: 12,
  });
  await page.mouse.up();
  await expect.poll(async () => (await hardware.boundingBox())!.x - start.x).toBeGreaterThan(50);
  const dragged = await hardware.evaluate((element) => {
    const node = element.closest(".react-flow__node")!.getBoundingClientRect();
    const viewport = document.querySelector<HTMLElement>(".react-flow__viewport")!;
    const matrix = new DOMMatrix(getComputedStyle(viewport).transform);
    const canvas = viewport.parentElement!.getBoundingClientRect();
    return {
      x: (node.x - canvas.x - matrix.e) / matrix.a,
      y: (node.y - canvas.y - matrix.f) / matrix.d,
    };
  });
  const viewpoints = await json<{ key: string; name: string }[]>(
    await request.get("/api/v1/archimate/dependency-view/viewpoints"),
  );
  const technology = viewpoints.find((viewpoint) => viewpoint.key === "technology")!;
  expect(technology).toBeTruthy();
  await page
    .getByRole("button", { name: t("reports:dependency.nativeCreate.action"), exact: true })
    .click();
  const dialog = page.getByRole("dialog", {
    name: t("reports:dependency.nativeCreate.title"),
    exact: true,
  });
  await dialog
    .getByRole("textbox", { name: t("reports:dependency.nativeCreate.name"), exact: true })
    .fill(name);
  await dialog
    .getByRole("combobox", {
      name: new RegExp(`^${t("reports:dependency.nativeCreate.viewpoint")}`),
    })
    .click();
  await page.getByRole("option", { name: technology.name, exact: true }).click();
  await expect(
    dialog.getByRole("button", { name: t("reports:dependency.nativeCreate.submit"), exact: true }),
  ).toBeDisabled();
  await dialog
    .getByRole("combobox", {
      name: new RegExp(
        `^${t("reports:dependency.nativeCreate.shapeFor", { name: graph.softwareName })}`,
      ),
    })
    .click();
  const objects = await json<{ key: string; name: string }[]>(
    await request.get("/api/v1/metamodel/enterprise-objects"),
  );
  await page
    .getByRole("option", {
      name: objects.find((object) => object.key === "SystemSoftware")!.name,
      exact: true,
    })
    .click();
  await expect(
    dialog.getByRole("button", { name: t("reports:dependency.nativeCreate.submit"), exact: true }),
  ).toBeDisabled();
  await dialog.getByRole("checkbox").check();
  await beforeSubmit?.();
  const created = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/archimate/dependency-view/diagrams") &&
      response.request().method() === "POST",
  );
  await dialog
    .getByRole("button", { name: t("reports:dependency.nativeCreate.submit"), exact: true })
    .click();
  const response = await created;
  const result = await json<{ id: string; kind: string; archimate_version: string }>(response);
  graph.trackDiagram(result.id);
  expect(result.kind).toBe("archimate");
  expect(result.archimate_version).toBe("3.2");
  expect(response.request().postDataJSON().archimate_version).toBe("3.2");
  await page.waitForURL(new RegExp(`/admin/architectureStudio/${result.id}$`));
  await expect(
    page.getByRole("button", { name: t("archimate:toolbar.exportXml"), exact: true }),
  ).toBeVisible();
  const stored = await json<{
    kind: string;
    card_ids: string[];
    data: { xml: string; format: string };
  }>(await request.get(`/api/v1/diagrams/${result.id}`));
  expect(stored.kind).toBe("archimate");
  expect(stored.data.format).toBe("archimate-exchange-3.1");
  expect(stored.card_ids.sort()).toEqual([graph.hardwareId, graph.softwareId].sort());
  const contents = await exchangeContents(page, stored.data.xml);
  expect(contents.elements).toHaveLength(2);
  expect(contents.elements.map(({ type, cardId }) => ({ type, cardId }))).toEqual(
    expect.arrayContaining([
      { type: "Device", cardId: graph.hardwareId },
      { type: "SystemSoftware", cardId: graph.softwareId },
    ]),
  );
  expect(contents.nodes).toHaveLength(2);
  expect(contents.relationships).toHaveLength(1);
  expect(contents.relationships[0]["xsi:type"]).toBe("Association");
  expect(contents.connections).toHaveLength(1);
  const hardwareElement = contents.elements.find((element) => element.cardId === graph.hardwareId)!;
  const softwareElement = contents.elements.find((element) => element.cardId === graph.softwareId)!;
  const hardwareNode = contents.nodes.find((node) => node.elementRef === hardwareElement.id)!;
  const softwareNode = contents.nodes.find((node) => node.elementRef === softwareElement.id)!;
  expect(Number(hardwareNode.x)).toBeCloseTo(dragged.x, 0);
  expect(Number(hardwareNode.y)).toBeCloseTo(dragged.y, 0);
  expect(contents.relationships[0].source).toBe(hardwareElement.id);
  expect(contents.relationships[0].target).toBe(softwareElement.id);
  expect(contents.connections[0]).toMatchObject({
    relationshipRef: contents.relationships[0].identifier,
    source: hardwareNode.identifier,
    target: softwareNode.identifier,
  });
  return { id: result.id, xml: stored.data.xml, contents };
}
