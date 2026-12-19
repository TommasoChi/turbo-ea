/**
 * Structural rules for the ArchiMate 4 vocabulary: what every
 * element and relationship must look like for DrawIO to draw it, the exact
 * stencils and markers the built-in metamodel's defaults depend on, and the
 * line styles generated for each relationship.
 *
 * Every test loads the module freshly inside its own body (`load()`): the
 * tables are built while the module loads, and Stryker (`ignoreStatic`) only
 * credits a module-level initialiser to a test that ran that load itself. A
 * static import at the top of the file runs during collection, outside any
 * test, and kills none of the table's mutants.
 */
import { describe, expect, it, vi } from "vitest";

import enCommon from "@/i18n/locales/en/common.json";
import { makeCardType, makeSubtype } from "@/test/fixtures/metamodel";
import type { CardType } from "@/types";

type ArchimateModule = typeof import("./catalogue");

const COMMON = enCommon as Record<string, string>;

async function load(): Promise<ArchimateModule> {
  vi.resetModules();
  return import("./catalogue");
}

/** A DrawIO style fragment as ordered [key, value] pairs, checked for shape. */
function parseStyle(style: string): [string, string][] {
  expect(style.endsWith(";"), style).toBe(true);
  expect(style).not.toMatch(/undefined|null|NaN|Stryker/);
  const segments = style.slice(0, -1).split(";");
  const pairs = segments.map((segment) => {
    expect(segment, `empty or bare segment in ${style}`).toMatch(/^[A-Za-z]+=[^=;]+$/);
    const [key, value] = segment.split("=");
    return [key, value] as [string, string];
  });
  const keys = pairs.map(([k]) => k);
  expect(new Set(keys).size, `duplicate key in ${style}`).toBe(keys.length);
  return pairs;
}

const styleMap = (style: string) => Object.fromEntries(parseStyle(style));

/** The line markers DrawIO's mxGraph knows (mxConstants.ARROW_* plus the stencil extras). */
const DRAWIO_MARKERS = new Set([
  "classic",
  "classicThin",
  "block",
  "blockThin",
  "open",
  "openThin",
  "openAsync",
  "async",
  "oval",
  "diamond",
  "diamondThin",
  "box",
  "halfCircle",
  "dash",
  "cross",
  "circle",
  "circlePlus",
  "baseDash",
  "doubleBlock",
]);

/** The ArchiMate 4 library draws these with no `archiType` (their own outline). */
const NO_ARCHI_TYPE = new Set(["device", "deliverable", "plateau"]);

/** Behaviour (and strategy behaviour) elements: the rounded box. */
const ROUNDED_APP_TYPES = new Set([
  "serv",
  "proc",
  "func",
  "event",
  "capability",
  "valueStream",
  "course",
  "workPackage",
]);

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

describe("library constants", () => {
  it("names DrawIO's ArchiMate 4 library and its stencil prefix", async () => {
    const m = await load();
    expect(m.ARCHIMATE_LIBRARY).toBe("archimate4");
    expect(m.ARCHIMATE_SHAPE_PREFIX).toBe("mxgraph.archimate4.");
  });

  it("lists the seven layers in the library's palette order", async () => {
    const m = await load();
    expect([...m.ARCHIMATE_LAYERS]).toEqual([
      "motivation",
      "strategy",
      "business",
      "application",
      "technology",
      "implementation",
      "common",
    ]);
  });

  it("fills each layer with the ArchiMate 4 library's own colour", async () => {
    const m = await load();
    const fills = Object.fromEntries(
      m.ARCHIMATE_LAYERS.map((layer) => {
        const id = m.ARCHIMATE_ELEMENT_IDS.find((e) => m.layerOf(e) === layer)!;
        return [layer, m.fillForElement(id)];
      }),
    );
    expect(fills).toEqual({
      common: "#E5DFD3",
      motivation: "#D1BADC",
      strategy: "#EFBD5D",
      business: "#EDD779",
      application: "#B0D0D9",
      technology: "#BCD9AE",
      implementation: "#F1BBB7",
    });
  });
});

// ---------------------------------------------------------------------------
// Elements
// ---------------------------------------------------------------------------

