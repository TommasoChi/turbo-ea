import Diagram from "diagram-js";
import type CommandStack from "diagram-js/lib/command/CommandStack";
import type Canvas from "diagram-js/lib/core/Canvas";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type { Connection, Shape } from "diagram-js/lib/model/Types";
import type { ElementType } from "../taxonomy/elements";
import { withBridge } from "@/test/archimateBridge";
import { installSvgStubs } from "@/test/svgStubs";
import type ArchimateElementFactory from "./ArchimateElementFactory";
import type ArchimateModeling from "./ArchimateModeling";
import { readSyncLink, withSyncLink } from "../exchange/exchangeModel";
import { ArchimateEngine } from "./ArchimateEngine";
import { makeBridge } from "@/test/archimateBridge";
import { MODEL } from "@/test/archimateModel";
import { withCardId } from "../exchange/exchangeModel";
import { readExchange } from "../exchange/readExchange";
import { writeExchange } from "../exchange/writeExchange";
import { syncStatus } from "../sync/status";

beforeAll(installSvgStubs);

function setup() {
  const container = document.createElement("div");
  const diagram = new Diagram({ canvas: { container }, modules: withBridge() });
  const modeling = diagram.get<ArchimateModeling>("modeling");
  const factory = diagram.get<ArchimateElementFactory>("elementFactory");
  const root = diagram.get<Canvas>("canvas").getRootElement();
  const add = (x: number, elementType: ElementType = "BusinessActor") =>
    modeling.createShape(factory.createShape({ elementType }), { x, y: 100 }, root) as Shape;
  return {
    modeling, add, a: add(100), b: add(400), c: add(700),
    factory, root,
    registry: diagram.get<ElementRegistry>("elementRegistry"),
    commandStack: diagram.get<CommandStack>("commandStack"),
  };
}

