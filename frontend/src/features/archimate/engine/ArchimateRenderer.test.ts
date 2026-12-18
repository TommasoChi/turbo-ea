import Diagram from "diagram-js";
import type Canvas from "diagram-js/lib/core/Canvas";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type GraphicsFactory from "diagram-js/lib/core/GraphicsFactory";
import type { Connection, Shape } from "diagram-js/lib/model/Types";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import { tint } from "@/lib/color";
import type { EnterpriseObject } from "@/types";
import { withBridge } from "@/test/archimateBridge";
import { installSvgStubs } from "@/test/svgStubs";
import { CARD_ID_DEFINITION, type ModelElement } from "../exchange/exchangeModel";
import { noteBodyPath, translatePath } from "./notation";
import type { ElementType } from "../taxonomy/elements";
import type ArchimateElementFactory from "./ArchimateElementFactory";
import type ArchimateModeling from "./ArchimateModeling";
import { attr as svgAttr } from "tiny-svg";
import { MODEL } from "@/test/archimateModel";
import { readExchange } from "../exchange/readExchange";
import { writeExchange } from "../exchange/writeExchange";
import { importView } from "./viewIO";
import { wrapText } from "./ArchimateRenderer";

beforeAll(installSvgStubs);

function setup(enterpriseObjects: EnterpriseObject[] = []) {
  const container = document.createElement("div");
  const diagram = new Diagram({ canvas: { container }, modules: withBridge(undefined, enterpriseObjects) });
  const factory = diagram.get<ArchimateElementFactory>("elementFactory");
  const modeling = diagram.get<ArchimateModeling>("modeling");
  const canvas = diagram.get<Canvas>("canvas");
  const registry = diagram.get<ElementRegistry>("elementRegistry");
  const root = canvas.getRootElement();
  let x = 100;
  const add = (type: ElementType, attrs: Record<string, unknown> = {}, name = "") => {
    const shape = modeling.createShape(factory.createShape({ elementType: type, name, ...attrs }), { x: (x += 300), y: 100 }, root);
    return shape as Shape;
  };
  const addNote = (name = "") => {
    const shape = modeling.createShape(factory.createShape({ isNote: true, name }), { x: (x += 300), y: 100 }, root);
    return shape as Shape;
  };
  const addCustom = (enterpriseObjectKey: string, name = "") => {
    const shape = modeling.createShape(factory.createShape({ enterpriseObjectKey, name }), { x: (x += 300), y: 100 }, root);
    return shape as Shape;
  };
  const gfx = (e: Shape | Connection) => registry.getGraphics(e) as SVGGElement;
  return { diagram, container, factory, modeling, canvas, registry, root, add, addNote, addCustom, gfx };
}

/** diagram-js's tiny-svg sets the CSS-property attributes (fill, stroke, markers...) as inline style. */
const css = (el: Element | null | undefined, name: string): string | undefined =>
  el ? (svgAttr(el as SVGElement, name) as string) || undefined : undefined;

const NAME_LINES = (g: Element) => [...g.querySelectorAll("text.archimate-name tspan")].map((t) => t.textContent);

