/**
 * The ArchiMate editor engine: a diagram-js diagram editing the first view of an `ArchimateModel`.
 *
 * It only edits the model; it never creates, changes or deletes a card (links go through
 * `setCardId`, and the page decides what to do with them via the `EditorBridge`).
 */
import Diagram from "diagram-js";
import type CommandStack from "diagram-js/lib/command/CommandStack";
import type Canvas from "diagram-js/lib/core/Canvas";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type EventBus from "diagram-js/lib/core/EventBus";
import type Selection from "diagram-js/lib/features/selection/Selection";
import type { Element, Shape } from "diagram-js/lib/model/Types";
import type ZoomScroll from "diagram-js/lib/navigation/zoomscroll/ZoomScroll";
import type { Point } from "diagram-js/lib/util/Types";
import { getMid } from "diagram-js/lib/layout/LayoutUtil";
import type CroppingConnectionDocking from "diagram-js/lib/layout/CroppingConnectionDocking";
import { innerSVG } from "tiny-svg";
import { compareStrings } from "@/lib/compareStrings";
import type { ConnectorRouting } from "@/lib/connectorRouting";
import { bindBendpointContextMenu } from "@/lib/diagramBendpointContextMenu";
import type { EnterpriseObject } from "@/types";
import {
  getCardId, isCustomEnterpriseObject, isNoteObject, newIdentifier,
  type ArchimateModel, type ExchangeProperty, type ModelElement, type Rgb,
} from "../exchange/exchangeModel";
import type { ElementType } from "../taxonomy/elements";
import type { RelationshipType } from "../taxonomy/relationships";
import type ArchimateModeling from "./ArchimateModeling";
import type ArchimateRenderer from "./ArchimateRenderer";
import type ArchimatePaletteProvider from "./ArchimatePaletteProvider";
import type { EditorBridge } from "./EditorBridge";
import { ARCHIMATE_MODULES } from "./modules";
import { archimateOrthogonalWaypoints, cropConnection, type RoutedConnection } from "./ModelSync";
import { reconcileModel } from "./reconcile";
import { extractEdited, importView, type ViewServices } from "./viewIO";
import { readViewAppearance, withViewAppearance, withEditedViewAppearance } from "../exchange/viewAppearance";
import type { UpdatePropertiesContext } from "./UpdatePropertiesHandler";
import { isReservedProperty, isReservedPropertyName } from "../exchange/reservedProperties";
import { assertSyncStructure } from "./ApplySyncHandler";
import { writeExchange } from "../exchange/writeExchange";
import type { SyncStatus } from "@/types";
import type { NativeAppearancePatch, NativeNodeAppearance, NativeConnectionAppearance } from "@/types";

/** Neither carries an ArchiMate type, a card, documentation or properties: a Note's free text and
 *  a custom Enterprise Object's instance name are the only things either one has of its own. */
const isFreeText = (bo: unknown): boolean => isNoteObject(bo) || isCustomEnterpriseObject(bo);
const ROUTING_DEFINITION = "propid-turboea-orthogonalConnections";

function orthogonalIds(model: ArchimateModel): Set<string> {
  const property = model.properties.find(({ ref }) => ref === ROUTING_DEFINITION);
  if (!property) return new Set();
  try {
    const ids: unknown = JSON.parse(property.value);
    return new Set(Array.isArray(ids) ? ids.filter((id): id is string => typeof id === "string") : []);
  } catch {
    return new Set();
  }
}

export interface EngineOptions {
  container: HTMLElement; bridge: EditorBridge; enterpriseObjects: EnterpriseObject[]; onChange?: () => void;
  /** The open diagram's viewpoint `objects` (Enterprise Object keys) for the palette filter, or
   *  `null`/omitted for a diagram with no `viewpoint_key` -- an unfiltered palette, as before this
   *  feature. See `ArchimatePaletteProvider`. */
  viewpointObjectKeys?: string[] | null;
  /** The selection changed (a click, a lasso, a delete). */
  onSelect?: () => void;
  onConnectionContextMenu?: (id: string, anchor: { left: number; top: number }) => void;
}

