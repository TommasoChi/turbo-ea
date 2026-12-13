import { fireEvent } from "@testing-library/react";
import type Modeling from "diagram-js/lib/features/modeling/Modeling";
import type Selection from "diagram-js/lib/features/selection/Selection";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type EventBus from "diagram-js/lib/core/EventBus";
import type { Connection, Shape } from "diagram-js/lib/model/Types";
import type { EnterpriseObject } from "@/types";
import { MODEL } from "@/test/archimateModel";
import { makeBridge } from "@/test/archimateBridge";
import { installSvgStubs } from "@/test/svgStubs";
import { CARD_ID_DEFINITION, getCardId, type ArchimateModel } from "../exchange/exchangeModel";
import { readExchange } from "../exchange/readExchange";
import { writeExchange } from "../exchange/writeExchange";
import { withViewAppearance, readViewAppearance } from "../exchange/viewAppearance";
import { withSyncLink, readSyncLink } from "../exchange/exchangeModel";
import { ArchimateEngine } from "./ArchimateEngine";

beforeAll(installSvgStubs);

const bridge = makeBridge();
const enterpriseObjects: EnterpriseObject[] = [];
/** load() works on a copy: no edit may reach the shared fixture. */
const PRISTINE = structuredClone(MODEL);

function setup() {
  const container = document.createElement("div");
  const onChange = vi.fn();
  const engine = new ArchimateEngine({ container, bridge, enterpriseObjects, onChange });
  engine.load(MODEL);
  // The services behind the facade, for driving the diagram the way a user would.
  const get = <T,>(name: string) => (engine as unknown as { diagram: { get(n: string): T } }).diagram.get(name);
  return { container, engine, onChange, get };
}