describe("ArchimateRenderer: shapes", () => {
  it("reserves space before a custom registry icon for a formatted name", () => {
    const { addCustom, modeling, gfx, diagram } = setup([{ key: "custom", icon: "apps", color: "#123456" } as EnterpriseObject]);
    const shape = addCustom("custom", "Example");
    modeling.setAppearance([shape], { font: "Georgia", horizontal: "right" });
    expect(gfx(shape).querySelector(".archimate-glyph")?.textContent).toBe("apps");
    expect(Number(gfx(shape).querySelector(".archimate-name")?.getAttribute("x"))).toBe(shape.width - 32);
    diagram.destroy();
  });
  it("preserves a manual layer-colour fill over a linked card's distinct tint", () => {
    const { add, modeling, gfx, diagram } = setup();
    const shape = add("ApplicationComponent");
    modeling.updateProperties(shape, { cardId: "linked" });
    const renderer = diagram.get<import("./ArchimateRenderer").default>("archimateRenderer");
    renderer.setCardAppearance(new Map([["linked", { name: "Linked", color: ARCHIMATE_LAYER_COLORS.technology.stroke }]]), true, false);
    diagram.get<GraphicsFactory>("graphicsFactory").update("shape", shape, gfx(shape));
    expect(css(gfx(shape).querySelector(".archimate-body"), "fill")).toBe(tint(ARCHIMATE_LAYER_COLORS.technology.stroke));
    const fill = ARCHIMATE_LAYER_COLORS.application.fill;
    const color = { r: parseInt(fill.slice(1, 3), 16), g: parseInt(fill.slice(3, 5), 16), b: parseInt(fill.slice(5, 7), 16) };
    modeling.setAppearance([shape], { fillColor: color });
    expect(css(gfx(shape).querySelector(".archimate-body"), "fill")).toBe(fill);
    diagram.get<import("diagram-js/lib/command/CommandStack").default>("commandStack").undo();
    expect(css(gfx(shape).querySelector(".archimate-body"), "fill")).toBe(tint(ARCHIMATE_LAYER_COLORS.technology.stroke));
    diagram.destroy();
  });
  it("retains the full accessible name when no text line fits", () => {
    const { add, gfx, diagram } = setup();
    const shape = add("ApplicationComponent", { height: 24, appearance: { size: 48 } }, "Full accessible name");
    expect(gfx(shape).querySelectorAll(".archimate-name tspan")).toHaveLength(0);
    expect(gfx(shape).querySelector(".djs-visual")).toHaveAttribute("aria-label", "Full accessible name");
    diagram.destroy();
  });
  it.each(["Meaning", "Representation", "Deliverable"] as const)("formats the name inside %s's body", type => {
    const { add, gfx, diagram } = setup();
    const shape = add(type, { width: 240, height: 140, appearance: { size: 28, color: [90, 20, 120], horizontal: "right", vertical: "bottom" } }, "Example");
    const text = gfx(shape).querySelector(".archimate-name")!;
    expect(css(text, "font-size")).toBe("28px");
    expect(css(text, "fill")).toBe("#5a1478");
    expect(css(text, "text-anchor")).toBe("end");
    expect(Number(text.getAttribute("y"))).toBeGreaterThan(80);
    diagram.destroy();
  });
  it("preserves plain note and custom-name wrapping when no text override exists", () => {
    const { addNote, addCustom, gfx, diagram } = setup();
    const name = "abcdefghijabcdefghijabcdefghijabcdefghij";
    expect(NAME_LINES(gfx(addNote(name)))).toEqual([name.slice(0, 20), name.slice(20)]);
    expect(NAME_LINES(gfx(addCustom("custom", name)))).toEqual([name.slice(0, 20), name.slice(20)]);
    diagram.destroy();
  });
  it("renders independent outline and measured name formatting, including Label overrides", () => {
    const { add, addNote, gfx, diagram } = setup();
    const appearance = { font: "Georgia", size: 28, color: [90, 20, 120], horizontal: "right", vertical: "bottom" };
    const shape = add("ApplicationComponent", { style: { lineColor: { r: 12, g: 34, b: 56 } }, appearance }, "Full accessible long name");
    expect(css(gfx(shape).querySelector(".archimate-body"), "stroke")).toBe("#0c2238");
    const text = gfx(shape).querySelector(".archimate-name")!;
    expect(css(text, "font-family")).toBe("Georgia, sans-serif");
    expect(css(text, "font-size")).toBe("28px");
    expect(css(text, "text-anchor")).toBe("end");
    expect(gfx(shape).textContent).toContain("Full accessible long name");
    const note = addNote("Plain");
    note.appearance = { ...appearance, fill: [10, 20, 30], border: [30, 20, 10] };
    diagram.get<GraphicsFactory>("graphicsFactory").update("shape", note, gfx(note));
    expect(css(gfx(note).querySelector(".archimate-body"), "fill")).toBe("#0a141e");
    expect(css(gfx(note).querySelector(".archimate-body"), "stroke")).toBe("#1e140a");
    diagram.destroy();
  });

  it("keeps marker colours isolated and applies the same name offset and rotation to SVG", () => {
    const { add, modeling, gfx, diagram, container } = setup();
    const a = add("BusinessActor"), b = add("BusinessActor");
    const first = modeling.connect(a, b, { relationship: "Serving", style: { lineColor: { r: 12, g: 34, b: 56 } }, appearance: { dx: 20, dy: -6, orientation: "vertical" } }) as Connection;
    modeling.updateProperties(first, { name: "serves" });
    const second = modeling.connect(a, b, { relationship: "Serving", style: { lineColor: { r: 90, g: 80, b: 70 } } }) as Connection;
    const path = gfx(first).querySelector(".archimate-line");
    const other = gfx(second).querySelector(".archimate-line");
    expect(css(path, "stroke")).toBe("#0c2238");
    expect(css(path, "marker-end")).not.toBe(css(other, "marker-end"));
    expect(container.querySelector("defs")?.innerHTML).toContain("#0c2238");
    expect(gfx(first).querySelector(".archimate-name")?.getAttribute("transform")).toContain("rotate(-90");
    expect(css(gfx(first).querySelector(".archimate-name"), "pointer-events")).toBe("all");
    diagram.destroy();
  });
  it("keeps pending body, line and markers at half opacity while text and manual fill remain intact", () => {
    const { add, modeling, gfx, diagram, container } = setup();
    const a = add("BusinessActor", { appearance: { localName: "Local" }, style: { fillColor: { r: 12, g: 34, b: 56 } } }, "Shared");
    const b = add("BusinessActor");
    const line = modeling.connect(a, b, { relationship: "Serving", name: "serves" }) as Connection;
    modeling.updateProperties(line, { name: "serves" });
    const renderer = diagram.get<import("./ArchimateRenderer").default>("archimateRenderer");
    modeling.updateProperties(a, { cardId: "linked" });
    a.appearance = { localName: "Local" };
    renderer.setCardAppearance(new Map([["linked", { name: "Inventory name", color: ARCHIMATE_LAYER_COLORS.technology.stroke }]]), true, true);
    renderer.setSyncStatus(new Map([[a.id, "pending"], [line.businessObject.id, "pending"]]), status => `Status: ${status}`);
    const graphics = diagram.get<GraphicsFactory>("graphicsFactory");
    graphics.update("shape", a, gfx(a));
    graphics.update("connection", line, gfx(line));
    expect(css(gfx(a).querySelector(".archimate-body"), "opacity")).toBe("0.5");
    expect(css(gfx(a).querySelector(".archimate-body"), "fill")).toBe("#0c2238");
    expect(gfx(a).querySelector(".archimate-name")?.textContent).toBe("Local");
    expect(css(gfx(a).querySelector(".archimate-name"), "opacity")).toBe("1");
    expect(gfx(a).querySelector("title")?.textContent).toContain("Status: pending");
    expect(css(gfx(line).querySelector(".archimate-line"), "opacity")).toBe("0.5");
    expect(css(gfx(line).querySelector(".archimate-name"), "opacity")).toBe("1");
    expect(container.querySelector("marker")).not.toBeNull();
    renderer.setSyncStatus(new Map([[a.id, "diagram-only"]]), status => status);
    graphics.update("shape", a, gfx(a));
    expect(css(gfx(a).querySelector(".archimate-body"), "opacity")).toBe("1");
    diagram.destroy();
  });
  it("draws the body in the layer colours, the name and the glyph", () => {
    const { add, gfx } = setup();
    const shape = add("BusinessActor", {}, "Customer");
    const g = gfx(shape);
    const body = g.querySelector("path.archimate-body") as SVGPathElement;
    expect(css(body, "fill")).toBe(ARCHIMATE_LAYER_COLORS.business.fill);
    expect(css(body, "stroke")).toBe(ARCHIMATE_LAYER_COLORS.business.stroke);
    expect(body.getAttribute("d")).toBe("M0 0H120V55H0Z");
    expect(g.querySelector("text.archimate-name")?.textContent).toBe("Customer");
    expect(css(g.querySelector("text.archimate-name"), "fill")).toBe(ARCHIMATE_TEXT_COLOR);
    const glyph = g.querySelector("g.archimate-glyph") as SVGGElement;
    expect(glyph.getAttribute("transform")).toBe("translate(100, 4)");
    expect(css(glyph, "stroke")).toBe(ARCHIMATE_TEXT_COLOR);
    expect([...glyph.children].map((c) => c.tagName)).toEqual(["circle", "line", "line", "polyline"]);
  });

  it("keeps a tall container's own name near the top, not centred where its nested children sit", () => {
    // Regression: a composite element (e.g. a BusinessProcess that nests other processes via
    // Composition, as ArchiSurance's "Handle Claim" does) used to centre its name across the whole
    // shape height. On a shape much taller than one text line, that lands the name right where the
    // children are drawn on top of it, hiding it completely.
    const { add, gfx } = setup();
    const shape = add("BusinessProcess", { height: 150 }, "Handle Claim");
    const y = Number(gfx(shape).querySelector("text.archimate-name tspan")!.getAttribute("y"));
    // BusinessProcess has no header band and isn't a grouping: top=0, so the
    // first baseline is exactly 0 + 2 + FONT_SIZE(12) - 1.
    expect(y).toBe(13);
  });

  it("draws no text for an empty name", () => {
    const { add, gfx } = setup();
    expect(gfx(add("BusinessActor")).querySelector("text")).toBeNull();
  });

  it("uses the node's own fill colour over the layer fill", () => {
    const { add, gfx } = setup();
    const shape = add("BusinessActor", { style: { fillColor: { r: 10, g: 20, b: 30 } } });
    expect(css(gfx(shape).querySelector("path.archimate-body"), "fill")).toBe("#0a141e");
  });

  it("uses a standard element's own EnterpriseObject colour once an admin changed it", () => {
    const customized: EnterpriseObject = {
      key: "BusinessActor", name: "Business Actor", description: null, icon: "person", color: "#ab12cd",
      layer: "business", is_standard: true, is_locked: false, is_hidden: false, sort_order: 0, card_mappings: [],
    };
    const { add, gfx } = setup([customized]);
    const body = gfx(add("BusinessActor")).querySelector("path.archimate-body") as SVGPathElement;
    expect(css(body, "stroke")).toBe("#ab12cd");
    expect(css(body, "fill")).toBe(tint("#ab12cd"));
  });

  it("still renders the plain layer colour for a standard element at its seeded default colour", () => {
    const unedited: EnterpriseObject = {
      key: "BusinessActor", name: "Business Actor", description: null, icon: "person",
      color: ARCHIMATE_LAYER_COLORS.business.stroke,
      layer: "business", is_standard: true, is_locked: false, is_hidden: false, sort_order: 0, card_mappings: [],
    };
    const { add, gfx } = setup([unedited]);
    const body = gfx(add("BusinessActor")).querySelector("path.archimate-body") as SVGPathElement;
    expect(css(body, "fill")).toBe(ARCHIMATE_LAYER_COLORS.business.fill);
    expect(css(body, "stroke")).toBe(ARCHIMATE_LAYER_COLORS.business.stroke);
  });

  it("draws a badge at the bottom-right corner of a linked element only", () => {
    const { add, gfx, factory, modeling, root } = setup();
    const linked: ModelElement = {
      id: "id-l", type: "ApplicationComponent", name: "CRM", properties: [{ ref: CARD_ID_DEFINITION, value: "c1" }],
    };
    const shape = modeling.createShape(
      factory.createShape({ businessObject: linked, fromModel: true, id: "id-ls" }), { x: 100, y: 500 }, root,
    ) as Shape;
    const badge = gfx(shape).querySelector("circle.archimate-linked-badge");
    expect(badge).not.toBeNull();
    expect(badge!.getAttribute("cx")).toBe("114"); // 120 - radius 4 - 2
    expect(badge!.getAttribute("cy")).toBe("49"); // 55 - radius 4 - 2
    expect(badge!.getAttribute("r")).toBe("4");
    expect(css(badge!, "fill")).toBe(ARCHIMATE_LAYER_COLORS.application.stroke);
    expect(gfx(add("ApplicationComponent")).querySelector("circle.archimate-linked-badge")).toBeNull();
  });

  it("wraps a long name into tspans of at most floor((width-16)/6) characters, three lines at most", () => {
    const { add, gfx } = setup();
    const max = Math.floor((120 - 16) / 6);
    const name = "Customer relationship management platform for the whole enterprise group worldwide";
    const lines = NAME_LINES(gfx(add("BusinessActor", {}, name)));
    expect(lines).toEqual(["Customer", "relationship", "management…"]);
    for (const line of lines) expect(line!.length).toBeLessThanOrEqual(max);
    expect(lines[2]!.endsWith("…")).toBe(true);
    expect(NAME_LINES(gfx(add("BusinessActor", {}, "Short name")))).toEqual(["Short name"]);
  });

  it("draws a named element too narrow for any text (a 15x15 junction) without hanging", () => {
    const { add, gfx } = setup();
    const lines = NAME_LINES(gfx(add("AndJunction", {}, "Join")));
    expect(lines).toEqual(["J", "o", "…"]);
  });

  it("keeps the glyph of an ellipse inside its curve and draws none on a junction", () => {
    const { add, gfx } = setup();
    expect(gfx(add("Value")).querySelector("g.archimate-glyph")?.getAttribute("transform")).toBe("translate(74, 4)");
    const and = gfx(add("AndJunction"));
    expect(and.querySelector("g.archimate-glyph")).toBeNull();
    expect(css(and.querySelector("path.archimate-body"), "fill")).toBe(ARCHIMATE_TEXT_COLOR);
    expect(css(gfx(add("OrJunction")).querySelector("path.archimate-body"), "fill")).toBe("white");
  });

  it("pulls the glyph of a cut-corner shape in, and draws none where the shape is the symbol", () => {
    const { add, gfx } = setup();
    expect(gfx(add("Goal")).querySelector("g.archimate-glyph")?.getAttribute("transform")).toBe("translate(98, 5)");
    for (const type of ["Meaning", "Deliverable", "Representation"] as const)
      expect(gfx(add(type)).querySelector("g.archimate-glyph")).toBeNull();
  });

  it("dashes a Grouping and nothing else", () => {
    const { add, gfx } = setup();
    expect(css(gfx(add("Grouping")).querySelector("path.archimate-body"), "stroke-dasharray")).toBe("6 4");
    for (const type of ["BusinessActor", "Goal", "Node", "BusinessProcess"] as const)
      expect(css(gfx(add(type)).querySelector("path.archimate-body"), "stroke-dasharray")).toBeUndefined();
  });

  it("draws the header band of a passive object and starts the name below it", () => {
    const { add, gfx } = setup();
    const g = gfx(add("DataObject", {}, "Orders"));
    const band = g.querySelector("rect.archimate-header") as SVGRectElement;
    expect(band.getAttribute("height")).toBe("22");
    expect(Number(g.querySelector("text tspan")!.getAttribute("y"))).toBeGreaterThan(22);
    expect(gfx(add("BusinessActor", {}, "x")).querySelector("rect.archimate-header")).toBeNull();
  });

  it("draws the inner lines of a 3D box and puts a Grouping's name under its tab", () => {
    const { add, gfx } = setup();
    expect(gfx(add("Node")).querySelectorAll("path.archimate-detail").length).toBe(1);
    expect(gfx(add("BusinessActor")).querySelectorAll("path.archimate-detail").length).toBe(0);
    const group = gfx(add("Grouping", {}, "Domain"));
    expect(Number(group.querySelector("text tspan")!.getAttribute("y"))).toBeLessThan(40);
  });

  it("does not draw selection or hover itself", () => {
    const { add, gfx } = setup();
    const g = gfx(add("BusinessActor", {}, "A"));
    expect(g.querySelector(".djs-outline, .archimate-selected, .archimate-hover")).toBeNull();
  });

  it("supplies the real outline to connection cropping: an ellipse polygon, not its box", () => {
    const { add, diagram } = setup();
    const value = add("Value");
    const factory = diagram.get<GraphicsFactory>("graphicsFactory");
    const box = factory.getShapePath(value);
    expect(box.startsWith("M")).toBe(true);
    expect(box.startsWith(`M${value.x + value.width / 2} ${value.y}`)).toBe(true);
    expect(box).not.toMatch(/[CAHV]/);
  });

  it("returns the junction's circle as the shape path", () => {
    const { add, diagram } = setup();
    const junction = add("AndJunction");
    const path = diagram.get<GraphicsFactory>("graphicsFactory").getShapePath(junction);
    const v = (path.match(/\d+(\.\d+)?/g) ?? []).map(Number);
    const xs = v.filter((_, i) => i % 2 === 0);
    const ys = v.filter((_, i) => i % 2 === 1);
    expect(Math.min(...xs)).toBe(junction.x);
    expect(Math.max(...xs)).toBe(junction.x + 15);
    expect(Math.min(...ys)).toBe(junction.y);
    expect(Math.max(...ys)).toBe(junction.y + 15);
    // every point lies on the circle
    for (let i = 0; i < xs.length; i++)
      expect(Math.hypot(xs[i] - (junction.x + 7.5), ys[i] - (junction.y + 7.5))).toBeCloseTo(7.5, 0);
  });
});

