import { makeBridge } from "@/test/archimateBridge";
import { MODEL } from "@/test/archimateModel";
import { installSvgStubs } from "@/test/svgStubs";
import { readExchange } from "../exchange/readExchange";
import { readViewAppearance, withViewAppearance } from "../exchange/viewAppearance";
import { writeExchange } from "../exchange/writeExchange";
import { ArchimateEngine } from "./ArchimateEngine";
import { getCardId, readSyncLink, withSyncLink } from "../exchange/exchangeModel";

beforeAll(installSvgStubs);
function setup() {
  const container = document.createElement("div");
  const bridge = makeBridge();
  const engine = new ArchimateEngine({ container, bridge, enterpriseObjects: [] });
  engine.load(MODEL);
  return { engine, container, bridge };
}

it("applies a reversed bent connection as one step after a prior edit, without replacing the canvas", () => {
  const { engine, container, bridge } = setup();
  const decorated = structuredClone(MODEL);
  decorated.views[0].notes.push({
    id: "note",
    text: "Keep the note",
    x: 150,
    y: 180,
    width: 120,
    height: 40,
    parent: "id-g1",
  });
  decorated.views[0].nodes[0].style = { fillColor: { r: 12, g: 34, b: 56 } };
  const inventoryLink = { intent: "inventory" as const, relationId: "11111111-1111-4111-8111-111111111111", relationType: "uses" };
  decorated.relationships[1] = withSyncLink(decorated.relationships[1], inventoryLink);
  engine.load(decorated);
  engine.setDocumentation("id-n1", "Earlier edit");
  const before = engine.toModel();
  const canonical = structuredClone(before);
  const rel = canonical.relationships[1];
  [rel.source, rel.target] = [rel.target, rel.source];
  const line = canonical.views[0].connections[0];
  [line.source, line.target] = [line.target, line.source];
  line.bendpoints.reverse();
  const after = withViewAppearance(canonical, {
    v: 1,
    views: { "id-view": { nodes: { "id-n1": { localName: "Approved" } } } },
  });
  const shape = container.querySelector('[data-element-id="id-n1"]');
  const load = vi.spyOn(engine, "load");
  engine.applySync(after);
  expect(writeExchange(engine.toModel())).toBe(writeExchange(after));
  expect(container.querySelector('[data-element-id="id-n1"]')).toBe(shape);
  expect(container.querySelector(".archimate-name")?.textContent).toBe("Approved");
  expect(load).not.toHaveBeenCalled();
  engine.applySync(after);
  engine.undo();
  expect(engine.toModel()).toEqual(before);
  engine.undo();
  expect(engine.itemInfo("id-n1")?.documentation).toBe("The CRM");
  engine.redo();
  engine.redo();
  expect(writeExchange(engine.toModel())).toBe(writeExchange(after));
  const reopened = readExchange(writeExchange(engine.toModel()));
  expect(readViewAppearance(reopened).views["id-view"].nodes?.["id-n1"].localName).toBe("Approved");
  expect(reopened.views[0].connections[0]).toEqual(line);
  expect(readSyncLink(reopened.relationships[1])).toEqual(inventoryLink);
  expect(bridge.openCard).not.toHaveBeenCalled();
  expect(engine.toModel().views[0].notes).toEqual(decorated.views[0].notes);
  engine.destroy();
});

it("accepts canonical Exchange ordering when a child occurs after another root", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  model.views[0].nodes.push({ id: "last-root", elementRef: "id-node", x: 400, y: 20, width: 120, height: 55, parent: null });
  [model.views[0].nodes[2], model.views[0].nodes[3]] = [model.views[0].nodes[3], model.views[0].nodes[2]];
  engine.load(model);
  const before = engine.toModel();
  const named = withViewAppearance(before, { v: 1, views: { "id-view": { nodes: { "id-n1": { localName: "Approved" } } } } });
  const canonical = readExchange(writeExchange(named));
  expect(canonical.views[0].nodes.map(node => node.id)).not.toEqual(before.views[0].nodes.map(node => node.id));
  expect(() => engine.applySync(canonical)).not.toThrow();
  expect(engine.itemInfo("id-n1")?.name).toBe("Approved");
  engine.undo();
  expect(engine.toModel()).toEqual(before);
  engine.destroy();
});

