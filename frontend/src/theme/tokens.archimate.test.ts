import { describe, expect, it } from "vitest";
import { LAYER_ORDER } from "@/features/archimate/taxonomy/elements";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "./tokens";

describe("ArchiMate layer tokens", () => {
  it("covers every layer with a fill and a stroke hex", () => {
    for (const l of LAYER_ORDER) {
      expect(ARCHIMATE_LAYER_COLORS[l].fill).toMatch(/^#[0-9a-f]{6}$/i);
      expect(ARCHIMATE_LAYER_COLORS[l].stroke).toMatch(/^#[0-9a-f]{6}$/i);
    }
    expect(Object.keys(ARCHIMATE_LAYER_COLORS).sort()).toEqual([...LAYER_ORDER].sort());
  });
  it("uses the conventional layer hues", () => {
    expect(ARCHIMATE_LAYER_COLORS.business.fill).toBe("#ffffb5");
    expect(ARCHIMATE_LAYER_COLORS.application.fill).toBe("#b5ffff");
    expect(ARCHIMATE_LAYER_COLORS.technology.fill).toBe("#c9e7b7");
  });
  it("keeps text dark enough on every fill", () => {
    expect(ARCHIMATE_TEXT_COLOR).toBe("#1a1a1a");
  });
});

import { contrastRatio, relativeLuminance } from "@/lib/color";
import { ARCHIMATE_LAYER_ACCENT, TYPE_COLOR_CONTRAST_BACKGROUNDS } from "./tokens";

const REFERENCE_FILLS = {
  common: "#E5DFD3",
  motivation: "#D1BADC",
  strategy: "#EFBD5D",
  business: "#EDD779",
  application: "#B0D0D9",
  technology: "#BCD9AE",
  implementation: "#F1BBB7",
};
type Layer = keyof typeof REFERENCE_FILLS;
const LAYERS = Object.keys(REFERENCE_FILLS) as Layer[];
/** HSL hue in degrees of a #rrggbb colour. */
function hue(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (d === 0) return 0;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}

/** CIE L*a*b* of a #rrggbb colour (D65). */
function lab(hex: string): [number, number, number] {
  const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const [r, g, b] = [1, 3, 5].map((i) => lin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047;
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883;
  const f = (t: number) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
  return [116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))];
}

describe("ArchiMate card accent tokens", () => {
  it("has an accent for exactly the layers that have a fill", () => {
    expect(Object.keys(ARCHIMATE_LAYER_ACCENT).sort()).toEqual([...LAYERS].sort());
  });

  it.each(LAYERS)("the %s accent is readable on both themes", (layer) => {
    const accent = ARCHIMATE_LAYER_ACCENT[layer];
    expect(relativeLuminance(accent)).toBeLessThanOrEqual(0.6);
    // The colour picker's low-contrast warning (components/ColorPicker.tsx).
    expect(contrastRatio(accent, "#ffffff")).toBeGreaterThanOrEqual(1.6);
    expect(contrastRatio(accent, "#121212")).toBeGreaterThanOrEqual(1.6);
  });

  it.each(LAYERS)("the %s accent keeps its fill's hue and is darker", (layer) => {
    const fill = REFERENCE_FILLS[layer];
    const accent = ARCHIMATE_LAYER_ACCENT[layer];
    const delta = Math.abs(hue(fill) - hue(accent));
    expect(Math.min(delta, 360 - delta)).toBeLessThanOrEqual(10);
    expect(relativeLuminance(accent)).toBeLessThan(relativeLuminance(fill));
  });

  it("keeps every pair of layer accents distinguishable", () => {
    for (const [i, a] of LAYERS.entries()) {
      for (const b of LAYERS.slice(i + 1)) {
        const [la, lb] = [lab(ARCHIMATE_LAYER_ACCENT[a]), lab(ARCHIMATE_LAYER_ACCENT[b])];
        const deltaE = Math.hypot(la[0] - lb[0], la[1] - lb[1], la[2] - lb[2]);
        expect(deltaE, `${a} vs ${b}`).toBeGreaterThanOrEqual(20);
      }
    }
  });
});

it("contrast backgrounds are valid six-digit hex tokens", () => {
  for (const value of Object.values(TYPE_COLOR_CONTRAST_BACKGROUNDS))
    expect(value).toMatch(/^#[0-9a-f]{6}$/i);
});