describe("ModelSync", () => {
  it("keeps linkage when reconnecting to another occurrence of the same model endpoint", () => {
    const { modeling, a, b, commandStack, factory, root } = setup();
    const other = modeling.createShape(factory.createShape({ businessObject: b.businessObject, fromModel: true }), { x: 1000, y: 100 }, root) as Shape;
    const conn = modeling.connect(a, b, { relationship: "Assignment" }) as Connection;
    const link = { intent: "inventory" as const, relationId: "11111111-1111-4111-8111-111111111111", relationType: "assigned" };
    Object.assign(conn.businessObject, withSyncLink(conn.businessObject, link));
    modeling.reconnectEnd(conn, other, { x: 1060, y: 120 });
    expect(conn.target).toBe(other);
    expect(readSyncLink(conn.businessObject)).toEqual(link);
    commandStack.undo();
    expect(readSyncLink(conn.businessObject)).toEqual(link);
  });

  it.each(["inventory", "diagram-only"] as const)("persists reconnect semantics for %s through undo, redo and Exchange reopen", intent => {
    const engine = new ArchimateEngine({ container: document.createElement("div"), bridge: makeBridge(), enterpriseObjects: [] });
    const model = structuredClone(MODEL);
    model.elements[1] = withCardId(model.elements[1], "c3");
    model.elements[2] = withCardId(model.elements[2], "c2");
    model.views[0].nodes.push({ id: "third", elementRef: "id-node", x: 500, y: 100, width: 120, height: 55, parent: null });
    const link = intent === "inventory" ? { intent, relationId: "11111111-1111-4111-8111-111111111111", relationType: "uses" } : { intent };
    model.relationships[1] = withSyncLink(model.relationships[1], link);
    engine.load(model);
    const diagram = (engine as unknown as { diagram: { get<T>(name: string): T } }).diagram;
    const registry = diagram.get<ElementRegistry>("elementRegistry");
    const connection = registry.get("id-c1") as Connection;
    diagram.get<ArchimateModeling>("modeling").reconnectEnd(connection, registry.get("third") as Shape, { x: 500, y: 120 });
    const expected = intent === "inventory" ? null : link;
    expect(readSyncLink(connection.businessObject)).toEqual(expected);
    engine.undo();
    expect(connection.businessObject.target).toBe("id-data");
    expect(readSyncLink(connection.businessObject)).toEqual(link);
    engine.redo();
    const reopened = readExchange(writeExchange(engine.toModel()));
    expect(reopened.relationships[1].target).toBe("id-node");
    expect(readSyncLink(reopened.relationships[1])).toEqual(expected);
    expect(syncStatus(reopened, null).get("id-rel-access")).toBe(intent === "inventory" ? "pending" : "diagram-only");
    engine.load(reopened);
    expect(engine.toModel().relationships[1].target).toBe("id-node");
    engine.destroy();
  });
  it("clears the exact inventory link on reconnect and restores it with the ends on undo", () => {
    const { modeling, a, b, c, commandStack } = setup();
    const conn = modeling.connect(a, b, { relationship: "Assignment" }) as Connection;
    const link = { intent: "inventory" as const, relationId: "11111111-1111-4111-8111-111111111111", relationType: "assigned" };
    Object.assign(conn.businessObject, withSyncLink(conn.businessObject, link));
    modeling.updateWaypoints(conn, [{ x: 100, y: 100 }, { x: 200, y: 200 }, { x: 400, y: 100 }]);
    expect(readSyncLink(conn.businessObject)).toEqual(link);
    modeling.reconnectEnd(conn, c, { x: 760, y: 127 });
    expect(readSyncLink(conn.businessObject)).toBeNull();
    expect(conn.businessObject.target).toBe(c.businessObject.id);
    commandStack.undo();
    expect(readSyncLink(conn.businessObject)).toEqual(link);
    expect(conn.businessObject.target).toBe(b.businessObject.id);
    commandStack.redo();
    expect(readSyncLink(conn.businessObject)).toBeNull();
  });
  it("keeps the relationship endpoints equal to the connected elements", () => {
    const { modeling, a, b, c, commandStack } = setup();
    const conn = modeling.connect(a, b, { relationship: "Assignment" }) as Connection;
    expect(conn.businessObject).toMatchObject({ type: "Assignment", source: a.businessObject.id, target: b.businessObject.id });
    modeling.reconnectEnd(conn, c, { x: 760, y: 127 });
    expect(conn.businessObject.target).toBe(c.businessObject.id);
    commandStack.undo();
    expect(conn.businessObject.target).toBe(b.businessObject.id);
    commandStack.redo();
    expect(conn.businessObject.target).toBe(c.businessObject.id);
  });

  it("crops a new connection at the outlines and keeps its bendpoints when an end moves", () => {
    const { modeling, a, b } = setup();
    // a is centred on (100, 100): 120 x 55, so its bottom edge is y = 127.5.
    const conn = modeling.connect(a, b, {
      relationship: "Assignment", waypoints: [{ x: 100, y: 100 }, { x: 300, y: 300 }, { x: 400, y: 100 }],
    }) as Connection;
    // (the docking rounds the intersection to whole pixels)
    expect(conn.waypoints[0]).toMatchObject({ x: 127, y: 127 });
    expect(conn.waypoints[1]).toEqual({ x: 300, y: 300 });
    modeling.moveShape(a, { x: 0, y: -50 });
    expect(conn.waypoints).toHaveLength(3);
    expect(conn.waypoints[1]).toMatchObject({ x: 300, y: 300 });
    expect(conn.waypoints[0]).toMatchObject({ x: 122, y: 77 });
  });

  it("crops at the real outline of the shape: an ellipse is cut earlier than its box", () => {
    const { modeling, add, b } = setup();
    const value = add(1000, "Value"); // 120 x 55 around (1000, 100)
    const conn = modeling.connect(value, b, {
      relationship: "Influence", waypoints: [{ x: 1000, y: 100 }, { x: 1200, y: 300 }, { x: 400, y: 100 }],
    }) as Connection;
    // on the diagonal the ellipse x^2/60^2 + y^2/27.5^2 = 1 is met 25 px from the centre (the box would give 27.5)
    const [{ x, y }] = conn.waypoints;
    expect(x - 1000).toBeCloseTo(25, 0);
    expect(y - 100).toBeCloseTo(25, 0);
    expect(x - 1000).toBeLessThan(27);
  });

  it("removes the connections of a deleted shape", () => {
    const { modeling, a, b, registry } = setup();
    const conn = modeling.connect(a, b, { relationship: "Assignment" }) as Connection;
    modeling.removeElements([a]);
    expect(registry.get(conn.id)).toBeUndefined();
    expect(registry.get(b.id)).toBe(b);
  });
});