describe("element table: rules every row keeps", () => {
  it("has 58 elements, each id once, in layer-contiguous order", async () => {
    const m = await load();
    expect(m.ARCHIMATE_ELEMENT_IDS).toHaveLength(58);
    expect(Object.keys(m.ARCHIMATE_ELEMENTS)).toEqual(m.ARCHIMATE_ELEMENT_IDS);
    expect(new Set(m.ARCHIMATE_ELEMENT_IDS).size).toBe(58);
    // Grouped by layer: a layer's elements form one run.
    const runs = m.ARCHIMATE_ELEMENT_IDS.map((id) => m.ARCHIMATE_ELEMENTS[id].layer).filter(
      (layer, i, all) => i === 0 || all[i - 1] !== layer,
    );
    expect(new Set(runs).size).toBe(runs.length);
  });

  it("puts every element in exactly one known layer, and every layer has elements", async () => {
    const m = await load();
    const byLayer = new Map<string, string[]>();
    for (const id of m.ARCHIMATE_ELEMENT_IDS) {
      const { layer } = m.ARCHIMATE_ELEMENTS[id];
      expect(m.ARCHIMATE_LAYERS, id).toContain(layer);
      byLayer.set(layer, [...(byLayer.get(layer) ?? []), id]);
    }
    expect([...byLayer.keys()].sort()).toEqual([...m.ARCHIMATE_LAYERS].sort());
    const total = [...byLayer.values()].reduce((n, ids) => n + ids.length, 0);
    expect(total).toBe(58);
  });

  it("files a layer-prefixed id under that layer", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_ELEMENT_IDS) {
      const prefix = id.split("-")[0];
      if (["business", "application", "technology"].includes(prefix)) {
        expect(m.layerOf(id), id).toBe(prefix);
      }
    }
  });

  it("draws every element as a complete archimate4 element stencil", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_ELEMENT_IDS) {
      const def = m.ARCHIMATE_ELEMENTS[id];
      const pairs = parseStyle(def.style);
      const keys = pairs.map(([k]) => k);
      const style = Object.fromEntries(pairs);
      const expectedKeys = [
        "shape",
        "appType",
        ...(NO_ARCHI_TYPE.has(id) ? [] : ["archiType"]),
        ...(id === "grouping" ? ["dashed"] : []),
        "archiDomain",
      ];
      expect(keys, id).toEqual(expectedKeys);
      expect(style.shape, id).toBe(`${m.ARCHIMATE_SHAPE_PREFIX}element`);
      expect(style.shape.startsWith("mxgraph.archimate4."), id).toBe(true);
      expect(style.appType, id).toMatch(/^[a-z][A-Za-z]*$/);
      expect(style.archiDomain, id).toBe(def.layer);
      checkShape(style, def.layer, id);
      // Colours belong to the cell style, never to the stencil fragment.
      expect(def.style, id).not.toMatch(/fillColor|strokeColor|fontColor/);
      expect(m.styleForElement(id), id).toBe(def.style);
    }
  });

  it("gives every element its own stencil", async () => {
    const m = await load();
    const styles = m.ARCHIMATE_ELEMENT_IDS.map((id) => m.ARCHIMATE_ELEMENTS[id].style);
    expect(new Set(styles).size).toBe(styles.length);
  });

  it("names every element by a common-namespace key that resolves in English", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_ELEMENT_IDS) {
      const { labelKey } = m.ARCHIMATE_ELEMENTS[id];
      expect(labelKey).toBe(`common:archimate.elements.${id}`);
      expect(COMMON[labelKey.replace(/^common:/, "")], labelKey).toBeTruthy();
    }
  });

  it("fills every element with its layer's fill, and only Grouping is unfilled", async () => {
    const m = await load();
    const { ARCHIMATE_LAYER_FILL } = await import("@/theme/tokens");
    for (const id of m.ARCHIMATE_ELEMENT_IDS) {
      const def = m.ARCHIMATE_ELEMENTS[id];
      const fill = m.fillForElement(id);
      expect(fill, id).toBe(ARCHIMATE_LAYER_FILL[def.layer]);
      expect(fill, id).toMatch(/^#[0-9A-Fa-f]{6}$/);
      expect(def.noFill === true, id).toBe(id === "grouping");
      if (id !== "grouping") expect("noFill" in def, id).toBe(false);
    }
  });

  it("names every layer by a key that resolves in English", async () => {
    const m = await load();
    for (const layer of m.ARCHIMATE_LAYERS) {
      expect(m.layerLabelKey(layer)).toBe(`common:archimate.layers.${layer}`);
      expect(COMMON[`archimate.layers.${layer}`], layer).toBeTruthy();
    }
  });
});

/**
 * The elements the built-in card types and subtypes are mapped to
 * (`backend/app/services/seed.py`, migration 186): what a default diagram draws.
 */