describe("ArchimateEngine", () => {
  it("updates viewpoint palette entries in place without touching canvas history or selection", () => {
    const { engine, container, get, onChange } = setup();
    engine.setName("id-n1", "Keep history");
    get<Selection>("selection").select(get<ElementRegistry>("elementRegistry").get("id-n1"));
    const drawing = engine.toModel();
    onChange.mockClear();
    engine.setViewpointObjectKeys(["Node"]);
    expect(container.querySelector('[data-action="create.Node"]')).not.toBeNull();
    expect(container.querySelector('[data-action="create.ApplicationComponent"]')).toBeNull();
    expect(engine.toModel()).toEqual(drawing);
    expect(engine.selection()).toEqual(["id-n1"]);
    expect(engine.canUndo()).toBe(true);
    expect(onChange).not.toHaveBeenCalled();
    engine.setViewpointObjectKeys(null);
    expect(container.querySelector('[data-action="create.ApplicationComponent"]')).not.toBeNull();
    engine.undo();
    expect(engine.itemInfo("id-n1")?.name).toBe(MODEL.elements[0].name);
    engine.destroy();
  });

  it("stores only changed members of compound occurrence patches and undoes the selection once", () => {
    const { engine } = setup();
    engine.setAppearance(["id-n2"], { font: "Georgia" });
    engine.setAppearance(["id-n1", "id-n2"], { font: "Arial", size: 28 });
    expect(engine.itemInfo("id-n1")?.appearance).toEqual({ size: 28 });
    expect(engine.itemInfo("id-n2")?.appearance).toEqual({ font: "Arial", size: 28 });
    engine.undo();
    expect(engine.itemInfo("id-n1")?.appearance).toBeUndefined();
    expect(engine.itemInfo("id-n2")?.appearance).toEqual({ font: "Georgia" });
    engine.redo();
    expect(engine.itemInfo("id-n1")?.appearance).toEqual({ size: 28 });
    engine.setAppearance(["id-c1"], { dx: 20, dy: 0 });
    expect(engine.itemInfo("id-c1")?.appearance).toEqual({ dx: 20 });
    expect(readViewAppearance(readExchange(writeExchange(engine.toModel()))).views["id-view"].connections?.["id-c1"]).toEqual({ dx: 20 });
    engine.destroy();
  });
  it("does not add history when an action confirms the effective default appearance", () => {
    const { engine, onChange } = setup();
    onChange.mockClear();
    engine.setAppearance(["id-c1"], { orientation: "horizontal", dx: 0, dy: 0 });
    engine.setAppearance(["id-n1"], { font: "Arial", size: 12, horizontal: "center", vertical: "top" });
    expect(onChange).not.toHaveBeenCalled();
    expect(engine.itemInfo("id-c1")?.appearance).toBeUndefined();
    engine.destroy();
  });
  it("keeps a bent relationship name stable after reversal, endpoint move, save and reopen", () => {
    const { engine, get, container } = setup();
    engine.setAppearance(["id-c1"], { dx: -25, dy: 17, orientation: "vertical", lineColor: { r: 12, g: 34, b: 56 } });
    const reversed = structuredClone(engine.toModel());
    const relation = reversed.relationships.find(item => item.id === "id-rel-access")!;
    [relation.source, relation.target] = [relation.target, relation.source];
    const occurrence = reversed.views[0].connections[0];
    [occurrence.source, occurrence.target] = [occurrence.target, occurrence.source];
    occurrence.bendpoints.reverse();
    engine.applySync(reversed);
    const registry = get<ElementRegistry>("elementRegistry");
    get<Modeling>("modeling").moveShape(registry.get("id-n1") as Shape, { x: 30, y: -20 });
    const name = () => container.querySelector('[data-relationship-name="id-c1"]')!;
    const transform = name().getAttribute("transform");
    const appearance = engine.itemInfo("id-c1")?.appearance;
    engine.load(readExchange(writeExchange(engine.toModel())));
    expect(engine.itemInfo("id-c1")?.appearance).toEqual(appearance);
    expect(name().getAttribute("transform")).toBe(transform);
    engine.destroy();
  });
  it("rejects invalid appearance before changing the canvas or history", () => {
    const { engine, onChange } = setup();
    const before = engine.toModel();
    onChange.mockClear();
    expect(() => engine.setAppearance(["id-c1"], { dx: 100001 })).toThrow();
    expect(() => engine.setAppearance(["id-n1"], { size: 12.5 })).toThrow();
    expect(() => engine.setAppearance(["id-n1"], { lineColor: { r: -1, g: 0, b: 0 } })).toThrow();
    expect(engine.toModel()).toEqual(before);
    expect(onChange).not.toHaveBeenCalled();
    engine.destroy();
  });
  it("patches occurrence formatting independently, clears one field and resets without losing names or routing", () => {
    const { engine, onChange } = setup();
    engine.setConnectionRouting("id-c1", "orthogonal");
    engine.setAppearance(["id-n1"], { lineColor: { r: 1, g: 2, b: 3 }, font: "Georgia", size: 28, horizontal: "right", vertical: "bottom" });
    engine.setAppearance(["id-n1"], { size: null });
    const node = engine.toModel().views[0].nodes[0];
    expect(node.style?.lineColor).toEqual({ r: 1, g: 2, b: 3 });
    expect(node.appearance).toEqual({ font: "Georgia", horizontal: "right", vertical: "bottom" });
    onChange.mockClear();
    engine.setAppearance(["id-n1"], { font: "Georgia" });
    expect(onChange).not.toHaveBeenCalled();
    engine.setAppearance(["id-c1"], { dx: 20, dy: -6, orientation: "vertical", lineColor: { r: 20, g: 30, b: 40 } });
    const bends = engine.toModel().views[0].connections[0].bendpoints;
    engine.resetAppearance(["id-c1"]);
    expect(engine.connectionRouting("id-c1")).toBe("orthogonal");
    expect(engine.toModel().views[0].connections[0]).toMatchObject({ bendpoints: bends });
    engine.undo();
    expect(engine.itemInfo("id-c1")?.appearance).toEqual({ dx: 20, dy: -6, orientation: "vertical" });
    engine.destroy();
  });
  it("drops deleted occurrence metadata, restores it on undo and keeps names on fill reset", () => {
    const { engine, get } = setup();
    const model = withViewAppearance(structuredClone(MODEL), { v: 1, views: { "id-view": {
      nodes: { "id-n1": { localName: "Local" } }, connections: { "id-c1": { dx: -10, dy: 20 } },
    } } });
    engine.load(model);
    engine.setStyle(["id-n1"], { r: 1, g: 2, b: 3 });
    engine.setStyle(["id-n1"], null);
    expect(readViewAppearance(engine.toModel()).views["id-view"].nodes?.["id-n1"].localName).toBe("Local");
    const registry = get<ElementRegistry>("elementRegistry");
    get<Modeling>("modeling").removeShape(registry.get("id-n1") as Shape);
    expect(readViewAppearance(engine.toModel())).toEqual({ v: 1, views: {} });
    engine.undo();
    expect(readViewAppearance(readExchange(writeExchange(engine.toModel())))).toEqual({ v: 1, views: { "id-view": {
      nodes: { "id-n1": { localName: "Local" } }, connections: { "id-c1": { dx: -10, dy: 20 } },
    } } });
    engine.destroy();
  });

  it("hides reserved metadata and preserves it when editing generic properties", () => {
    const { engine } = setup();
    const model = withViewAppearance(structuredClone(MODEL), { v: 1, views: { "id-view": { nodes: { "id-n1": { localName: "Local" } } } } });
    model.relationships[1] = withSyncLink(model.relationships[1], { intent: "diagram-only" });
    engine.load(model);
    expect(engine.modelProperties()).toEqual([]);
    expect(engine.itemInfo("id-c1")?.properties).toEqual([]);
    engine.setModelProperties([{ name: "ordinary", value: "keep" }]);
    engine.setUserProperties("id-c1", [{ name: "ordinary", value: "line" }]);
    const result = engine.toModel();
    expect(readViewAppearance(result).views["id-view"].nodes?.["id-n1"].localName).toBe("Local");
    expect(readSyncLink(result.relationships[1])).toEqual({ intent: "diagram-only" });
    expect(engine.modelProperties()).toEqual([{ name: "ordinary", value: "keep" }]);
    engine.destroy();
  });

  const manualBends = [{ x: 80, y: -60 }, { x: 180, y: -60 }];

  it("opens the connection menu from an orthogonal segment handle", () => {
    const container = document.createElement("div");
    const onConnectionContextMenu = vi.fn();
    const engine = new ArchimateEngine({ container, bridge, enterpriseObjects, onConnectionContextMenu });
    try {
      engine.load(MODEL);
      engine.setConnectionRouting("id-c1", "orthogonal");
      fireEvent.mouseOver(container.querySelector('.djs-connection[data-element-id="id-c1"]')!);
      const handle = container.querySelector('.djs-bendpoints[data-element-id="id-c1"] .djs-segment-dragger')!;
      expect(fireEvent.contextMenu(handle, { button: 2, clientX: 100, clientY: 30 })).toBe(false);
      expect(onConnectionContextMenu).toHaveBeenCalledExactlyOnceWith("id-c1", { left: 100, top: 30 });
    } finally {
      engine.destroy();
    }
  });

  function editOrthogonalRoute({ engine, get }: ReturnType<typeof setup>) {
    const registry = get<ElementRegistry>("elementRegistry");
    const modeling = get<Modeling>("modeling");
    engine.setConnectionRouting("id-c1", "orthogonal");
    modeling.updateWaypoints(registry.get("id-c1") as Connection, [
      { x: 80, y: 20 }, ...manualBends.map((p) => ({ ...p })), { x: 180, y: 140 },
    ]);
    return { registry, modeling };
  }

  it("reopens an edited orthogonal connector with its saved bends", () => {
    const env = setup();
    editOrthogonalRoute(env);
    const { engine } = env;
    engine.load(readExchange(writeExchange(engine.toModel())));
    expect(engine.connectionRouting("id-c1")).toBe("orthogonal");
    expect(engine.toModel().views[0].connections[0].bendpoints).toEqual(manualBends);
  });

  it("keeps the manually routed segment at right angles when either node moves", () => {
    const env = setup();
    const { registry, modeling } = editOrthogonalRoute(env);
    const connection = registry.get("id-c1") as Connection;
    const assertManualRoute = () => {
      const points = connection.waypoints.map(({ x, y }) => ({ x, y }));
      const firstBend = points.findIndex((p) => p.x === manualBends[0].x && p.y === manualBends[0].y);
      expect(firstBend).toBeGreaterThan(0);
      expect(points.slice(firstBend, firstBend + 2)).toEqual(manualBends);
      expect(points.slice(1).every((p, i) => p.x === points[i].x || p.y === points[i].y)).toBe(true);
    };

    const source = registry.get("id-n1") as Shape;
    // The segment drag handler restores a shallow copy of its starting waypoints on cancel.
    env.get<EventBus>("eventBus").fire("connectionSegment.move.cancel", {
      connection, connectionGfx: registry.getGraphics(connection),
      context: { connection, originalWaypoints: connection.waypoints.slice() },
    });
    modeling.moveShape(source, { x: -85, y: 20 });
    assertManualRoute();
    modeling.moveShape(registry.get("id-n2") as Shape, { x: 85, y: 10 });
    assertManualRoute();
    const waypointCount = connection.waypoints.length;
    modeling.moveShape(source, { x: -15, y: 5 });
    assertManualRoute();
    expect(connection.waypoints).toHaveLength(waypointCount);
    env.engine.undo();
    assertManualRoute();
    env.engine.redo();
    assertManualRoute();
  });

  it("keeps an orthogonal connector at right angles when a bend is dragged off-axis", () => {
    const { engine, get } = setup();
    const registry = get<ElementRegistry>("elementRegistry");
    const modeling = get<Modeling>("modeling");
    engine.setConnectionRouting("id-c1", "orthogonal");
    const connection = registry.get("id-c1") as Connection;
    const original = connection.waypoints;
    const bend = { x: 40, y: 105 };
    modeling.updateWaypoints(connection, [original[0], bend, original[original.length - 1]]);
    const edited = connection.waypoints;
    expect(edited).toContainEqual(bend);
    expect(edited.slice(1).every((p, i) => p.x === edited[i].x || p.y === edited[i].y)).toBe(true);
    engine.undo();
    expect(connection.waypoints).toEqual(original);
    engine.redo();
    expect(connection.waypoints).toEqual(edited);
  });

  it("clips the orthogonal route where a moved node covers several bends", () => {
    const { engine, get } = setup();
    const registry = get<ElementRegistry>("elementRegistry");
    const modeling = get<Modeling>("modeling");
    const connection = registry.get("id-c1") as Connection;
    const source = registry.get("id-n1") as Shape;
    const bends = [{ x: 150, y: 45 }, { x: 150, y: 60 }, { x: 175, y: 60 }, { x: 175, y: 100 }, { x: 190, y: 100 }];
    engine.setConnectionRouting(connection.id, "orthogonal");
    modeling.updateWaypoints(connection, [{ x: 130, y: 45 }, ...bends, { x: 190, y: 140 }]);
    const original = connection.waypoints;
    const move = { x: 90, y: 0 };
    const assertClipped = () => {
      const points = (registry.get("id-c1") as Connection).waypoints.map(({ x, y }) => ({ x, y }));
      expect(points).toEqual([{ x: 175, y: 75 }, ...bends.slice(3), { x: 190, y: 140 }]);
    };
    modeling.moveShape(source, move);
    assertClipped();
    engine.undo();
    expect(connection.waypoints).toEqual(original);
    engine.redo();
    assertClipped();
    modeling.moveShape(source, { x: -move.x, y: 0 });
    expect(engine.toModel().views[0].connections[0].bendpoints).toEqual(bends);
    modeling.moveShape(source, move);
    engine.load(readExchange(writeExchange(engine.toModel())));
    assertClipped();
    modeling.moveShape(registry.get("id-n1") as Shape, { x: -move.x, y: 0 });
    expect(engine.toModel().views[0].connections[0].bendpoints).toEqual(bends);
  });

  it("keeps the selected connector routing after moving and reopening the diagram", () => {
    const { engine, get } = setup();
    const registry = get<ElementRegistry>("elementRegistry");
    const id = MODEL.views[0].connections[0].id;
    const assertOrthogonal = () => {
      const points = (registry.get(id) as Connection).waypoints;
      expect(points.length).toBeGreaterThan(2);
      expect(points.slice(1).every((p, i) => Math.abs(p.x - points[i].x) < 0.01 || Math.abs(p.y - points[i].y) < 0.01), JSON.stringify(points)).toBe(true);
    };
    engine.setConnectionRouting(id, "orthogonal");
    assertOrthogonal();
    get<Modeling>("modeling").moveShape(registry.get("id-n1") as Shape, { x: -45, y: 35 });
    assertOrthogonal();
    engine.load(readExchange(writeExchange(engine.toModel())));
    expect(engine.connectionRouting(id)).toBe("orthogonal");
    assertOrthogonal();
    get<Modeling>("modeling").moveShape(registry.get("id-n1") as Shape, { x: -20, y: 0 });
    expect(engine.toModel().views[0].connections[0].bendpoints).toEqual([{ x: 98, y: 83 }, { x: 98, y: 168 }]);
    engine.setConnectionRouting(id, "straight");
    expect((registry.get(id) as Connection).waypoints).toHaveLength(2);
    engine.undo();
    expect(engine.connectionRouting(id)).toBe("orthogonal");
    assertOrthogonal();
  });

  it("round-trips the loaded model unchanged, without touching the caller's object", () => {
    const { engine, onChange } = setup();
    expect(engine.toModel()).toEqual(MODEL);
    expect(MODEL).toEqual(PRISTINE);
    expect(onChange).not.toHaveBeenCalled();
    expect(engine.canUndo()).toBe(false);
  });

  it("moves a node, and a parent's nested children, by the dragged delta", () => {
    const { engine, get } = setup();
    const shape = (id: string) => get<ElementRegistry>("elementRegistry").get(id) as Shape;
    get<Modeling>("modeling").moveShape(shape("id-g1"), { x: 10, y: 20 });
    const nodes = engine.toModel().views[0].nodes;
    expect(nodes.map((n) => [n.id, n.x, n.y])).toEqual([["id-n1", 10, 20], ["id-g1", 110, 120], ["id-n2", 140, 160]]);
    get<Modeling>("modeling").moveShape(shape("id-n1"), { x: 10, y: 20 });
    expect(engine.toModel().views[0].nodes[0]).toMatchObject({ x: 20, y: 40 });
    expect(MODEL).toEqual(PRISTINE);
  });

  it("links a card and renames as undoable commands, notifying once per command", () => {
    const { engine, onChange } = setup();
    engine.setCardId("id-n2", "c9");
    let model = engine.toModel();
    expect(getCardId(model.elements.find((e) => e.id === "id-data")!)).toBe("c9");
    expect(model.propertyDefinitions.filter((d) => d.id === CARD_ID_DEFINITION)).toHaveLength(1);
    expect(onChange).toHaveBeenCalledTimes(1);
    engine.undo();
    expect(getCardId(engine.toModel().elements.find((e) => e.id === "id-data")!)).toBeNull();
    expect(engine.canRedo()).toBe(true);
    engine.redo();
    expect(engine.elementInfo("id-n2")).toEqual({ id: "id-data", type: "DataObject", name: "Customer", cardId: "c9" });

    onChange.mockClear();
    engine.setName("id-n2", "  X  ");
    engine.setName("id-n2", "X");
    model = engine.toModel();
    expect(model.elements.find((e) => e.id === "id-data")!.name).toBe("X");
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(MODEL).toEqual(PRISTINE);
    engine.undo();
    expect(engine.elementInfo("id-n2")!.name).toBe("Customer");
  });

  it("answers null for an unknown shape and reports the selected shape ids", () => {
    const { engine, get } = setup();
    expect(engine.elementInfo("missing")).toBeNull();
    expect(engine.selection()).toEqual([]);
    const registry = get<ElementRegistry>("elementRegistry");
    get<Selection>("selection").select([registry.get("id-n1")!, registry.get("id-g1")!]);
    expect(engine.selection()).toEqual(["id-n1", "id-g1"]);
  });

  it("adds a view named after the model when the model has none", () => {
    const engine = new ArchimateEngine({ container: document.createElement("div"), bridge, enterpriseObjects });
    const empty: ArchimateModel = { ...structuredClone(MODEL), views: [] };
    engine.load(empty);
    const out = engine.toModel();
    expect(out.views).toEqual([{ id: expect.stringMatching(/^id-/), name: "A & B", nodes: [], connections: [], notes: [] }]);
    // Never drawn, so never deleted.
    expect(out.elements).toEqual(MODEL.elements);
  });

  it("zooms and exports the drawing as SVG", async () => {
    const { engine } = setup();
    engine.zoomFit();
    engine.zoomBy(1);
    const svg = await engine.exportSvg();
    expect(svg).toMatch(/^<\?xml/);
    expect(svg).toContain('data-element-id="id-n1"');
  });

  it("destroys the diagram once, emptying the container", () => {
    const { container, engine } = setup();
    expect(container.children).toHaveLength(1); // diagram-js's own .djs-container
    engine.destroy();
    expect(container.children).toHaveLength(0);
    expect(() => engine.destroy()).not.toThrow();
  });

  it("destroy clears a pending HoverTooltip timer before the canvas container goes away", () => {
    // diagram-js's palette wires a HoverTooltip with a 300ms debounce on every palette-tile
    // `mouseover` (PaletteTooltip.js); the library never clears it on diagram teardown. Left
    // alone, the timer fires later against a canvas container already removed from the DOM and
    // throws (`Cannot read properties of undefined (reading 'appendChild')`) -- the exact
    // "Unhandled Error" CI caught in ArchimateModeler.test.tsx. Reproduced here at the service
    // level: start a hover (as a real `mouseover` would), destroy, and prove the timer is dead.
    const { engine, get } = setup();
    const hoverTooltip = get<{
      _show: (target: object, config: { getContent: () => string }, delay: number) => void;
      _showTimer?: ReturnType<typeof setTimeout>;
    }>("hoverTooltip");
    hoverTooltip._show({}, { getContent: () => "tip" }, 10_000);
    const pendingTimer = hoverTooltip._showTimer;
    expect(pendingTimer).toBeDefined();
    const clearSpy = vi.spyOn(global, "clearTimeout");
    engine.destroy();
    expect(clearSpy).toHaveBeenCalledWith(pendingTimer);
    clearSpy.mockRestore();
  });
});