/** A property the user typed (the card link, stored as a property too, is not one of them). */
export interface UserProperty { name: string; value: string }

/**
 * What the properties panel shows and edits: an element (a shape), a relationship (a connection) or a
 * note (free text, no ArchiMate type — `type` is the literal `"Note"`, never a card, no documentation
 * or properties of its own).
 */
export interface ItemInfo {
  id: string;
  kind: "element" | "relationship" | "note";
  type: ElementType | RelationshipType | "Note";
  name: string;
  documentation: string;
  cardId: string | null;
  properties: UserProperty[];
  /** The fill color override (`null` = none, the layer default applies); only an element has one. */
  fillColor?: Rgb | null;
  lineColor?: Rgb | null;
  defaultColor?: string;
  appearance?: NativeNodeAppearance & NativeConnectionAppearance;
}

function appearanceInfo(item: Element, registry: EnterpriseObject[]) {
  const channelsOf = (value: [number, number, number] | undefined) => value && ({ r: value[0], g: value[1], b: value[2] });
  const fillColor = channelsOf(item.appearance?.fill);
  const lineColor = item.style?.lineColor ?? channelsOf(item.appearance?.border);
  const key = item.businessObject.enterpriseObjectKey ?? item.businessObject.type;
  const defaultColor = registry.find(entry => entry.key === key)?.color;
  return { ...(item.appearance ? { appearance: item.appearance } : {}), ...(fillColor ? { fillColor } : {}), ...(lineColor ? { lineColor } : {}), ...(defaultColor ? { defaultColor } : {}) };
}

export class ArchimateEngine {
  private readonly diagram: Diagram;
  private readonly container: HTMLElement;
  /** The last loaded model (a private copy): what `toModel` reconciles the edited view into. */
  private base: ArchimateModel | null = null;
  private destroyed = false;
  private formattingEnabled = true;
  /** Also fired by `setModelProperties`, which bypasses the command stack (nothing to render). */
  private readonly onChange: (() => void) | undefined;

  constructor(opts: EngineOptions) {
    this.container = opts.container;
    this.onChange = opts.onChange;
    this.diagram = new Diagram({
      canvas: { container: opts.container },
      modules: [
        ...ARCHIMATE_MODULES,
        { bridge: ["value", opts.bridge] },
        { enterpriseObjects: ["value", opts.enterpriseObjects] },
        { viewpointObjectKeys: ["value", opts.viewpointObjectKeys ?? null] },
        { canFormat: ["value", () => this.formattingEnabled] },
      ],
    });
    // A clear (on load) is not a change; every executed, undone or redone command is.
    this.get<EventBus>("eventBus").on("commandStack.changed", (e: { trigger: string }) => {
      if (e.trigger !== "clear") this.onChange?.();
    });
    this.get<EventBus>("eventBus").on("selection.changed", () => opts.onSelect?.());
    this.get<EventBus>("eventBus").on("commandStack.element.updateProperties.executed", ({ context }: { context: UpdatePropertiesContext }) => {
      if (this.base && "cardId" in context.properties) this.relinkOtherNames(context, false);
    });
    this.get<EventBus>("eventBus").on("commandStack.element.updateProperties.reverted", ({ context }: { context: UpdatePropertiesContext }) => {
      if (this.base && "cardId" in context.properties) this.relinkOtherNames(context, true);
    });
    if (opts.onConnectionContextMenu) bindBendpointContextMenu(this.diagram);
    this.get<EventBus>("eventBus").on("element.contextmenu", ({ element, originalEvent }: { element: Element; originalEvent: MouseEvent }) => {
      if (!opts.onConnectionContextMenu || !element.waypoints) return;
      originalEvent.preventDefault();
      opts.onConnectionContextMenu(element.id, { left: originalEvent.clientX, top: originalEvent.clientY });
    });
  }

  private get<T>(name: string): T {
    return this.diagram.get<T>(name);
  }

