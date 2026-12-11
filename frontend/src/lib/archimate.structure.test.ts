import { afterEach, describe, expect, it, vi } from "vitest";
import type { ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import { makeCardType as fixtureCardType } from "@/test/fixtures/metamodel";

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
  location: "other",
};
function makeCardType(
  input: Parameters<typeof fixtureCardType>[0] & { archimate_element?: string | null },
) {
  const { archimate_element, ...rest } = input;
  if (archimate_element && nativeLayers[archimate_element])
    layers.set(input.key!, nativeLayers[archimate_element]);
  return fixtureCardType(rest);
}
type Tokens = typeof import("@/theme/tokens");
async function load() {
  vi.resetModules();
  const m = await import("./archimate");
  return {
    ...m,
    buildArchimatePalette: (
      types: ReturnType<typeof makeCardType>[],
      options: { shade?: boolean } = {},
    ) => m.buildArchimatePalette(types, { ...options, layerByTypeKey: layers }),
  };
}
async function loadWithAccents(accents: Record<string, string>) {
  vi.doMock("@/theme/tokens", async (original) => ({
    ...(await original<Tokens>()),
    ARCHIMATE_LAYER_ACCENT: accents,
  }));
  return load();
}
afterEach(() => {
  vi.doUnmock("@/theme/tokens");
  layers.clear();
});
/** Plain RGB → HSL, the test's own oracle for what a shade keeps. */
function hsl(hex: string): { h: number; s: number; l: number } {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return { h: 0, s: 0, l };
  const d = max - min;
  const s = d / (1 - Math.abs(2 * l - 1));
  let h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  h /= 6;
  if (h < 0) h += 1;
  return { h, s, l };
}

const hueDistance = (a: number, b: number) => Math.min(Math.abs(a - b), 1 - Math.abs(a - b));

/**
 * Accents chosen to drive every branch of the HSL round trip: a red with
 * g < b (hue wraps), a red with g ≥ b, a green whose darker shade has a
 * channel below 0x10, a grey, a light blue (HSL lightness above 0.5), a purple
 * (hue above 2/3) and a saturated blue. Upper case on purpose: the unshaded
 * accent must come back exactly as given.
 */
const TEST_ACCENTS = {
  common: "#B03A5B",
  motivation: "#A0522D",
  strategy: "#2E7D0F",
  business: "#777777",
  application: "#7FA3D9",
  technology: "#8F5AA8",
  implementation: "#1565C0",
};

const ELEMENT_IN_LAYER: Record<keyof typeof TEST_ACCENTS, string> = {
  common: "location",
  motivation: "goal",
  strategy: "capability",
  business: "business-actor",
  application: "application-component",
  technology: "node",
  implementation: "work-package",
};

const crowd = (element: string, n: number, prefix = "T") =>
  Array.from({ length: n }, (_, i) =>
    makeCardType({ key: `${prefix}${i}`, color: "#000000", archimate_element: element }),
  );