describe("ArchimateEngine: the properties panel's view of the selection", () => {
  it("describes an element and a relationship, and nothing for an unknown id", () => {
    const { engine } = setup();
    expect(engine.itemInfo("id-n1")).toEqual({
      id: "id-n1", kind: "element", type: "ApplicationComponent", name: "CRM <core>", documentation: "The CRM",
      cardId: "c1", properties: [], fillColor: null,
    });
    expect(engine.itemInfo("id-c1")).toEqual({
      id: "id-c1", kind: "relationship", type: "Access", name: "uses", documentation: "", cardId: null, properties: [],
    });
    expect(engine.itemInfo("nope")).toBeNull();
  });

  it("reports the single selected item, and nothing for none or several; the page hears every change", () => {
    const container = document.createElement("div");
    const onSelect = vi.fn();
    const engine = new ArchimateEngine({ container, bridge, enterpriseObjects, onSelect });
    engine.load(MODEL);
    const selection = (engine as unknown as { diagram: { get(n: string): Selection } }).diagram.get("selection");
    const registry = (engine as unknown as { diagram: { get(n: string): ElementRegistry } }).diagram.get("elementRegistry");
    expect(engine.selectedItem()).toBeNull();
    onSelect.mockClear(); // loading clears the selection
    selection.select(registry.get("id-n1") as Shape);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(engine.selectedItem()?.id).toBe("id-n1");
    selection.select([registry.get("id-n1"), registry.get("id-n2")] as Shape[]);
    expect(engine.selectedItem()).toBeNull();
    expect(engine.selection()).toHaveLength(2);
  });

  it("edits the documentation as one undoable change, and an empty text removes it", () => {
    const { engine, onChange } = setup();
    engine.setDocumentation("id-n1", "The CRM"); // unchanged
    expect(onChange).not.toHaveBeenCalled();
    engine.setDocumentation("id-n2", "Customers");
    expect(engine.toModel().elements.find((e) => e.id === "id-data")!.documentation).toBe("Customers");
    engine.setDocumentation("id-n2", "   ");
    expect(engine.toModel().elements.find((e) => e.id === "id-data")!.documentation).toBeUndefined();
    expect(onChange).toHaveBeenCalledTimes(2);
    engine.undo();
    expect(engine.itemInfo("id-n2")!.documentation).toBe("Customers");
    expect(engine.setDocumentation("nope", "x")).toBeUndefined();
  });

  it("names a relationship, and an empty name removes it (only an element always has one)", () => {
    const { engine } = setup();
    engine.setName("id-c1", " reads ");
    expect(engine.toModel().relationships.find((r) => r.id === "id-rel-access")!.name).toBe("reads");
    engine.setName("id-c1", "");
    expect("name" in engine.toModel().relationships.find((r) => r.id === "id-rel-access")!).toBe(false);
    engine.setName("id-n1", "");
    expect(engine.toModel().elements.find((e) => e.id === "id-app")!.name).toBe("");
  });

  it("sets the user's properties: new names get a definition, the card link is kept, blank names are dropped", () => {
    const { engine, onChange } = setup();
    engine.setUserProperties("id-n1", [{ name: " owner ", value: "Ann" }, { name: "", value: "ignored" }, { name: "tier", value: "1" }]);
    expect(engine.itemInfo("id-n1")!.properties).toEqual([{ name: "owner", value: "Ann" }, { name: "tier", value: "1" }]);
    expect(engine.itemInfo("id-n1")!.cardId).toBe("c1");
    let model = engine.toModel();
    expect(model.propertyDefinitions.map((d) => d.name)).toEqual(["turboea:cardId", "owner", "tier"]);
    expect(model.propertyDefinitions.every((d) => /^[A-Za-z][\w.-]*$/.test(d.id))).toBe(true);

    // the same names reuse the definitions; a repeated name keeps the last value
    engine.setUserProperties("id-n2", [{ name: "owner", value: "A" }, { name: "owner", value: "B" }]);
    model = engine.toModel();
    expect(model.propertyDefinitions).toHaveLength(3);
    expect(engine.itemInfo("id-n2")!.properties).toEqual([{ name: "owner", value: "B" }]);
    expect(onChange).toHaveBeenCalledTimes(2);

    // unchanged: no command
    engine.setUserProperties("id-n2", [{ name: "owner", value: "B" }]);
    expect(onChange).toHaveBeenCalledTimes(2);
    engine.undo();
    expect(engine.itemInfo("id-n2")!.properties).toEqual([]);

    // a relationship takes properties too, and none removes them
    engine.setUserProperties("id-c1", [{ name: "since", value: "2020" }]);
    expect(engine.itemInfo("id-c1")!.properties).toEqual([{ name: "since", value: "2020" }]);
    engine.setUserProperties("id-c1", []);
    expect(engine.itemInfo("id-c1")!.properties).toEqual([]);
    expect(engine.setUserProperties("nope", [])).toBeUndefined();
  });

  it("round-trips the user's properties through the Exchange writer and reader", () => {
    const { engine } = setup();
    engine.setUserProperties("id-n1", [{ name: "owner", value: "Ann & Bob" }]);
    const again = new ArchimateEngine({ container: document.createElement("div"), bridge, enterpriseObjects });
    again.load(readExchange(writeExchange(engine.toModel())));
    expect(again.itemInfo("id-n1")!.properties).toEqual([{ name: "owner", value: "Ann & Bob" }]);
    expect(again.itemInfo("id-n1")!.cardId).toBe("c1");
  });
});

