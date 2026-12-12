import { makeBridge } from "@/test/archimateBridge";
import { MODEL } from "@/test/archimateModel";
import { installSvgStubs } from "@/test/svgStubs";
import { readExchange } from "../exchange/readExchange";
import { readViewAppearance, withViewAppearance } from "../exchange/viewAppearance";
import { writeExchange } from "../exchange/writeExchange";
import { ArchimateEngine } from "./ArchimateEngine";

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
  expect(bridge.openCard).not.toHaveBeenCalled();
  expect(engine.toModel().views[0].notes).toEqual(decorated.views[0].notes);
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