describe("buildArchimatePalette shading arithmetic", () => {
  it.each(Object.keys(TEST_ACCENTS) as (keyof typeof TEST_ACCENTS)[])(
    "%s: three types get the accent and one 0.08 lightness step either side, hue and saturation kept",
    async (layer) => {
      const m = await loadWithAccents(TEST_ACCENTS);
      const accent = TEST_ACCENTS[layer];
      const base = hsl(accent);
      const types = crowd(ELEMENT_IN_LAYER[layer], 3);
      const to = Object.fromEntries(
        m.buildArchimatePalette(types, { shade: true }).map((c) => [c.key, c.to]),
      );
      expect(to.T1).toBe(accent);
      for (const [key, offset] of [
        ["T0", -0.08],
        ["T2", 0.08],
      ] as const) {
        expect(to[key], key).toMatch(/^#[0-9a-f]{6}$/);
        expect(m.isReadableAccent(to[key]), key).toBe(true);
        const got = hsl(to[key]);
        expect(got.l - base.l, `${layer} ${key} lightness`).toBeCloseTo(offset, 2);
        expect(Math.abs(got.s - base.s), `${layer} ${key} saturation`).toBeLessThan(0.03);
        if (base.s > 0) {
          expect(hueDistance(got.h, base.h), `${layer} ${key} hue`).toBeLessThan(0.01);
        } else {
          expect(got.s, `${layer} ${key} stays grey`).toBe(0);
        }
      }
    },
  );

  it("spreads a crowded layer over 0.32 in 0.04 steps, halving a step that is not readable", async () => {
    const m = await loadWithAccents(TEST_ACCENTS);
    const base = hsl(TEST_ACCENTS.application);
    const changes = m.buildArchimatePalette(crowd("data-object", 9), { shade: true });
    const to = Object.fromEntries(changes.map((c) => [c.key, c.to]));
    for (let i = 0; i < 9; i++) {
      const offset = (i - 4) * 0.04;
      // The lightest step (+0.16) is too pale for an accent; it falls back to half.
      const expected = i === 8 ? offset / 2 : offset;
      expect(m.isReadableAccent(to[`T${i}`]), `T${i}`).toBe(true);
      expect(hsl(to[`T${i}`]).l - base.l, `T${i}`).toBeCloseTo(expected, 2);
    }
  });

  it("two types sharing a layer sit half a step either side of the accent", async () => {
    const m = await loadWithAccents(TEST_ACCENTS);
    const base = hsl(TEST_ACCENTS.implementation);
    const to = Object.fromEntries(
      m.buildArchimatePalette(crowd("work-package", 2), { shade: true }).map((c) => [c.key, c.to]),
    );
    expect(hsl(to.T0).l - base.l).toBeCloseTo(-0.04, 2);
    expect(hsl(to.T1).l - base.l).toBeCloseTo(0.04, 2);
  });

  it("assigns shades by sorted key, whatever order the types arrive in", async () => {
    const m = await loadWithAccents(TEST_ACCENTS);
    const types = ["Delta", "Alpha", "Charlie", "Bravo"].map((key) =>
      makeCardType({ key, color: "#000000", archimate_element: "node" }),
    );
    const orders = [
      [0, 1, 2, 3],
      [3, 2, 1, 0],
      [1, 3, 0, 2],
      [2, 0, 3, 1],
    ];
    const results = orders.map((order) =>
      Object.fromEntries(
        m
          .buildArchimatePalette(
            order.map((i) => types[i]),
            { shade: true },
          )
          .map((c) => [c.key, c.to]),
      ),
    );
    for (const r of results) expect(r).toEqual(results[0]);
    const lightness = ["Alpha", "Bravo", "Charlie", "Delta"].map((k) => hsl(results[0][k]).l);
    for (let i = 1; i < lightness.length; i++) {
      expect(lightness[i], `step ${i}`).toBeGreaterThan(lightness[i - 1]);
    }
  });

  it("does not shade unless asked", async () => {
    const m = await loadWithAccents(TEST_ACCENTS);
    const types = crowd("node", 3);
    for (const changes of [m.buildArchimatePalette(types), m.buildArchimatePalette(types, {})]) {
      expect(changes.map((c) => c.to)).toEqual([
        TEST_ACCENTS.technology,
        TEST_ACCENTS.technology,
        TEST_ACCENTS.technology,
      ]);
    }
  });

  it("leaves unmapped and unknown types out, shaded or not", async () => {
    const m = await loadWithAccents(TEST_ACCENTS);
    const types = [
      makeCardType({ key: "A", color: "#123456" }),
      makeCardType({ key: "B", color: "#123456", archimate_element: null }),
      makeCardType({ key: "C", color: "#123456", archimate_element: "interaction" }),
    ];
    expect(m.buildArchimatePalette(types, { shade: true })).toEqual([]);
    expect(m.buildArchimatePalette(types)).toEqual([]);
  });
});

describe("isReadableAccent at its bounds", () => {
  it("draws the luminance line at 0.6", async () => {
    const m = await load();
    // #cbcbcb ≈ 0.597, #cccccc ≈ 0.604: both clear 1.6:1 against white and dark.
    expect(m.isReadableAccent("#cbcbcb")).toBe(true);
    expect(m.isReadableAccent("#cccccc")).toBe(false);
  });

  it("rejects a colour too close to the dark background", async () => {
    const m = await load();
    expect(m.isReadableAccent("#0a0a0a")).toBe(false);
    expect(m.isReadableAccent("#3a3a3a")).toBe(true);
  });

  it("rejects pale fills and non-colours", async () => {
    const m = await load();
    expect(m.isReadableAccent("#EDD779")).toBe(false);
    expect(m.isReadableAccent("#ffffff")).toBe(false);
    expect(m.isReadableAccent("blue")).toBe(false);
    expect(m.isReadableAccent("")).toBe(false);
    expect(m.ACCENT_MAX_LUMINANCE).toBe(0.6);
    expect(m.ACCENT_MIN_CONTRAST).toBe(1.6);
  });
});