describe("ArchimateEngine: element fill color", () => {
  const nodeStyle = (m: ArchimateModel, id: string) => m.views[0].nodes.find((n) => n.id === id)!.style;

  it("sets a fill color on one or several elements as one undoable command; null clears it; a relationship or unknown id is a no-op", () => {
    const { engine, onChange } = setup();
    engine.setStyle(["id-n1"], { r: 10, g: 20, b: 30 });
    expect(nodeStyle(engine.toModel(), "id-n1")).toEqual({ fillColor: { r: 10, g: 20, b: 30 } });
    expect(onChange).toHaveBeenCalledTimes(1);

    onChange.mockClear();
    engine.setStyle(["id-n1", "id-n2"], { r: 1, g: 2, b: 3 });
    const model = engine.toModel();
    expect(nodeStyle(model, "id-n1")).toEqual({ fillColor: { r: 1, g: 2, b: 3 } });
    expect(nodeStyle(model, "id-n2")).toEqual({ fillColor: { r: 1, g: 2, b: 3 } });
    expect(onChange).toHaveBeenCalledTimes(1);

    onChange.mockClear();
    engine.setStyle(["id-n1"], null);
    expect(nodeStyle(engine.toModel(), "id-n1")).toBeUndefined();
    engine.undo();
    expect(nodeStyle(engine.toModel(), "id-n1")).toEqual({ fillColor: { r: 1, g: 2, b: 3 } });

    onChange.mockClear();
    engine.setStyle(["id-c1"], { r: 5, g: 5, b: 5 }); // a relationship has no fill
    engine.setStyle(["nope"], { r: 5, g: 5, b: 5 });
    engine.setStyle(["id-n2"], { r: 1, g: 2, b: 3 }); // already that color: unchanged
    expect(onChange).not.toHaveBeenCalled();
    expect(MODEL).toEqual(PRISTINE);
  });

  it("round-trips a fill color through the Exchange writer and reader", () => {
    const { engine } = setup();
    engine.setStyle(["id-n1"], { r: 9, g: 8, b: 7 });
    const again = new ArchimateEngine({ container: document.createElement("div"), bridge, enterpriseObjects });
    again.load(readExchange(writeExchange(engine.toModel())));
    expect(nodeStyle(again.toModel(), "id-n1")).toEqual({ fillColor: { r: 9, g: 8, b: 7 } });
  });
});

