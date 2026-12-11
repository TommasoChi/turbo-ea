import { describe, expect, it } from "vitest";
import type { ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import { makeCardType as fixtureCardType } from "@/test/fixtures/metamodel";
import { ARCHIMATE_LAYER_ACCENT } from "@/theme/tokens";
import { buildArchimatePalette as build, buildDefaultPalette, isReadableAccent } from "./archimate";
import { contrastRatio, relativeLuminance } from "./color";

const layers = new Map<string, ArchimateLayer>();
const nativeLayers: Record<string, ArchimateLayer> = {
  "application-component": "application",
  "application-interface": "application",
  "data-object": "application",
  goal: "motivation",
  node: "technology",
  device: "technology",
  capability: "strategy",
  "business-actor": "business",
  "work-package": "implementation",
  grouping: "other",
};
function makeCardType(
  input: Parameters<typeof fixtureCardType>[0] & { archimate_element?: string | null },
) {
  const { archimate_element, ...rest } = input;
  if (archimate_element && nativeLayers[archimate_element])
    layers.set(input.key!, nativeLayers[archimate_element]);
  return fixtureCardType(rest);
}
const buildArchimatePalette = (
  types: ReturnType<typeof makeCardType>[],
  options: { shade?: boolean } = {},
) => build(types, { ...options, layerByTypeKey: layers });
describe("buildArchimatePalette", () => {
  const app = makeCardType({
    key: "Application",
    color: "#0f7eb5",
    archimate_element: "application-component",
  });
  const iface = makeCardType({
    key: "Interface",
    color: "#02afa4",
    archimate_element: "application-interface",
  });
  const data = makeCardType({
    key: "DataObject",
    color: "#774fcc",
    archimate_element: "data-object",
  });
  const goal = makeCardType({ key: "Objective", color: "#c7527d", archimate_element: "goal" });
  const unmapped = makeCardType({ key: "Custom", color: "#123456" });
  const unknown = makeCardType({
    key: "Legacy",
    color: "#123456",
    archimate_element: "interaction",
  });
  const already = makeCardType({
    key: "Node",
    color: ARCHIMATE_LAYER_ACCENT.technology.toUpperCase(),
    archimate_element: "node",
  });

  it("gives every mapped type its layer accent", () => {
    const changes = buildArchimatePalette([app, goal]);
    expect(changes).toEqual([
      { key: "Application", type: app, from: "#0f7eb5", to: ARCHIMATE_LAYER_ACCENT.application },
      { key: "Objective", type: goal, from: "#c7527d", to: ARCHIMATE_LAYER_ACCENT.motivation },
    ]);
  });

  it("skips unmapped, unknown and unchanged types", () => {
    expect(buildArchimatePalette([unmapped, unknown, already])).toEqual([]);
  });

  it("without shading, types sharing a layer share the accent", () => {
    const to = buildArchimatePalette([app, iface, data]).map((c) => c.to);
    expect(new Set(to)).toEqual(new Set([ARCHIMATE_LAYER_ACCENT.application]));
  });

  it("with shading, types sharing a layer get distinct, deterministic steps", () => {
    const a = buildArchimatePalette([app, iface, data], { shade: true });
    const b = buildArchimatePalette([data, app, iface], { shade: true });
    const byKey = (cs: typeof a) => Object.fromEntries(cs.map((c) => [c.key, c.to]));
    expect(byKey(a)).toEqual(byKey(b));
    expect(new Set(Object.values(byKey(a))).size).toBe(3);
    // Order of the result follows the input.
    expect(b.map((c) => c.key)).toEqual(["DataObject", "Application", "Interface"]);
    // The middle key (sorted) keeps the accent itself.
    expect(byKey(a).DataObject).toBe(ARCHIMATE_LAYER_ACCENT.application);
    // A lone type in its layer is not shaded.
    expect(buildArchimatePalette([goal], { shade: true })[0].to).toBe(
      ARCHIMATE_LAYER_ACCENT.motivation,
    );
  });

  it("darker shades go to the earlier keys", () => {
    const shades = Object.fromEntries(
      buildArchimatePalette([app, iface, data], { shade: true }).map((c) => [c.key, c.to]),
    );
    expect(relativeLuminance(shades.Application)).toBeLessThan(
      relativeLuminance(shades.DataObject),
    );
    expect(relativeLuminance(shades.DataObject)).toBeLessThan(relativeLuminance(shades.Interface));
  });

  it("keeps every produced colour inside the readability bounds, even for a crowded layer", () => {
    for (const layer of Object.values(nativeLayers)) {
      const element = Object.keys(nativeLayers).find((key) => nativeLayers[key] === layer)!;
      const crowd = Array.from({ length: 9 }, (_, i) =>
        makeCardType({ key: `T${i}`, color: "#000000", archimate_element: element }),
      );
      for (const change of buildArchimatePalette(crowd, { shade: true })) {
        expect(change.to).toMatch(/^#[0-9a-f]{6}$/);
        expect(relativeLuminance(change.to)).toBeLessThanOrEqual(0.6);
        expect(contrastRatio(change.to, "#ffffff")).toBeGreaterThanOrEqual(1.6);
        expect(contrastRatio(change.to, "#121212")).toBeGreaterThanOrEqual(1.6);
      }
    }
  });
});

describe("buildDefaultPalette", () => {
  it("restores each type's default colour and skips the rest", () => {
    const changed = makeCardType({
      key: "Application",
      color: "#2f8aa6",
      default_color: "#0f7eb5",
    });
    const same = makeCardType({ key: "Interface", color: "#02AFA4", default_color: "#02afa4" });
    const custom = makeCardType({ key: "Custom", color: "#2f8aa6", default_color: null });
    const bad = makeCardType({ key: "Odd", color: "#2f8aa6", default_color: "blue" });
    expect(buildDefaultPalette([changed, same, custom, bad])).toEqual([
      { key: "Application", type: changed, from: "#2f8aa6", to: "#0f7eb5" },
    ]);
  });
});

describe("isReadableAccent", () => {
  it("accepts mid-tones and rejects pale or near-black colours", () => {
    expect(isReadableAccent(ARCHIMATE_LAYER_ACCENT.business)).toBe(true);
    expect(isReadableAccent("#ffffb5")).toBe(false);
    expect(isReadableAccent("#0a0a0a")).toBe(false);
    expect(isReadableAccent("not-a-colour")).toBe(false);
  });
});

it("maps native physical/other to technology/common and shades their shared family together", () => {
  const types = [
    fixtureCardType({ key: "Physical", color: "#000000" }),
    fixtureCardType({ key: "Technology", color: "#000000" }),
    fixtureCardType({ key: "Other", color: "#000000" }),
  ];
  const native = new Map<string, ArchimateLayer>([
    ["Physical", "physical"],
    ["Technology", "technology"],
    ["Other", "other"],
  ]);
  expect(build(types, { layerByTypeKey: native }).map((row) => row.to)).toEqual([
    ARCHIMATE_LAYER_ACCENT.technology,
    ARCHIMATE_LAYER_ACCENT.technology,
    ARCHIMATE_LAYER_ACCENT.common,
  ]);
  const shaded = build(types, { shade: true, layerByTypeKey: native });
  expect(shaded[0].to).not.toBe(shaded[1].to);
  expect(shaded[2].to).toBe(ARCHIMATE_LAYER_ACCENT.common);
});
it("computes shades before pruning rows already using their assigned shade", () => {
  const types = [
    fixtureCardType({ key: "A", color: "#000000" }),
    fixtureCardType({ key: "B", color: "#000000" }),
    fixtureCardType({ key: "C", color: "#000000" }),
  ];
  const native = new Map<string, ArchimateLayer>(types.map((type) => [type.key, "application"]));
  const initial = build(types, { shade: true, layerByTypeKey: native });
  const changed = [{ ...types[0], color: initial[0].to }, types[1], types[2]];
  expect(build(changed, { shade: true, layerByTypeKey: native })).toEqual(initial.slice(1));
});