it("rejects changing the first-view identity", () => {
  const { engine } = setup();
  const changed = engine.toModel();
  changed.views[0].id = "different-view";
  expect(() => engine.applySync(changed)).toThrow();
  expect(engine.canUndo()).toBe(false);
  engine.destroy();
});

it("accepts unchanged secondary views whose children are reordered by Exchange", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  const second = structuredClone(model.views[0]);
  second.id = "second-view";
  second.connections = [];
  second.nodes = second.nodes.map(node => ({ ...node, id: `${node.id}-second`, parent: node.parent ? `${node.parent}-second` : null }));
  second.nodes.splice(2, 0, { id: "last-root", elementRef: "id-node", x: 400, y: 20, width: 120, height: 55, parent: null });
  model.views.push(second);
  engine.load(model);
  const named = withViewAppearance(engine.toModel(), { v: 1, views: { "id-view": { nodes: { "id-n1": { localName: "Approved" } } } } });
  const canonical = readExchange(writeExchange(named));
  expect(canonical.views[1].nodes.map(node => node.id)).not.toEqual(second.nodes.map(node => node.id));
  expect(() => engine.applySync(canonical)).not.toThrow();
  expect(writeExchange(engine.toModel())).toBe(writeExchange(canonical));
  engine.undo();
  expect(engine.toModel().views[1]).toEqual(second);
  engine.destroy();
});

it("clears old-card local names in secondary views and restores them on undo", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  model.views.push({ id: "second", name: "Second", nodes: [{ ...model.views[0].nodes[0], id: "other" }], connections: [], notes: [] });
  engine.load(withViewAppearance(model, { v: 1, views: {
    "id-view": { nodes: { "id-n1": { localName: "Old local" } } },
    second: { nodes: { other: { localName: "Other old local", font: "Georgia" } } },
  } }));
  engine.setCardId("id-n1", "new-card");
  expect(readViewAppearance(engine.toModel()).views.second.nodes?.other).toEqual({ font: "Georgia" });
  engine.undo();
  expect(readViewAppearance(engine.toModel()).views.second.nodes?.other).toEqual({ font: "Georgia", localName: "Other old local" });
  engine.redo();
  engine.load(readExchange(writeExchange(engine.toModel())));
  expect(readViewAppearance(engine.toModel()).views.second.nodes?.other).toEqual({ font: "Georgia" });
  engine.destroy();
});

it("preserves independent model parameters and their definitions through Sync undo and redo", () => {
  const { engine } = setup();
  const after = withViewAppearance(engine.toModel(), { v: 1, views: { "id-view": { nodes: { "id-n1": { localName: "Approved" } } } } });
  engine.applySync(after);
  engine.setModelProperties([{ name: "owner", value: "Team A" }]);
  const parameterDefinition = engine.toModel().propertyDefinitions.find(definition => definition.name === "owner");
  engine.undo();
  expect(engine.modelProperties()).toEqual([{ name: "owner", value: "Team A" }]);
  expect(engine.toModel().propertyDefinitions).toContainEqual(parameterDefinition);
  expect(engine.itemInfo("id-n1")?.name).toBe(MODEL.elements[0].name);
  engine.redo();
  expect(engine.modelProperties()).toEqual([{ name: "owner", value: "Team A" }]);
  expect(engine.toModel().propertyDefinitions).toContainEqual(parameterDefinition);
  expect(engine.itemInfo("id-n1")?.name).toBe("Approved");
  engine.load(readExchange(writeExchange(engine.toModel())));
  expect(engine.modelProperties()).toEqual([{ name: "owner", value: "Team A" }]);
  engine.destroy();
});

it("clears local names on all drawn occurrences of a relinked element as one reversible change", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  model.views[0].nodes.push({ ...model.views[0].nodes[0], id: "other" });
  engine.load(withViewAppearance(model, { v: 1, views: { "id-view": { nodes: {
    "id-n1": { localName: "Old local", font: "Georgia" }, other: { localName: "Other old local", size: 20 },
  } } } }));
  engine.setCardId("id-n1", "new-card");
  expect(engine.itemInfo("id-n1")?.name).toBe(MODEL.elements[0].name);
  expect(engine.itemInfo("other")?.name).toBe(MODEL.elements[0].name);
  expect(readViewAppearance(engine.toModel()).views["id-view"].nodes).toEqual({ "id-n1": { font: "Georgia" }, other: { size: 20 } });
  engine.undo();
  expect(engine.itemInfo("id-n1")?.name).toBe("Old local");
  expect(engine.itemInfo("other")?.name).toBe("Other old local");
  expect(getCardId(engine.toModel().elements[0])).toBe("c1");
  engine.redo();
  engine.load(readExchange(writeExchange(engine.toModel())));
  expect(engine.itemInfo("other")?.name).toBe(MODEL.elements[0].name);
  expect(getCardId(engine.toModel().elements[0])).toBe("new-card");
  engine.destroy();
});