describe("ArchimateEngine: a note", () => {
  /** Drops a fresh note onto the canvas, for `get`'s own engine. */
  function addNote(env: ReturnType<typeof setup>): Shape {
    const modeling = env.get<Modeling>("modeling");
    const factory = env.get<{ createShape(attrs: unknown): Shape }>("elementFactory");
    const root = env.get<{ getRootElement(): unknown }>("canvas").getRootElement();
    return modeling.createShape(factory.createShape({ isNote: true }), { x: 700, y: 300 }, root) as Shape;
  }

  it("itemInfo reports kind note, type Note, its text as name, no documentation, no card, no properties", () => {
    const env = setup();
    const note = addNote(env);
    const info = env.engine.itemInfo(note.id)!;
    expect(info).toEqual({ id: note.id, kind: "note", type: "Note", name: "", documentation: "", cardId: null, properties: [] });
    env.engine.setName(note.id, "Ask the team");
    expect(env.engine.itemInfo(note.id)!.name).toBe("Ask the team");
    expect(env.engine.selectedItem()).toBeNull(); // nothing selected yet
  });

  it("setDocumentation and setUserProperties are a no-op on a note", () => {
    const env = setup();
    const note = addNote(env);
    env.onChange.mockClear();
    env.engine.setDocumentation(note.id, "Some text");
    env.engine.setUserProperties(note.id, [{ name: "a", value: "b" }]);
    expect(env.engine.itemInfo(note.id)).toMatchObject({ documentation: "", properties: [] });
    expect(env.onChange).not.toHaveBeenCalled();
  });

  it("round-trips through the Exchange writer and reader, never written as an element", () => {
    const env = setup();
    const note = addNote(env);
    env.engine.setName(note.id, "Ask the team");
    const model = env.engine.toModel();
    expect(model.elements.some((e) => e.id === note.id)).toBe(false);
    expect(model.views[0].notes).toEqual([
      expect.objectContaining({ id: note.id, text: "Ask the team" }),
    ]);
    const again = new ArchimateEngine({ container: document.createElement("div"), bridge, enterpriseObjects });
    again.load(readExchange(writeExchange(model)));
    expect(again.itemInfo(note.id)).toEqual({
      id: note.id, kind: "note", type: "Note", name: "Ask the team", documentation: "", cardId: null, properties: [],
    });
  });
});

