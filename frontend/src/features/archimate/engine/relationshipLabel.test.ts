import { describe, expect, it } from "vitest";
import { relationshipLabelPlacement } from "./relationshipLabel";
import { fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type Canvas from "diagram-js/lib/core/Canvas";
import type Dragging from "diagram-js/lib/features/dragging/Dragging";
import type DirectEditing from "diagram-js-direct-editing/lib/DirectEditing";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type Selection from "diagram-js/lib/features/selection/Selection";
import { installSvgStubs } from "@/test/svgStubs";
import { MODEL } from "@/test/archimateModel";
import { makeBridge } from "@/test/archimateBridge";
import { ArchimateEngine } from "./ArchimateEngine";

beforeAll(installSvgStubs);
const hitTestDescriptor = Object.getOwnPropertyDescriptor(document, "elementFromPoint");
afterEach(() => {
  if (hitTestDescriptor) Object.defineProperty(document, "elementFromPoint", hitTestDescriptor);
  else Reflect.deleteProperty(document, "elementFromPoint");
});

it("keeps a diagonal relationship name above the line hit area through redraw and undo", () => {
  const container = document.createElement("div");
  document.body.append(container);
  const engine = new ArchimateEngine({ container, bridge: makeBridge(), enterpriseObjects: [] });
  const model = structuredClone(MODEL);
  model.relationships.find(relationship => relationship.id === "id-rel-access")!.type = "Serving";
  engine.load(model);
  const get = <T,>(key: string) => (engine as unknown as { diagram: { get(key: string): T } }).diagram.get(key);
  const gfx = get<ElementRegistry>("elementRegistry").getGraphics("id-c1");
  const assertNameAboveHit = () => {
    const text = gfx.querySelector("[data-relationship-name]")!;
    const hit = gfx.querySelector(".djs-hit-stroke")!;
    expect(gfx.firstElementChild).toHaveClass("djs-visual");
    expect(text.parentElement).toBe(gfx);
    expect(hit.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(gfx.querySelectorAll("[data-relationship-name]")).toHaveLength(1);
    return { text, hit };
  };
  const { text, hit } = assertNameAboveHit();
  fireEvent.click(hit);
  expect(engine.selection()).toEqual(["id-c1"]);
  get<Selection>("selection").select([]);
  fireEvent.click(text);
  expect(engine.selection()).toEqual(["id-c1"]);
  engine.setName("id-c1", "Renamed foreground label");
  expect(assertNameAboveHit().text).toHaveTextContent("Renamed foreground label");
  engine.setConnectionRouting("id-c1", "orthogonal");
  assertNameAboveHit();
  engine.undo();
  assertNameAboveHit();
  engine.setName("id-c1", "");
  expect(gfx.querySelector("[data-relationship-name]")).toBeNull();
  expect(gfx.querySelector(".djs-hit-stroke")).not.toBeNull();
  engine.undo();
  assertNameAboveHit();
  engine.destroy();
  container.remove();
});

it("drags a name in canvas units at zoom 2, cancels and nudges without moving the route", async () => {
  const container = document.createElement("div");
  document.body.append(container);
  Object.defineProperty(document, "elementFromPoint", { configurable: true, value: () => container.querySelector("svg") });
  const engine = new ArchimateEngine({ container, bridge: makeBridge(), enterpriseObjects: [] });
  engine.load(MODEL);
  const get = <T,>(key: string) => (engine as unknown as { diagram: { get(key: string): T } }).diagram.get(key);
  get<Canvas>("canvas").zoom(2);
  const route = structuredClone(engine.toModel().views[0].connections[0].bendpoints);
  const name = () => container.querySelector('[data-relationship-name="id-c1"]')!;
  const user = userEvent.setup();
  await user.click(name());
  expect(engine.selection()).toEqual(["id-c1"]);
  expect(engine.itemInfo("id-c1")?.appearance).toBeUndefined();
  await user.dblClick(name());
  expect(engine.selection()).toEqual(["id-c1"]);
  expect(get<DirectEditing>("directEditing").isActive()).toBe(true);
  get<DirectEditing>("directEditing").cancel();
  const unchanged = engine.toModel();
  fireEvent.mouseDown(name(), { button: 0, clientX: 100, clientY: 100 });
  get<Dragging>("dragging").move(new MouseEvent("mousemove", { clientX: 140, clientY: 88 }));
  get<Dragging>("dragging").move(new MouseEvent("mousemove", { clientX: 100, clientY: 100 }));
  get<Dragging>("dragging").end(new MouseEvent("mouseup", { clientX: 100, clientY: 100 }));
  expect(engine.toModel()).toEqual(unchanged);
  fireEvent.mouseDown(name(), { button: 0, clientX: 100, clientY: 100 });
  expect(get<Dragging>("dragging").context()).toBeDefined();
  get<Dragging>("dragging").move(new MouseEvent("mousemove", { clientX: 140, clientY: 88 }));
  expect(engine.itemInfo("id-c1")?.appearance).toBeUndefined();
  expect(engine.toModel().views[0].connections[0].appearance).toBeUndefined();
  get<Dragging>("dragging").end(new MouseEvent("mouseup", { clientX: 140, clientY: 88 }));
  expect(engine.itemInfo("id-c1")?.appearance).toMatchObject({ dx: 20, dy: -6 });
  expect(engine.toModel().views[0].connections[0].bendpoints).toEqual(route);
  engine.undo();
  expect(engine.itemInfo("id-c1")?.appearance).toBeUndefined();
  engine.redo();
  fireEvent.mouseDown(name(), { button: 0, clientX: 100, clientY: 100 });
  get<Dragging>("dragging").move(new MouseEvent("mousemove", { clientX: 180, clientY: 100 }));
  fireEvent.keyUp(document, { key: "Escape", code: "Escape", keyCode: 27 });
  expect(engine.itemInfo("id-c1")?.appearance).toMatchObject({ dx: 20, dy: -6 });
  fireEvent.keyDown(name(), { key: "ArrowRight" });
  expect(engine.itemInfo("id-c1")?.appearance).toMatchObject({ dx: 21, dy: -6 });
  engine.setAppearance(["id-c1"], { dx: 100000, dy: -100000 });
  fireEvent.keyDown(name(), { key: "ArrowRight" });
  fireEvent.keyDown(name(), { key: "ArrowUp" });
  expect(engine.itemInfo("id-c1")?.appearance).toMatchObject({ dx: 100000, dy: -100000 });
  engine.setFormattingEnabled(false);
  fireEvent.keyDown(name(), { key: "ArrowLeft" });
  expect(engine.itemInfo("id-c1")?.appearance?.dx).toBe(100000);
  engine.destroy();
  container.remove();
});

describe("relationship label placement", () => {
  const route = [
    { x: 0, y: 0 },
    { x: 100, y: 0 },
    { x: 100, y: 200 },
  ];
  it("uses the length midpoint with zero offset", () => {
    expect(relationshipLabelPlacement(route)).toEqual({ x: 100, y: 50, rotation: 0 });
  });
  it("keeps canvas offsets when a bent route reverses", () => {
    expect(relationshipLabelPlacement([...route].reverse(), 30, -20)).toEqual({
      x: 130,
      y: 30,
      rotation: 0,
    });
  });
  it("rotates vertical text counterclockwise about the offset position", () => {
    expect(relationshipLabelPlacement(route, -25, -60, "vertical")).toEqual({
      x: 75,
      y: -10,
      rotation: -90,
    });
  });
});
