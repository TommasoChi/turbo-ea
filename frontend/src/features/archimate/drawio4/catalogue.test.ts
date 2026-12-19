import fs from "node:fs";
import path from "node:path";

import { beforeAll, describe, expect, it } from "vitest";
import enCommon from "@/i18n/locales/en/common.json";
import { makeCardType, makeSubtype } from "@/test/fixtures/metamodel";
import { describeSourceScan } from "@/test/sourceScan";
import { ARCHIMATE_LAYER_ACCENT, ARCHIMATE_LAYER_FILL } from "@/theme/tokens";

import {
  ARCHIMATE_ELEMENT_IDS,
  ARCHIMATE_ELEMENTS,
  ARCHIMATE_LAYERS,
  ARCHIMATE_LIBRARY,
  ARCHIMATE_RELATIONSHIP_IDS,
  ARCHIMATE_RELATIONSHIPS,
  archimateLinePatternKey,
  archimateMarkerKey,
  archimateTargetEnds,
  elementFor,
  fillForElement,
  layerLabelKey,
  layerOf,
  relationshipEnds,
  relationshipLineStyle,
  styleForElement,
} from "./catalogue";

const COMMON = enCommon as Record<string, string>;
const commonKey = (key: string) => key.replace(/^common:/, "");

/**
 * The backend's vocabulary, read off disk: the string literals inside each
 * `frozenset({...})` assignment of `backend/app/services/archimate/drawio4.py`.
 */
function pythonSet(source: string, name: string): string[] {
  const start = source.indexOf(`${name}: frozenset[str] = frozenset(`);
  expect(start, `${name} not found in archimate/drawio4.py`).toBeGreaterThanOrEqual(0);
  const body = source.slice(start, source.indexOf("\n)\n", start));
  return [...body.matchAll(/^\s*"([a-z-]+)",/gm)].map((m) => m[1]).sort();
}

describeSourceScan("vocabulary parity with backend/app/services/archimate/drawio4.py", () => {
  let source: string;
  beforeAll(() => {
    source = fs
      .readFileSync(
        path.resolve(__dirname, "../../../../../backend/app/services/archimate/drawio4.py"),
        "utf8",
      )
      .replace(/\r\n/g, "\n");
  });
  it("has exactly the backend's element ids", () => {
    const backend = pythonSet(source, "ARCHIMATE_ELEMENTS");
    expect(backend.length).toBeGreaterThan(50);
    expect([...ARCHIMATE_ELEMENT_IDS].sort()).toEqual(backend);
  });

  it("has exactly the backend's relationship ids", () => {
    const backend = pythonSet(source, "ARCHIMATE_RELATIONSHIPS");
    expect(backend.length).toBeGreaterThan(5);
    expect([...ARCHIMATE_RELATIONSHIP_IDS].sort()).toEqual(backend);
  });
});