describe("ArchimateEngine: a custom Enterprise Object", () => {
  const AI_MODEL: EnterpriseObject = {
    key: "AIModel", name: "AI Model", description: null, icon: "smart_toy", color: "#ab12cd",
    layer: "application", is_standard: false, is_locked: false, is_hidden: false, sort_order: 0, card_mappings: [],
  };

  /** Its own engine (not the shared `setup()`, since it needs the registry row), with one custom
   *  object already on the canvas alongside the regular fixture elements. */
  function setupCustom() {
    const container = document.createElement("div");
    const onChange = vi.fn();
    const engine = new ArchimateEngine({ container, bridge, enterpriseObjects: [AI_MODEL], onChange });
    engine.load(MODEL);
    const get = <T,>(name: string) => (engine as unknown as { diagram: { get(n: string): T } }).diagram.get(name);
    const modeling = get<Modeling>("modeling");
    const factory = get<{ createShape(attrs: unknown): Shape }>("elementFactory");
    const root = get<{ getRootElement(): unknown }>("canvas").getRootElement();
    const shape = modeling.createShape(factory.createShape({ enterpriseObjectKey: "AIModel" }), { x: 700, y: 300 }, root) as Shape;
    return { container, engine, onChange, get, shape };
  }

  it("selecting it (what every drop does automatically) never throws -- itemInfo degrades like a note's: no card, no properties", () => {
    const { engine, get, shape } = setupCustom();
    // This is exactly what a palette drop does next (dropAtCentre selects the new shape, which
    // fires onSelect -> the page calls selectedItem() -> itemInfo()): regression coverage for a
    // crash that only showed up once a custom object went through the real engine, not just the
    // palette/factory/renderer in isolation.
    expect(() => get<Selection>("selection").select(shape)).not.toThrow();
    expect(() => engine.selectedItem()).not.toThrow();
    const info = engine.itemInfo(shape.id);
    expect(info).toEqual({ id: shape.id, kind: "note", type: "Note", name: "", documentation: "", cardId: null, properties: [], defaultColor: "#ab12cd" });
    engine.setName(shape.id, "Fraud Detector");
    expect(engine.itemInfo(shape.id)!.name).toBe("Fraud Detector");
  });

  it("setDocumentation and setUserProperties are a no-op, same as a note's", () => {
    const { engine, onChange, shape } = setupCustom();
    onChange.mockClear();
    expect(() => engine.setDocumentation(shape.id, "Some text")).not.toThrow();
    expect(() => engine.setUserProperties(shape.id, [{ name: "a", value: "b" }])).not.toThrow();
    expect(engine.itemInfo(shape.id)).toMatchObject({ documentation: "", properties: [] });
    expect(onChange).not.toHaveBeenCalled();
  });

  it("elementInfo returns null for it rather than throwing (no type, no card to report)", () => {
    const { engine, shape } = setupCustom();
    expect(() => engine.elementInfo(shape.id)).not.toThrow();
    expect(engine.elementInfo(shape.id)).toBeNull();
  });

  it("toModel() does not throw with a custom object on the canvas, and saves it as a note -- the rest of the diagram still round-trips", () => {
    const { engine, shape } = setupCustom();
    engine.setName(shape.id, "Fraud Detector");
    expect(() => engine.toModel()).not.toThrow();
    const model = engine.toModel();
    // True round-trip (re-importing it as the SAME custom type) is still out of scope: it
    // degrades to a plain note, same shape/text as a real Note, instead of being silently
    // dropped (which was real data loss).
    expect(model.elements.some((e) => e.id === shape.businessObject.id)).toBe(false);
    expect(model.views[0].notes.find((n) => n.id === shape.id)).toMatchObject({ text: "Fraud Detector" });
    expect(model.views[0].nodes.some((n) => n.id === shape.id)).toBe(false);
    // the fixture's own elements are untouched by the custom object's presence
    expect(model.elements.find((e) => e.id === "id-app")).toBeDefined();
    expect(model).toEqual(engine.toModel()); // stable, not crashing on repeat either
  });
});