  private relinkOtherNames(context: UpdatePropertiesContext, revert: boolean): void {
    const base = this.base!;
    const appearance = readViewAppearance(base);
    if (revert) {
      for (const { viewId, nodeId, name } of context.otherNames ?? []) {
        const view = appearance.views[viewId] ??= {};
        const nodes = view.nodes ??= {};
        nodes[nodeId] = { ...nodes[nodeId], localName: name };
      }
    } else {
      context.otherNames = [];
      const occurrences = base.views.slice(1).flatMap(view => view.nodes.filter(node => node.elementRef === context.element.businessObject.id).map(node => ({ viewId: view.id, nodeId: node.id })));
      for (const { viewId, nodeId } of occurrences) {
        const entry = appearance.views[viewId]?.nodes?.[nodeId];
        if (entry?.localName === undefined) continue;
        context.otherNames.push({ viewId, nodeId, name: entry.localName });
        delete entry.localName;
      }
    }
    const next = withViewAppearance(base, appearance);
    base.properties = next.properties;
    base.propertyDefinitions = next.propertyDefinitions;
  }

  private services(): ViewServices {
    return {
      canvas: this.get("canvas"),
      elementFactory: this.get("elementFactory"),
      elementRegistry: this.get("elementRegistry"),
      connectionDocking: this.get("connectionDocking"),
    };
  }

  /** Edits views[0]; adds an empty view (named after the model) when the model has none. */
  load(model: ArchimateModel): void {
    const base = structuredClone(model);
    if (!base.views.length) base.views.push({ id: newIdentifier(), name: base.name, nodes: [], connections: [], notes: [] });
    this.base = base;
    this.diagram.clear(); // also empties the command stack, without a change event
    importView(this.services(), base, base.views[0], orthogonalIds(base));
  }

  toModel(): ArchimateModel {
    if (!this.base) throw new Error("ArchimateEngine.toModel() before load()");
    const edited = extractEdited(this.services(), this.base.views[0]);
    const model = withEditedViewAppearance(reconcileModel(this.base, edited), this.base, edited.view);
    const ids = orthogonalIds(this.base);
    for (const { id } of this.base.views[0].connections) ids.delete(id);
    const routed = this.get<ElementRegistry>("elementRegistry").filter((element) =>
      !!element.waypoints && !!(element as RoutedConnection).orthogonal);
    for (const { id } of routed) ids.add(id);
    // Use an Exchange Format model property, while the actual geometry stays in bendpoints.
    model.properties = model.properties.filter(({ ref }) => ref !== ROUTING_DEFINITION);
    model.propertyDefinitions = model.propertyDefinitions.filter(({ id }) => id !== ROUTING_DEFINITION);
    if (ids.size) {
      model.propertyDefinitions.push({ id: ROUTING_DEFINITION, name: "turboea:orthogonalConnections", type: "string" });
      model.properties.push({ ref: ROUTING_DEFINITION, value: JSON.stringify([...ids].sort(compareStrings)) });
    }
    return structuredClone(model);
  }

  applySync(model: ArchimateModel): void {
    const before = this.toModel();
    const after = structuredClone(model);
    assertSyncStructure(before, after);
    if (writeExchange(before) === writeExchange(after)) return;
    this.get<CommandStack>("commandStack").execute("archimate.applySync", {
      before, after, setBase: (base: ArchimateModel) => {
        const next = structuredClone(base);
        if (this.base) {
          next.properties = [...this.base.properties.filter(property => !isReservedProperty(property.ref)), ...next.properties.filter(property => isReservedProperty(property.ref))];
          next.propertyDefinitions = [...this.base.propertyDefinitions.filter(definition => !isReservedProperty(definition.id)), ...next.propertyDefinitions.filter(definition => isReservedProperty(definition.id))];
        }
        this.base = next;
      },
    });
  }

  setSyncStatus(statuses: ReadonlyMap<string, SyncStatus>, label: (status: SyncStatus) => string): void {
    this.get<ArchimateRenderer>("archimateRenderer").setSyncStatus(statuses, label);
    this.get<EventBus>("eventBus").fire("elements.changed", { elements: this.get<ElementRegistry>("elementRegistry").filter(element => !!element.businessObject) });
  }