describe("ArchimateRenderer: a note", () => {
  it("draws the other layer's colours, a folded corner and the text left-aligned, no glyph or card badge", () => {
    const { addNote, gfx } = setup();
    const note = addNote("Ask the team");
    const g = gfx(note);
    const body = g.querySelector("path.archimate-body") as SVGPathElement;
    expect(css(body, "fill")).toBe(ARCHIMATE_LAYER_COLORS.other.fill);
    expect(css(body, "stroke")).toBe(ARCHIMATE_LAYER_COLORS.other.stroke);
    expect(body.getAttribute("d")).toBe(noteBodyPath(note.width, note.height));
    expect(g.querySelector("path.archimate-detail")).not.toBeNull();
    const text = g.querySelector("text.archimate-name") as SVGTextElement;
    expect(text.textContent).toBe("Ask the team");
    expect(css(text, "text-anchor")).toBe("start");
    expect(g.querySelector("g.archimate-glyph")).toBeNull();
    expect(g.querySelector("circle.archimate-linked-badge")).toBeNull();
  });

  it("draws nothing for an empty note's text", () => {
    const { addNote, gfx } = setup();
    expect(gfx(addNote("")).querySelector("text.archimate-name")).toBeNull();
  });

  it("supplies its own folded-corner outline to connection cropping", () => {
    const { addNote, diagram } = setup();
    const note = addNote("x");
    const factory = diagram.get<GraphicsFactory>("graphicsFactory");
    const path = factory.getShapePath(note);
    expect(path).toBe(translatePath(noteBodyPath(note.width, note.height), note.x, note.y));
    expect(path.startsWith("M")).toBe(true);
    expect(path).not.toMatch(/[CA]/);
  });
});

