import type Canvas from "diagram-js/lib/core/Canvas";
import type EventBus from "diagram-js/lib/core/EventBus";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type GraphicsFactory from "diagram-js/lib/core/GraphicsFactory";
import type Dragging from "diagram-js/lib/features/dragging/Dragging";
import type Selection from "diagram-js/lib/features/selection/Selection";
import type { Connection, Element } from "diagram-js/lib/model/Types";
import type ArchimateModeling from "./ArchimateModeling";

type NameDrag = { connection: Connection; before: Element["appearance"]; dx?: number; dy?: number };
const boundedOffset = (value: number) => Math.max(-100000, Math.min(100000, value));

/** diagram-js owns the drag threshold, canvas transform and Escape cancellation. */
export class RelationshipNameGestures {
  static $inject = ["eventBus", "dragging", "selection", "modeling", "elementRegistry", "graphicsFactory", "canvas", "canFormat"];

  constructor(eventBus: EventBus, dragging: Dragging, selection: Selection, modeling: ArchimateModeling,
    registry: ElementRegistry, graphics: GraphicsFactory, canvas: Canvas, canFormat: () => boolean) {
    const redraw = (connection: Connection) => graphics.update("connection", connection, registry.getGraphics(connection));
    // Keep the visual first for diagram-js, and the name above its transparent line hit area.
    eventBus.on("interactionEvents.createHit", 250, ({ element, gfx }: { element: Element; gfx: SVGElement }) => {
      if (!element.waypoints) return;
      const text = gfx.querySelector("[data-relationship-name]");
      if (text) gfx.appendChild(text);
    });
    eventBus.on("element.mousedown", 2000, ({ element, originalEvent }: { element: Element; originalEvent: MouseEvent }) => {
      if (!canFormat() || originalEvent.button !== 0 || !nameTarget(originalEvent.target)) return;
      if (!element.waypoints || !element.businessObject.name) return;
      dragging.init(originalEvent, "relationshipName", { keepSelection: true, cursor: "grabbing", data: {
        context: { connection: element, before: element.appearance },
      } });
      return false;
    });
    eventBus.on("relationshipName.start", ({ context }: { context: NameDrag }) => {
      selection.select(context.connection);
    });
    eventBus.on("relationshipName.move", ({ context, dx, dy }: { context: NameDrag; dx: number; dy: number }) => {
      context.dx = boundedOffset((context.before?.dx ?? 0) + dx);
      context.dy = boundedOffset((context.before?.dy ?? 0) + dy);
      const { x, y, rotation } = relationshipLabelPlacement(context.connection.waypoints, context.dx, context.dy, context.before?.orientation);
      const text = registry.getGraphics(context.connection).querySelector<SVGTextElement>("[data-relationship-name]");
      const original = relationshipLabelPlacement(context.connection.waypoints, context.before?.dx, context.before?.dy);
      text?.setAttribute("transform", `translate(${x - original.x} ${y - original.y}) rotate(${rotation} ${original.x} ${original.y})`);
    });
    eventBus.on("relationshipName.cancel", ({ context }: { context: NameDrag }) => {
      redraw(context.connection);
    });
    eventBus.on("relationshipName.end", ({ context }: { context: NameDrag }) => {
      const { connection, dx, dy } = context;
      if (canFormat() && dx !== undefined && dy !== undefined) modeling.setAppearance([connection], { dx, dy });
      redraw(connection);
    });
    const container = canvas.getContainer();
    const nudge = (event: KeyboardEvent) => nudgeName(event, registry, modeling, canFormat);
    container.addEventListener("keydown", nudge, true);
    eventBus.once("diagram.destroy", () => container.removeEventListener("keydown", nudge, true));
  }
}

function nameTarget(target: EventTarget | null): globalThis.Element | null {
  return target instanceof globalThis.Element ? target.closest("[data-relationship-name]") : null;
}

function nudgeName(event: KeyboardEvent, registry: ElementRegistry, modeling: ArchimateModeling, canFormat: () => boolean): void {
  const target = nameTarget(event.target);
  const delta = ({ ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, number[]>)[event.key];
  if (!target || !delta || !canFormat() || event.ctrlKey || event.metaKey || event.altKey) return;
  const connection = registry.get(target.getAttribute("data-relationship-name")!) as Connection;
  event.preventDefault(); event.stopPropagation();
  modeling.setAppearance([connection], { dx: boundedOffset((connection.appearance?.dx ?? 0) + delta[0]), dy: boundedOffset((connection.appearance?.dy ?? 0) + delta[1]) });
  registry.getGraphics(connection).querySelector<SVGElement>("[data-relationship-name]")?.focus();
}

/** The native renderer's length midpoint, with offsets in canvas coordinates. */
export function relationshipLabelPlacement(
  points: readonly { x: number; y: number }[],
  dx = 0,
  dy = 0,
  orientation: "horizontal" | "vertical" = "horizontal",
): { x: number; y: number; rotation: number } {
  const lengths = points.slice(1).map((p, i) => Math.hypot(p.x - points[i].x, p.y - points[i].y));
  let left = lengths.reduce((a, b) => a + b, 0) / 2;
  let anchor = points[0] ?? { x: 0, y: 0 };
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i] || i === lengths.length - 1) {
      const t = lengths[i] ? left / lengths[i] : 0;
      anchor = {
        x: Math.round((points[i].x + (points[i + 1].x - points[i].x) * t) * 100) / 100,
        y: Math.round((points[i].y + (points[i + 1].y - points[i].y) * t) * 100) / 100,
      };
      break;
    }
    left -= lengths[i];
  }
  return { x: anchor.x + dx, y: anchor.y + dy, rotation: orientation === "vertical" ? -90 : 0 };
}