  setViewpointObjectKeys(keys: string[] | null): void {
    this.get<ArchimatePaletteProvider>("archimatePalette").setViewpointObjectKeys(keys);
  }

  connectionRouting(id: string): ConnectorRouting | undefined {
    const connection = this.get<ElementRegistry>("elementRegistry").get(id) as RoutedConnection | undefined;
    if (!connection?.waypoints) return undefined;
    return connection.orthogonal ? "orthogonal" : connection.waypoints.length === 2 ? "straight" : undefined;
  }

  setConnectionRouting(id: string, routing: ConnectorRouting): void {
    const connection = this.get<ElementRegistry>("elementRegistry").get(id) as RoutedConnection | undefined;
    if (!connection?.waypoints || !connection.source || !connection.target || this.connectionRouting(id) === routing) return;
    const { source, target } = connection;
    const waypoints = routing === "orthogonal" ? archimateOrthogonalWaypoints(source, target) : [getMid(source), getMid(target)];
    const routed = { ...connection, source, target, waypoints };
    cropConnection(this.get<CroppingConnectionDocking>("connectionDocking"), routed);
    this.get<ArchimateModeling>("modeling").setConnectionRouting(connection, routing, routed.waypoints);
  }

  private shape(shapeId: string): Shape | undefined {
    const element = this.get<ElementRegistry>("elementRegistry").get(shapeId) as Shape | undefined;
    return element && !element.waypoints && element.businessObject ? element : undefined;
  }

  setCardId(shapeId: string, cardId: string | null): void {
    const shape = this.shape(shapeId);
    if (!shape || getCardId(shape.businessObject) === cardId) return;
    this.get<ArchimateModeling>("modeling").updateProperties(shape, { cardId });
  }

  /** A shape (element) or a connection (relationship) that carries a model object. */
  private item(id: string): Element | undefined {
    const element = this.get<ElementRegistry>("elementRegistry").get(id) as Element | undefined;
    return element?.businessObject ? element : undefined;
  }

  private update(item: Element, fields: Record<string, unknown>): void {
    // one command, typed loosely: the fields are checked by the callers below
    (this.get<ArchimateModeling>("modeling") as { updateProperties(e: Element, p: unknown): void }).updateProperties(item, fields);
  }

  setName(id: string, name: string): void {
    const item = this.item(id);
    const trimmed = name.trim();
    if (!item) return;
    // an element always has a name (possibly empty); a relationship's name is optional
    const next = item.waypoints && trimmed === "" ? undefined : trimmed;
    if ((item.appearance?.localName ?? item.businessObject.name) === next) return;
    this.update(item, { name: next });
  }

  /** A note or a custom Enterprise Object has no documentation of its own (its text/name is all it
   *  carries): a no-op. */
  setDocumentation(id: string, text: string): void {
    const item = this.item(id);
    if (!item || isFreeText(item.businessObject)) return;
    const next = text.trim() === "" ? undefined : text;
    if (item.businessObject.documentation === next) return;
    this.update(item, { documentation: next });
  }

  /** Replaces the user's properties; the card link is kept. Names are the keys (a repeated one keeps the last value).
   *  A note or a custom Enterprise Object never carries properties: a no-op. */
  setUserProperties(id: string, props: UserProperty[]): void {
    const item = this.item(id);
    const base = this.base;
    if (!item || !base || isFreeText(item.businessObject)) return;
    const byName = new Map<string, string>();
    for (const { name, value } of props) if (name.trim() && !isReservedPropertyName(name.trim())) byName.set(name.trim(), value);
    const wanted = [...byName].map(([name, value]) => ({ name, value }));
    if (JSON.stringify(wanted) === JSON.stringify(this.userProperties(item.businessObject))) return;
    const kept = (item.businessObject.properties as ExchangeProperty[]).filter((p) => isReservedProperty(p.ref));
    const next: ExchangeProperty[] = wanted.map(({ name, value }) => {
      let def = base.propertyDefinitions.find((d) => !isReservedProperty(d.id) && d.name === name);
      if (!def) {
        def = { id: `propid-${newIdentifier().slice(3)}`, name, type: "string" };
        base.propertyDefinitions.push(def);
      }
      return { ref: def.id, value };
    });
    this.update(item, { properties: [...kept, ...next] });
  }