describe("ArchimateRenderer: a custom Enterprise Object", () => {
  const AI_MODEL: EnterpriseObject = {
    key: "AIModel", name: "AI Model", description: null, icon: "smart_toy", color: "#ab12cd",
    layer: "application", is_standard: false, is_locked: false, is_hidden: false, sort_order: 0, card_mappings: [],
  };

  it("draws the note-shaped body in the object's own color, not the Note's layer colour", () => {
    const { addCustom, gfx } = setup([AI_MODEL]);
    const shape = addCustom("AIModel", "My Model");
    const g = gfx(shape);
    const body = g.querySelector("path.archimate-body") as SVGPathElement;
    expect(body.getAttribute("d")).toBe(noteBodyPath(shape.width, shape.height));
    expect(css(body, "stroke")).toBe("#ab12cd");
    expect(css(body, "fill")).toBe(tint("#ab12cd"));
    expect(css(body, "fill")).not.toBe(ARCHIMATE_LAYER_COLORS.other.fill);
    expect(g.querySelector("path.archimate-detail")).not.toBeNull();
  });

  it("draws the object's own icon as a Material Symbols ligature, the same font MaterialSymbol.tsx uses", () => {
    const { addCustom, gfx } = setup([AI_MODEL]);
    const g = gfx(addCustom("AIModel"));
    const icon = g.querySelector("text.archimate-glyph") as SVGTextElement;
    expect(icon).not.toBeNull();
    expect(icon.textContent).toBe("smart_toy");
    expect(css(icon, "font-family")).toBe("Material Symbols Outlined");
  });

  it("draws the name left-aligned, like a note's", () => {
    const { addCustom, gfx } = setup([AI_MODEL]);
    const text = gfx(addCustom("AIModel", "Fraud Detector")).querySelector("text.archimate-name") as SVGTextElement;
    expect(text.textContent).toBe("Fraud Detector");
    expect(css(text, "text-anchor")).toBe("start");
  });

  it("draws nothing for an empty name, same as a note", () => {
    const { addCustom, gfx } = setup([AI_MODEL]);
    expect(gfx(addCustom("AIModel", "")).querySelector("text.archimate-name")).toBeNull();
  });

  it("falls back to the note's stroke colour for a key the registry no longer has", () => {
    const { addCustom, gfx } = setup([]); // no AIModel row
    const body = gfx(addCustom("AIModel")).querySelector("path.archimate-body");
    expect(css(body, "stroke")).toBe(ARCHIMATE_LAYER_COLORS.other.stroke);
    expect(gfx(addCustom("AIModel")).querySelector("text.archimate-glyph")).toBeNull(); // no icon to draw either
  });

  it("supplies its own folded-corner outline to connection cropping, same as a note's", () => {
    const { addCustom, diagram } = setup([AI_MODEL]);
    const shape = addCustom("AIModel", "x");
    const factory = diagram.get<GraphicsFactory>("graphicsFactory");
    const path = factory.getShapePath(shape);
    expect(path).toBe(translatePath(noteBodyPath(shape.width, shape.height), shape.x, shape.y));
  });
});