const SEED_ELEMENT_STYLES: Record<string, string> = {
  goal: "appType=goal;archiType=oct;archiDomain=motivation;",
  grouping: "appType=grouping;archiType=square;dashed=1;archiDomain=common;",
  location: "appType=location;archiType=square;archiDomain=common;",
  "work-package": "appType=workPackage;archiType=rounded;archiDomain=implementation;",
  "business-actor": "appType=actor;archiType=square;archiDomain=business;",
  "business-function": "appType=func;archiType=rounded;archiDomain=business;",
  "business-process": "appType=proc;archiType=rounded;archiDomain=business;",
  product: "appType=product;archiType=square;archiDomain=business;",
  capability: "appType=capability;archiType=rounded;archiDomain=strategy;",
  "value-stream": "appType=valueStream;archiType=rounded;archiDomain=strategy;",
  "application-component": "appType=comp;archiType=square;archiDomain=application;",
  "application-interface": "appType=interface;archiType=square;archiDomain=application;",
  "data-object": "appType=passive;archiType=square;archiDomain=application;",
  node: "appType=node;archiType=square;archiDomain=technology;",
  "system-software": "appType=sysSw;archiType=square;archiDomain=technology;",
  device: "appType=device;archiDomain=technology;",
  "technology-service": "appType=serv;archiType=rounded;archiDomain=technology;",
  artifact: "appType=artifact;archiType=square;archiDomain=technology;",
};

describe("elements the built-in metamodel maps to", () => {
  it.each(Object.entries(SEED_ELEMENT_STYLES))(
    "%s draws the library's stencil",
    async (id, rest) => {
      const m = await load();
      expect(m.styleForElement(id)).toBe(`shape=mxgraph.archimate4.element;${rest}`);
      expect(m.ARCHIMATE_ELEMENTS[id as keyof typeof m.ARCHIMATE_ELEMENTS].noFill).toBe(
        id === "grouping" ? true : undefined,
      );
    },
  );
});

// ---------------------------------------------------------------------------
// Element helpers
// ---------------------------------------------------------------------------