describe("ArchimateEngine: the model's own properties", () => {
  it("reads [] when the model has none, and resolves names from propertyDefinitions", () => {
    const { engine } = setup();
    expect(engine.modelProperties()).toEqual([]);
  });

  it("sets, reuses definitions for repeated names and marks the diagram changed without a command", () => {
    const { engine, onChange } = setup();
    engine.setModelProperties([{ name: " owner ", value: "Team A" }, { name: "", value: "ignored" }]);
    expect(engine.modelProperties()).toEqual([{ name: "owner", value: "Team A" }]);
    expect(onChange).toHaveBeenCalledTimes(1);
    const model = engine.toModel();
    expect(model.properties).toHaveLength(1);
    const def = model.propertyDefinitions.find((d) => d.name === "owner")!;
    expect(def).toBeDefined();
    expect(model.properties[0]).toEqual({ ref: def.id, value: "Team A" });

    // unchanged: no further onChange
    engine.setModelProperties([{ name: "owner", value: "Team A" }]);
    expect(onChange).toHaveBeenCalledTimes(1);

    // a second property reuses no definition name clash and both are kept
    engine.setModelProperties([{ name: "owner", value: "Team A" }, { name: "tier", value: "1" }]);
    expect(engine.toModel().propertyDefinitions.filter((d) => d.name === "owner")).toHaveLength(1);
    expect(engine.modelProperties()).toEqual([{ name: "owner", value: "Team A" }, { name: "tier", value: "1" }]);
  });

  it("is not a diagram-js command: no undo entry, but toModel() reflects it", () => {
    const { engine } = setup();
    expect(engine.canUndo()).toBe(false);
    engine.setModelProperties([{ name: "owner", value: "Team A" }]);
    expect(engine.canUndo()).toBe(false);
    expect(engine.toModel().properties).toEqual([{ ref: expect.stringMatching(/^propid-/), value: "Team A" }]);
  });

  it("round-trips through the Exchange writer and reader", () => {
    const { engine } = setup();
    engine.setModelProperties([{ name: "owner", value: "Team A & B" }]);
    const again = new ArchimateEngine({ container: document.createElement("div"), bridge, enterpriseObjects });
    again.load(readExchange(writeExchange(engine.toModel())));
    expect(again.modelProperties()).toEqual([{ name: "owner", value: "Team A & B" }]);
  });
});