describe("element table", () => {
  it("names the ArchiMate 4 library", () => {
    expect(ARCHIMATE_LIBRARY).toBe("archimate4");
  });

  it.each(ARCHIMATE_ELEMENT_IDS)(
    "%s has a layer, an archimate4 stencil and an English name",
    (id) => {
      const def = ARCHIMATE_ELEMENTS[id];
      expect(ARCHIMATE_LAYERS).toContain(def.layer);
      expect(def.style).toContain("shape=mxgraph.archimate4.");
      expect(def.style).toContain(`archiDomain=${def.layer};`);
      expect(def.style.endsWith(";")).toBe(true);
      // Colours belong to the cell style, never to the stencil fragment.
      expect(def.style).not.toMatch(/fillColor|strokeColor|fontColor/);
      expect(COMMON[commonKey(def.labelKey)]).toBeTruthy();
    },
  );

  it("every layer has an English name, a fill and an accent", () => {
    for (const layer of ARCHIMATE_LAYERS) {
      expect(COMMON[commonKey(layerLabelKey(layer))]).toBeTruthy();
      expect(ARCHIMATE_LAYER_FILL[layer]).toMatch(/^#[0-9a-fA-F]{6}$/);
      expect(ARCHIMATE_LAYER_ACCENT[layer]).toMatch(/^#[0-9a-fA-F]{6}$/);
    }
  });

  it("copies the sidebar's stencil params", () => {
    expect(styleForElement("business-actor")).toBe(
      "shape=mxgraph.archimate4.element;appType=actor;archiType=square;archiDomain=business;",
    );
    expect(styleForElement("goal")).toBe(
      "shape=mxgraph.archimate4.element;appType=goal;archiType=oct;archiDomain=motivation;",
    );
    // Device has no archiType in the library.
    expect(styleForElement("device")).toBe(
      "shape=mxgraph.archimate4.element;appType=device;archiDomain=technology;",
    );
    expect(styleForElement("grouping")).toContain("dashed=1;");
    expect(ARCHIMATE_ELEMENTS.grouping.noFill).toBe(true);
    expect(ARCHIMATE_ELEMENTS.goal.noFill).toBeUndefined();
  });

  it("answers null for an unknown id", () => {
    expect(styleForElement("interaction")).toBeNull();
    expect(styleForElement(null)).toBeNull();
    expect(layerOf("toString")).toBeNull();
    expect(layerOf(undefined)).toBeNull();
    expect(fillForElement("nope")).toBeNull();
  });

  it("resolves layer and fill", () => {
    expect(layerOf("application-component")).toBe("application");
    expect(layerOf("work-package")).toBe("implementation");
    expect(fillForElement("node")).toBe(ARCHIMATE_LAYER_FILL.technology);
  });
});

describe("relationship table", () => {
  it.each(ARCHIMATE_RELATIONSHIP_IDS)("%s has its parts and an English name", (id) => {
    const def = ARCHIMATE_RELATIONSHIPS[id];
    expect(typeof def.line.dashed).toBe("boolean");
    expect("source" in def && "target" in def).toBe(true);
    expect(COMMON[commonKey(def.labelKey)]).toBeTruthy();
    expect(relationshipLineStyle(id)).toMatch(/startArrow=.*endArrow=.*dashed=[01];/);
  });

  it("draws the markers the palette draws", () => {
    expect(relationshipLineStyle("composition")).toBe(
      "startArrow=diamondThin;startFill=1;startSize=10;endArrow=none;dashed=0;",
    );
    expect(relationshipLineStyle("aggregation")).toBe(
      "startArrow=diamondThin;startFill=0;startSize=10;endArrow=none;dashed=0;",
    );
    expect(relationshipLineStyle("assignment")).toBe(
      "startArrow=oval;startFill=1;endArrow=block;endFill=1;dashed=0;",
    );
    expect(relationshipLineStyle("realization")).toBe(
      "startArrow=none;endArrow=block;endFill=0;dashed=1;",
    );
    expect(relationshipLineStyle("access")).toBe(
      "startArrow=none;endArrow=open;endFill=0;dashed=1;dashPattern=1 4;",
    );
    expect(relationshipLineStyle("flow")).toBe(
      "startArrow=none;endArrow=block;endFill=1;dashed=1;dashPattern=6 4;",
    );
    expect(relationshipLineStyle("association")).toBe("startArrow=none;endArrow=none;dashed=0;");
    expect(relationshipLineStyle("influence")).toBe(
      "startArrow=none;endArrow=open;endFill=0;dashed=1;dashPattern=6 4;",
    );
    expect(relationshipLineStyle("serving")).toBe(
      "startArrow=none;endArrow=open;endFill=1;dashed=0;",
    );
    expect(relationshipLineStyle("association-directed")).toBe(
      "startArrow=none;endArrow=openAsync;endFill=0;dashed=0;",
    );
  });

  it("swaps the ends when reversed and keeps the line", () => {
    expect(relationshipLineStyle("serving", true)).toBe(
      "startArrow=open;startFill=1;endArrow=none;dashed=0;",
    );
    expect(relationshipLineStyle("composition", true)).toBe(
      "startArrow=none;endArrow=diamondThin;endFill=1;endSize=10;dashed=0;",
    );
  });

  it("answers null for an unknown relationship", () => {
    expect(relationshipLineStyle("composed-of")).toBeNull();
    expect(relationshipLineStyle(null)).toBeNull();
  });
});

describe("archimateTargetEnds", () => {
  it("puts the target marker at the drawn end when inverse equals incoming", () => {
    expect(archimateTargetEnds("serving")).toBe("end");
    expect(archimateTargetEnds("serving", { inverse: false, incoming: false })).toBe("end");
    expect(archimateTargetEnds("serving", { inverse: true, incoming: true })).toBe("end");
    expect(archimateTargetEnds("serving", { inverse: true })).toBe("start");
    expect(archimateTargetEnds("serving", { incoming: true })).toBe("start");
  });

  it("ignores a flow value on every relationship but flow", () => {
    for (const flow of ["forward", "reverse", "bidirectional"] as const) {
      expect(archimateTargetEnds("serving", { flow })).toBe("end");
      expect(archimateTargetEnds("triggering", { flow, incoming: true })).toBe("start");
      expect(archimateTargetEnds("composition", { flow, inverse: true })).toBe("start");
    }
  });

  it("lets the flow decide a flow relationship, inverse ignored", () => {
    expect(archimateTargetEnds("flow", { flow: "forward" })).toBe("end");
    expect(archimateTargetEnds("flow", { flow: "forward", inverse: true })).toBe("end");
    expect(archimateTargetEnds("flow", { flow: "forward", incoming: true })).toBe("start");
    expect(archimateTargetEnds("flow", { flow: "reverse" })).toBe("start");
    expect(archimateTargetEnds("flow", { flow: "reverse", inverse: true })).toBe("start");
    expect(archimateTargetEnds("flow", { flow: "reverse", incoming: true })).toBe("end");
    expect(archimateTargetEnds("flow", { flow: "bidirectional" })).toBe("both");
    expect(
      archimateTargetEnds("flow", { flow: "bidirectional", incoming: true, inverse: true }),
    ).toBe("both");
  });

  it("reads a flow relationship with no flow value like any other", () => {
    expect(archimateTargetEnds("flow")).toBe("end");
    expect(archimateTargetEnds("flow", { inverse: true })).toBe("start");
    expect(archimateTargetEnds("flow", { incoming: true })).toBe("start");
    expect(archimateTargetEnds("flow", { inverse: true, incoming: true })).toBe("end");
  });
});

describe("relationshipEnds", () => {
  const { assignment, flow, serving, composition } = ARCHIMATE_RELATIONSHIPS;

  it("gives the table's own marker objects, source at the start, target at the end", () => {
    const ends = relationshipEnds("assignment")!;
    expect(ends.atStart).toBe(assignment.source);
    expect(ends.atEnd).toBe(assignment.target);
    expect(ends.line).toBe(assignment.line);
    expect(ends.atStart).toEqual({ arrow: "oval", fill: true });
    expect(ends.atEnd).toEqual({ arrow: "block", fill: true });
  });

  it("swaps the markers, never the line, when the target belongs at the start", () => {
    expect(relationshipEnds("assignment", { inverse: true })).toEqual({
      atStart: assignment.target,
      atEnd: assignment.source,
      line: assignment.line,
    });
    expect(relationshipEnds("composition", { incoming: true })).toEqual({
      atStart: null,
      atEnd: composition.source,
      line: composition.line,
    });
    expect(relationshipEnds("serving", { incoming: true, inverse: true })).toEqual({
      atStart: null,
      atEnd: serving.target,
      line: serving.line,
    });
  });

  it("puts a bidirectional flow's target marker at both ends", () => {
    expect(relationshipEnds("flow", { flow: "bidirectional" })).toEqual({
      atStart: flow.target,
      atEnd: flow.target,
      line: { dashed: true, dashPattern: "6 4" },
    });
    expect(relationshipEnds("flow", { flow: "reverse" })).toEqual({
      atStart: flow.target,
      atEnd: null,
      line: flow.line,
    });
  });

  it("answers null for an unknown relationship", () => {
    expect(relationshipEnds("composed-of")).toBeNull();
    expect(relationshipEnds(null)).toBeNull();
    expect(relationshipEnds(undefined, { flow: "forward" })).toBeNull();
  });
});

describe("archimateMarkerKey / archimateLinePatternKey", () => {
  it("names a marker by arrow, the fill the table asks for and its size", () => {
    expect(archimateMarkerKey({ arrow: "diamondThin", fill: true, size: 10 })).toBe(
      "diamondThin-filled-10",
    );
    expect(archimateMarkerKey({ arrow: "diamondThin", fill: false, size: 10 })).toBe(
      "diamondThin-hollow-10",
    );
    expect(archimateMarkerKey({ arrow: "block", fill: false })).toBe("block-hollow");
    expect(archimateMarkerKey({ arrow: "open", fill: true })).toBe("open-filled");
    expect(archimateMarkerKey({ arrow: "block", fill: true, size: 0 })).toBe("block-filled-0");
  });

  it("names a line pattern solid, default, or by its dash pattern", () => {
    expect(archimateLinePatternKey({ dashed: false })).toBe("solid");
    expect(archimateLinePatternKey({ dashed: false, dashPattern: "6 4" })).toBe("solid");
    expect(archimateLinePatternKey({ dashed: true })).toBe("default");
    expect(archimateLinePatternKey({ dashed: true, dashPattern: "1 4" })).toBe("1 4");
    expect(archimateLinePatternKey(ARCHIMATE_RELATIONSHIPS.influence.line)).toBe("6 4");
  });
});

describe("elementFor", () => {
  const type = makeCardType({
    key: "ITComponent",
    archimate_element: "node",
    subtypes: [
      makeSubtype({ key: "software", archimate_element: "system-software" }),
      makeSubtype({ key: "hardware" }),
      makeSubtype({ key: "cleared", archimate_element: null }),
    ],
  });

  it("prefers the subtype's own element", () => {
    expect(elementFor(type, "software")).toBe("system-software");
  });

  it("inherits the type's element when the subtype has none", () => {
    expect(elementFor(type, "hardware")).toBe("node");
    expect(elementFor(type, "cleared")).toBe("node");
    expect(elementFor(type, "missing")).toBe("node");
    expect(elementFor(type)).toBe("node");
    expect(elementFor(type, null)).toBe("node");
  });

  it("is null for an unmapped type or no type", () => {
    expect(elementFor(makeCardType({ key: "X" }))).toBeNull();
    expect(elementFor(makeCardType({ key: "X", archimate_element: null }), "a")).toBeNull();
    expect(elementFor(null)).toBeNull();
    expect(
      elementFor(
        makeCardType({
          key: "Y",
          subtypes: [makeSubtype({ key: "s", archimate_element: "goal" })],
        }),
        "s",
      ),
    ).toBe("goal");
  });
});

describe("an id this release does not know is unmapped, never an error", () => {
  // e.g. imported from an older bundle, or written by a newer backend.
  it("in every resolver", () => {
    expect(() => styleForElement("interaction")).not.toThrow();
    expect(styleForElement("interaction")).toBeNull();
    expect(layerOf("contract")).toBeNull();
    expect(fillForElement("gap")).toBeNull();
    expect(relationshipLineStyle("composed-of")).toBeNull();
    expect(relationshipLineStyle("__proto__")).toBeNull();
    expect(elementFor(makeCardType({ key: "Old", archimate_element: "interaction" }))).toBeNull();
  });

  it("an unknown subtype override falls back to the type's element", () => {
    const type = makeCardType({
      key: "Mixed",
      archimate_element: "node",
      subtypes: [makeSubtype({ key: "old", archimate_element: "representation" })],
    });
    expect(elementFor(type, "old")).toBe("node");
  });
});