describe("element lookups", () => {
  it("isArchimateElement takes known ids only", async () => {
    const m = await load();
    expect(m.isArchimateElement("node")).toBe(true);
    expect(m.isArchimateElement("grouping")).toBe(true);
    for (const value of ["", "Node", "interaction", "toString", "__proto__", "constructor"]) {
      expect(m.isArchimateElement(value), value).toBe(false);
    }
    for (const value of [null, undefined, 42, {}, ["node"]]) {
      expect(m.isArchimateElement(value)).toBe(false);
    }
  });

  it("styleForElement, layerOf and fillForElement answer null for an unknown id", async () => {
    const m = await load();
    for (const value of ["interaction", "toString", "", null, undefined]) {
      expect(m.styleForElement(value)).toBeNull();
      expect(m.layerOf(value)).toBeNull();
      expect(m.fillForElement(value)).toBeNull();
    }
    expect(m.layerOf("plateau")).toBe("implementation");
    expect(m.layerOf("stakeholder")).toBe("motivation");
  });

  it("elementFor reads the subtype first, then the type", async () => {
    const m = await load();
    const type = makeCardType({
      key: "ITComponent",
      archimate_element: "node",
      subtypes: [
        makeSubtype({ key: "software", archimate_element: "system-software" }),
        makeSubtype({ key: "", archimate_element: "goal" }),
        makeSubtype({ key: "old", archimate_element: "representation" }),
      ],
    });
    expect(m.elementFor(type, "software")).toBe("system-software");
    // An empty subtype key means "no subtype", never a match on a key-less row.
    expect(m.elementFor(type, "")).toBe("node");
    expect(m.elementFor(type, "old")).toBe("node");
    expect(m.elementFor(type)).toBe("node");
    expect(m.elementFor(null, "software")).toBeNull();
    expect(m.elementFor(undefined)).toBeNull();
  });

  it("elementFor copes with a type that carries no subtypes list", async () => {
    const m = await load();
    const bare = { archimate_element: "capability" } as Pick<
      CardType,
      "archimate_element" | "subtypes"
    >;
    expect(m.elementFor(bare, "anything")).toBe("capability");
    expect(m.elementFor({ archimate_element: "nope" } as typeof bare, "x")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Relationships
// ---------------------------------------------------------------------------

describe("relationship table: rules every row keeps", () => {
  it("has 12 relationships, each id once", async () => {
    const m = await load();
    expect(m.ARCHIMATE_RELATIONSHIP_IDS).toHaveLength(12);
    expect(Object.keys(m.ARCHIMATE_RELATIONSHIPS)).toEqual(m.ARCHIMATE_RELATIONSHIP_IDS);
  });

  it("draws every end with a DrawIO marker, a boolean fill and an optional whole size", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_RELATIONSHIP_IDS) {
      const def = m.ARCHIMATE_RELATIONSHIPS[id];
      for (const marker of [def.source, def.target]) if (marker) checkMarker(marker, id);
      // Only Association is drawn with no marker at either end.
      expect(def.source === null && def.target === null, id).toBe(id === "association");
    }
  });

  it("dashes exactly the four relationships ArchiMate draws dashed", async () => {
    const m = await load();
    const dashed = m.ARCHIMATE_RELATIONSHIP_IDS.filter(
      (id) => m.ARCHIMATE_RELATIONSHIPS[id].line.dashed,
    );
    expect(dashed.sort()).toEqual(["access", "flow", "influence", "realization"]);
    for (const id of m.ARCHIMATE_RELATIONSHIP_IDS) {
      const { line } = m.ARCHIMATE_RELATIONSHIPS[id];
      expect(typeof line.dashed, id).toBe("boolean");
      if (line.dashPattern !== undefined) {
        expect(line.dashed, id).toBe(true);
        expect(line.dashPattern, id).toMatch(/^\d+ \d+$/);
      }
    }
  });

  it("writes a well-formed line style with both ends and the dash", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_RELATIONSHIP_IDS) {
      for (const reversed of [false, true]) {
        checkLine(m, id, reversed);
      }
    }
  });

  it("reverses only when asked: the ends swap, the line stays", async () => {
    const m = await load();
    const ends = (style: string) => {
      const s = styleMap(style);
      const pick = (end: string) =>
        Object.fromEntries(
          Object.entries(s)
            .filter(([k]) => k.startsWith(end))
            .map(([k, v]) => [k.slice(end.length), v]),
        );
      return { start: pick("start"), end: pick("end"), dashed: s.dashed, pattern: s.dashPattern };
    };
    for (const id of m.ARCHIMATE_RELATIONSHIP_IDS) {
      const forward = m.relationshipLineStyle(id)!;
      expect(m.relationshipLineStyle(id, false)).toBe(forward);
      const back = ends(m.relationshipLineStyle(id, true)!);
      const fwd = ends(forward);
      expect(back.start, id).toEqual(fwd.end);
      expect(back.end, id).toEqual(fwd.start);
      expect([back.dashed, back.pattern], id).toEqual([fwd.dashed, fwd.pattern]);
    }
    // A one-ended relationship reads differently once reversed.
    expect(m.relationshipLineStyle("serving", true)).not.toBe(m.relationshipLineStyle("serving"));
  });

  it("draws no two relationships alike", async () => {
    const m = await load();
    const styles = m.ARCHIMATE_RELATIONSHIP_IDS.map((id) => m.relationshipLineStyle(id));
    expect(new Set(styles).size).toBe(styles.length);
  });

  it("names every relationship by a key that resolves in English", async () => {
    const m = await load();
    for (const id of m.ARCHIMATE_RELATIONSHIP_IDS) {
      const { labelKey } = m.ARCHIMATE_RELATIONSHIPS[id];
      expect(labelKey).toBe(`common:archimate.relationships.${id}`);
      expect(COMMON[labelKey.replace(/^common:/, "")], labelKey).toBeTruthy();
    }
  });

  it("isArchimateRelationship and relationshipLineStyle refuse unknown ids", async () => {
    const m = await load();
    expect(m.isArchimateRelationship("flow")).toBe(true);
    for (const value of ["", "composed-of", "toString", "__proto__", null, undefined, 3, {}]) {
      expect(m.isArchimateRelationship(value)).toBe(false);
    }
    for (const value of ["composed-of", "hasOwnProperty", "", null, undefined]) {
      expect(m.relationshipLineStyle(value)).toBeNull();
      expect(m.relationshipLineStyle(value, true)).toBeNull();
    }
  });
});

/**
 * The relationships the built-in relation types are mapped to (`seed.py`,
 * migration 186), forward and — where a default sets `archimate_inverse` —
 * reversed.
 */
const SEED_RELATIONSHIP_STYLES: Record<string, [string, string | null]> = {
  realization: [
    "startArrow=none;endArrow=block;endFill=0;dashed=1;",
    "startArrow=block;startFill=0;endArrow=none;dashed=1;",
  ],
  serving: [
    "startArrow=none;endArrow=open;endFill=1;dashed=0;",
    "startArrow=open;startFill=1;endArrow=none;dashed=0;",
  ],
  access: ["startArrow=none;endArrow=open;endFill=0;dashed=1;dashPattern=1 4;", null],
  assignment: [
    "startArrow=oval;startFill=1;endArrow=block;endFill=1;dashed=0;",
    "startArrow=block;startFill=1;endArrow=oval;endFill=1;dashed=0;",
  ],
  aggregation: [
    "startArrow=diamondThin;startFill=0;startSize=10;endArrow=none;dashed=0;",
    "startArrow=none;endArrow=diamondThin;endFill=0;endSize=10;dashed=0;",
  ],
  flow: ["startArrow=none;endArrow=block;endFill=1;dashed=1;dashPattern=6 4;", null],
  triggering: [
    "startArrow=none;endArrow=block;endFill=1;dashed=0;",
    "startArrow=block;startFill=1;endArrow=none;dashed=0;",
  ],
  influence: ["startArrow=none;endArrow=open;endFill=0;dashed=1;dashPattern=6 4;", null],
  association: [
    "startArrow=none;endArrow=none;dashed=0;",
    "startArrow=none;endArrow=none;dashed=0;",
  ],
};

describe("relationships the built-in metamodel maps to", () => {
  it.each(Object.entries(SEED_RELATIONSHIP_STYLES))(
    "%s draws the palette's markers",
    async (id, [forward, reversed]) => {
      const m = await load();
      expect(m.relationshipLineStyle(id)).toBe(forward);
      if (reversed !== null) expect(m.relationshipLineStyle(id, true)).toBe(reversed);
    },
  );
});

// ---------------------------------------------------------------------------
// Palette preset
// ---------------------------------------------------------------------------

function checkShape(style: Record<string, string>, layer: string, id: string) {
  if (NO_ARCHI_TYPE.has(id)) return;
  expect(["square", "rounded", "oct"], id).toContain(style.archiType);
  expect(style.archiType === "oct", id).toBe(layer === "motivation");
  if (layer !== "motivation")
    expect(style.archiType === "rounded", id).toBe(ROUNDED_APP_TYPES.has(style.appType));
}

function checkMarker(marker: import("./catalogue").ArchimateMarker, id: string) {
  expect(DRAWIO_MARKERS.has(marker.arrow), id).toBe(true);
  expect(typeof marker.fill, id).toBe("boolean");
  if (marker.size !== undefined)
    expect(Number.isInteger(marker.size) && marker.size > 0, id).toBe(true);
  expect(marker.size !== undefined, id).toBe(marker.arrow.startsWith("diamond"));
}

function checkEnd(
  end: string,
  marker: import("./catalogue").ArchimateMarker | null,
  s: Record<string, string>,
  id: string,
) {
  const keys = [end + "Arrow"];
  expect(s[end + "Arrow"], id).toBe(marker?.arrow ?? "none");
  if (!marker) return keys;
  keys.push(end + "Fill");
  expect(s[end + "Fill"], id).toBe(marker.fill ? "1" : "0");
  if (marker.size !== undefined) {
    keys.push(end + "Size");
    expect(s[end + "Size"], id).toBe(String(marker.size));
  }
  return keys;
}

function checkLine(
  m: ArchimateModule,
  id: import("./catalogue").ArchimateRelationshipId,
  reversed: boolean,
) {
  const def = m.ARCHIMATE_RELATIONSHIPS[id];
  const style = m.relationshipLineStyle(id, reversed)!;
  const pairs = parseStyle(style);
  const s = Object.fromEntries(pairs);
  const [atStart, atEnd] = reversed ? [def.target, def.source] : [def.source, def.target];
  const expectedKeys = [...checkEnd("start", atStart, s, id), ...checkEnd("end", atEnd, s, id)];
  expectedKeys.push("dashed");
  if (def.line.dashPattern) expectedKeys.push("dashPattern");
  expect(
    pairs.map(([k]) => k),
    `${id} reversed=${reversed}`,
  ).toEqual(expectedKeys);
  expect(s.dashed, id).toBe(def.line.dashed ? "1" : "0");
  expect(s.dashPattern, id).toBe(def.line.dashPattern);
}