it("rejects structural remaps of objects used by another view before changing anything", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  model.views.push({
    ...structuredClone(model.views[0]),
    id: "second",
    nodes: model.views[0].nodes.map((n) => ({ ...n, id: `${n.id}-other` })),
    connections: [],
  });
  engine.load(model);
  const changed = engine.toModel();
  changed.elements[0].type = "ApplicationService";
  expect(() => engine.applySync(changed)).toThrow();
  expect(engine.toModel()).toEqual(model);
  expect(engine.canUndo()).toBe(false);
  engine.destroy();
});

it("updates only the selected occurrence and undoes shared objects without losing earlier names", () => {
  const { engine } = setup();
  const model = structuredClone(MODEL);
  model.views[0].nodes.push({ ...model.views[0].nodes[0], id: "second-occurrence" });
  engine.load(model);
  const before = engine.toModel();
  const after = withViewAppearance(structuredClone(before), {
    v: 1,
    views: { "id-view": { nodes: { "id-n1": { localName: "Approved" } } } },
  });
  after.elements[0].type = "ApplicationService";
  engine.applySync(after);
  expect(engine.itemInfo("id-n1")?.name).toBe("Approved");
  expect(engine.itemInfo("second-occurrence")?.name).toBe("CRM <core>");
  engine.undo();
  expect(engine.toModel()).toEqual(before);
  engine.destroy();
});

it("renders and edits an occurrence label, clears it on relink and restores it on undo and reopen", async () => {
  const { engine } = setup();
  engine.load(
    withViewAppearance(structuredClone(MODEL), {
      v: 1,
      views: { "id-view": { nodes: { "id-n1": { localName: "Local" } } } },
    }),
  );
  expect(engine.itemInfo("id-n1")?.name).toBe("Local");
  expect(await engine.exportSvg()).toContain("Local");
  engine.setSyncStatus(
    new Map([
      ["id-n1", "pending"],
      ["id-rel-access", "pending"],
    ]),
    (status) => `Status: ${status}`,
  );
  const svg = await engine.exportSvg();
  expect(svg).toContain("Status: pending");
  expect(svg).toMatch(/opacity[:=]\s*["']?0\.5/);
  const diagram = (engine as unknown as { diagram: { get<T>(name: string): T } }).diagram;
  const registry =
    diagram.get<import("diagram-js/lib/core/ElementRegistry").default>("elementRegistry");
  const provider = diagram.get<import("./ArchimateLabelEditing").default>("archimateLabelEditing");
  expect(provider.activate(registry.get("id-n1"))?.text).toBe("Local");
  provider.update(registry.get("id-n1"), "Edited");
  expect(engine.toModel().elements[0].name).toBe(MODEL.elements[0].name);
  expect(engine.itemInfo("id-n1")?.name).toBe("Edited");
  engine.setName("id-n1", MODEL.elements[0].name);
  expect(
    readViewAppearance(engine.toModel()).views["id-view"]?.nodes?.["id-n1"]?.localName,
  ).toBeUndefined();
  engine.undo();
  expect(engine.itemInfo("id-n1")?.name).toBe("Edited");
  engine.setCardId("id-n1", "new-card");
  expect(engine.itemInfo("id-n1")?.name).toBe(MODEL.elements[0].name);
  engine.undo();
  expect(engine.itemInfo("id-n1")?.name).toBe("Edited");
  engine.undo();
  expect(engine.itemInfo("id-n1")?.name).toBe("Local");
  engine.redo();
  engine.load(readExchange(writeExchange(engine.toModel())));
  expect(engine.itemInfo("id-n1")?.name).toBe("Edited");
  engine.destroy();
});