  /** Sets (or, with `null`, clears) the fill color override on every targeted element, as one
   *  undoable command -- a relationship or an unknown id is silently skipped (only an element has
   *  a fill), and already-matching shapes are left out of the command entirely. */
  setStyle(ids: string[], fillColor: Rgb | null): void {
    this.setAppearance(ids, { fillColor });
  }

  setAppearance(ids: string[], patch: NativeAppearancePatch, reset = false): void {
    if (!this.formattingEnabled) return;
    const elements = ids.map(id => this.item(id)).filter((e): e is Element => !!e);
    if (elements.length) this.get<ArchimateModeling>("modeling").setAppearance(elements, patch, reset);
  }

  resetAppearance(ids: string[]): void {
    this.setAppearance(ids, {}, true);
  }

  setFormattingEnabled(enabled: boolean): void {
    this.formattingEnabled = enabled;
  }

  private userProperties(bo: { properties: ExchangeProperty[] }): UserProperty[] {
    const defs = this.base?.propertyDefinitions ?? [];
    return bo.properties
      .filter((p) => !isReservedProperty(p.ref))
      .map((p) => ({ name: defs.find((d) => d.id === p.ref)?.name ?? p.ref, value: p.value }));
  }

  /** The single selected element or relationship, for the properties panel; null for none or several. */
  selectedItem(): ItemInfo | null {
    const [only, ...rest] = this.get<Selection>("selection").get();
    if (!only || rest.length) return null;
    return this.itemInfo(only.id);
  }

  itemInfo(id: string): ItemInfo | null {
    const item = this.item(id);
    if (!item) return null;
    // A custom Enterprise Object has no ArchiMate type, card or properties of its own -- same
    // shape as a Note for the properties panel's purposes (its own UI distinction, if any, is a
    // later task; this task's job is only that selecting one never throws).
    if (isFreeText(item.businessObject)) {
      return {
        id, kind: "note", type: "Note", name: item.businessObject.name,
        documentation: "", cardId: null, properties: [], ...appearanceInfo(item, this.get<EnterpriseObject[]>("enterpriseObjects")),
      };
    }
    const bo = item.businessObject as {
      type: ElementType | RelationshipType; name?: string; documentation?: string; properties: ExchangeProperty[];
    };
    return {
      id,
      kind: item.waypoints ? "relationship" : "element",
      type: bo.type,
      name: item.appearance?.localName ?? bo.name ?? "",
      documentation: bo.documentation ?? "",
      cardId: item.waypoints ? null : getCardId(bo),
      properties: this.userProperties(bo),
      ...appearanceInfo(item, this.get<EnterpriseObject[]>("enterpriseObjects")),
      fillColor: item.waypoints ? undefined : (item.style?.fillColor ?? null),
    };
  }

  /** The model's own custom properties — the diagram's "parameters" in the properties panel. */
  modelProperties(): UserProperty[] {
    return this.userProperties({ properties: (this.base?.properties ?? []).filter(({ ref }) => ref !== ROUTING_DEFINITION) });
  }

  /**
   * Replaces the model's own properties (not part of a view, so not a diagram-js command: no undo
   * entry, but it still marks the diagram dirty).
   */
  setModelProperties(props: UserProperty[]): void {
    const base = this.base;
    if (!base) return;
    const byName = new Map<string, string>();
    for (const { name, value } of props) if (name.trim() && !isReservedPropertyName(name.trim())) byName.set(name.trim(), value);
    const wanted = [...byName].map(([name, value]) => ({ name, value }));
    if (JSON.stringify(wanted) === JSON.stringify(this.modelProperties())) return;
    const routingProperties = base.properties.filter(({ ref }) => isReservedProperty(ref));
    base.properties = [...wanted.map(({ name, value }) => {
      let def = base.propertyDefinitions.find((d) => !isReservedProperty(d.id) && d.name === name);
      if (!def) {
        def = { id: `propid-${newIdentifier().slice(3)}`, name, type: "string" };
        base.propertyDefinitions.push(def);
      }
      return { ref: def.id, value };
    }), ...routingProperties];
    this.onChange?.();
  }