describe("ArchimateRenderer: connections", () => {
  function twoElements() {
    const s = setup();
    const a = s.add("BusinessActor");
    const b = s.add("BusinessProcess");
    return { ...s, a, b };
  }

  it("draws Serving with an open arrow at the end and no dash", () => {
    const { modeling, a, b, gfx, container } = twoElements();
    const conn = modeling.connect(a, b, { relationship: "Serving" }) as Connection;
    const path = gfx(conn).querySelector("path.archimate-line") as SVGPathElement;
    expect(css(path, "stroke")).toBe(ARCHIMATE_TEXT_COLOR);
    expect(css(path, "stroke-dasharray")).toBeFalsy();
    expect(css(path, "marker-start")).toBeFalsy();
    const ref = /url\(["']?#(.+?)["']?\)/.exec(css(path, "marker-end")!)![1];
    expect(ref).toContain("arrow-open");
    expect(container.querySelector(`defs marker[id="${ref}"]`)).not.toBeNull();
  });

  it("dashes a Flow connection and gives Composition a start marker only", () => {
    const { modeling, a, b, gfx } = twoElements();
    const flow = modeling.connect(a, b, { relationship: "Flow" }) as Connection;
    expect(css(gfx(flow).querySelector("path.archimate-line"), "stroke-dasharray")).toBe("6 4");
    const comp = modeling.connect(a, b, { relationship: "Composition" }) as Connection;
    const p = gfx(comp).querySelector("path.archimate-line")!;
    expect(css(p, "marker-start")).toContain("diamond-filled");
    expect(css(p, "marker-end")).toBeFalsy();
  });

  it("draws an Access without accessType as Write (the XSD default), and keeps the data unchanged", () => {
    const { modeling, a, b, gfx } = twoElements();
    const conn = modeling.connect(a, b, { relationship: "Access" }) as Connection;
    const p = gfx(conn).querySelector("path.archimate-line")!;
    expect(css(p, "marker-start")).toBeFalsy();
    expect(css(p, "marker-end")).toContain("arrow-open");
    expect(conn.businessObject).not.toHaveProperty("accessType");
    const plain = modeling.connect(a, b, { relationship: "Access", accessType: "Access" }) as Connection;
    const q = gfx(plain).querySelector("path.archimate-line")!;
    expect(css(q, "marker-start")).toBeFalsy();
    expect(css(q, "marker-end")).toBeFalsy();
    const read = modeling.connect(a, b, { relationship: "Access", accessType: "Read" }) as Connection;
    const r = gfx(read).querySelector("path.archimate-line")!;
    expect(css(r, "marker-start")).toContain("arrow-open");
    expect(css(r, "marker-end")).toBeFalsy();
  });

  it.each([
    ["Read", true, false],
    ["Write", false, true],
    ["ReadWrite", true, true],
    ["Access", false, false],
    [undefined, false, true],
  ] as const)("reopens Access %s without rewriting Exchange data", (accessType, start, end) => {
    const saved = structuredClone(MODEL);
    saved.relationships[1].accessType = accessType;
    const xml = writeExchange(saved);
    const model = readExchange(xml);
    const { diagram, factory, canvas, registry, gfx } = setup();
    importView({
      elementFactory: factory, canvas, elementRegistry: registry,
      connectionDocking: diagram.get("connectionDocking"),
    }, model, model.views[0]);
    const connection = registry.get("id-c1") as Connection;
    const line = gfx(connection).querySelector("path.archimate-line");
    expect([connection.source.id, connection.target.id]).toEqual(["id-n1", "id-n2"]);
    expect(css(line, "stroke-dasharray")).toBe("2 3");
    expect([css(line, "marker-start"), css(line, "marker-end")]).toEqual([
      start ? expect.stringContaining("arrow-open") : undefined,
      end ? expect.stringContaining("arrow-open") : undefined,
    ]);
    if (!accessType) expect(xml).not.toContain("accessType=");
    expect(writeExchange(model)).toBe(xml);
    diagram.destroy();
  });

  it("uses the access type of an Access connection", () => {
    const { modeling, a, b, gfx } = twoElements();
    const conn = modeling.connect(a, b, { relationship: "Access", accessType: "ReadWrite" }) as Connection;
    const p = gfx(conn).querySelector("path.archimate-line")!;
    expect(css(p, "stroke-dasharray")).toBe("2 3");
    expect(css(p, "marker-start")).toContain("arrow-open");
    expect(css(p, "marker-end")).toContain("arrow-open");
  });

  it("creates each marker once per diagram", () => {
    const { modeling, a, b, container } = twoElements();
    modeling.connect(a, b, { relationship: "Serving" });
    modeling.connect(a, b, { relationship: "Serving" });
    modeling.connect(b, a, { relationship: "Triggering" });
    modeling.connect(b, a, { relationship: "Flow" });
    const ids = [...container.querySelectorAll("marker")].map((m) => m.id);
    expect(ids.sort()).toEqual(["archimate-marker-arrow-filled", "archimate-marker-arrow-open"]);
    expect(container.querySelectorAll("defs.archimate-defs")).toHaveLength(1);
    expect(container.querySelector("marker")?.getAttribute("viewBox")).toBe("0 0 10 10");
  });

  it("draws the name at the midpoint of the waypoints", () => {
    const { modeling, a, b, gfx } = twoElements();
    const conn = modeling.connect(a, b, {
      relationship: "Serving", waypoints: [{ x: 100, y: 100 }, { x: 160, y: 100 }, { x: 160, y: 200 }, { x: 260, y: 200 }],
    }) as Connection;
    modeling.updateProperties(conn, { name: "uses" });
    const text = gfx(conn).querySelector("text.archimate-name") as SVGTextElement;
    expect(text.textContent).toBe("uses");
    // total length 60 + 100 + 100 = 260, half = 130: 70 along the second leg -> (160, 170)
    expect(text.getAttribute("x")).toBe("160");
    expect(text.getAttribute("y")).toBe("170");
  });

  it("draws no name text for an unnamed connection", () => {
    const { modeling, a, b, gfx } = twoElements();
    const conn = modeling.connect(a, b, { relationship: "Serving" }) as Connection;
    expect(gfx(conn).querySelector("text")).toBeNull();
  });
});

describe("wrapText", () => {
  it("wraps on words, splits a word longer than a line, and truncates after the last line", () => {
    expect(wrapText("a b c", 10)).toEqual(["a b c"]);
    expect(wrapText("aaa bbb ccc", 7)).toEqual(["aaa bbb", "ccc"]);
    expect(wrapText("abcdefghij", 4)).toEqual(["abcd", "efgh", "ij"]);
    expect(wrapText("aaaa bbbb cccc dddd", 4)).toEqual(["aaaa", "bbbb", "ccc…"]);
    expect(wrapText("aaaa bbbb cccc dd", 5, 2)).toEqual(["aaaa", "bbbb…"]);
    expect(wrapText("  ", 5)).toEqual([]);
    expect(wrapText("abc", 0)).toEqual(["a", "b", "c"]);
    expect(wrapText("abc", -3)).toEqual(["a", "b", "c"]);
    expect(wrapText("abcd", 0)).toEqual(["a", "b", "…"]); // one char per line leaves no room for the ellipsis
  });
});