  /** `id` is the model element's id (the shape id is the view node's). Null for a Note or a custom
   *  Enterprise Object: neither is a `ModelElement` (no type, no card) -- unreachable through the
   *  page's own UI today (no link/create-card entry is ever offered for either), guarded anyway so
   *  this never throws if that ever changes. */
  elementInfo(shapeId: string): { id: string; type: ElementType; name: string; cardId: string | null } | null {
    const bo = this.shape(shapeId)?.businessObject;
    if (!bo || isFreeText(bo)) return null;
    const el = bo as ModelElement;
    return { id: el.id, type: el.type, name: el.name, cardId: getCardId(el) };
  }

  selection(): string[] {
    return this.get<Selection>("selection").get().map((e) => e.id);
  }

  undo(): void { this.get<CommandStack>("commandStack").undo(); }
  redo(): void { this.get<CommandStack>("commandStack").redo(); }
  canUndo(): boolean { return this.get<CommandStack>("commandStack").canUndo(); }
  canRedo(): boolean { return this.get<CommandStack>("commandStack").canRedo(); }

  setCardAppearance(cards: ReadonlyMap<string, { name: string; color?: string }>, badge: boolean, name: boolean): void {
    this.get<ArchimateRenderer>("archimateRenderer").setCardAppearance(cards, badge, name);
    const elements = this.get<ElementRegistry>("elementRegistry").filter((element) =>
      !element.waypoints && Array.isArray(element.businessObject?.properties) && getCardId(element.businessObject) !== null,
    );
    this.get<EventBus>("eventBus").fire("elements.changed", { elements });
  }

  zoomBy(step: number): void { this.get<ZoomScroll>("zoomScroll").stepZoom(step); }
  // "auto" centres the drawing (Canvas.js accepts it; the d.ts only knows a Point).
  zoomFit(): void { this.get<Canvas>("canvas").zoom("fit-viewport", "auto" as unknown as Point); }

  /** The drawing as a standalone SVG document (as bpmn-js's saveSVG builds it). */
  async exportSvg(): Promise<string> {
    // Canvas.js returns the layer's <g> here (bpmn-js's saveSVG relies on it); the d.ts says CanvasLayer.
    const layer = this.get<Canvas>("canvas").getActiveLayer() as unknown as SVGGraphicsElement;
    const defs = this.container.querySelector("svg > defs");
    const box = layer.getBBox();
    return (
      '<?xml version="1.0" encoding="utf-8"?>\n' +
      '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" ' +
      `width="${box.width}" height="${box.height}" viewBox="${box.x} ${box.y} ${box.width} ${box.height}" version="1.1">` +
      (defs ? `<defs>${innerSVG(defs as SVGElement)}</defs>` : "") +
      innerSVG(layer) +
      "</svg>"
    );
  }

  destroy(): void {
    if (this.destroyed) return;
    this.destroyed = true;
    // diagram-js's palette wires a HoverTooltip (hover-tooltip/HoverTooltip.js) with a 300ms
    // debounce timer on every `mouseover` of a palette tile; it never listens for the diagram's
    // own teardown, so a tile hovered (e.g. by `userEvent.click`'s pointer-move-then-click) just
    // before a quick unmount leaves that timer pending. It later fires against a canvas container
    // already removed from the DOM and throws. Clearing it here, before the container goes away,
    // is the only hook point diagram-js gives us -- `_showTimer` is a private field with no public
    // API, same kind of reach-in as ArchimateRenderer's `_svg` access.
    const hoverTooltip = this.diagram.get<{ _showTimer?: ReturnType<typeof setTimeout> }>(
      "hoverTooltip",
      false,
    );
    if (hoverTooltip?._showTimer) clearTimeout(hoverTooltip._showTimer);
    this.diagram.destroy();
  }
}
