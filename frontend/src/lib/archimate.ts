import type { ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import { ARCHIMATE_LAYER_ACCENT, TYPE_COLOR_CONTRAST_BACKGROUNDS } from "@/theme/tokens";
import type { CardType, PaletteChange } from "@/types";
import { contrastRatio, isHexColor, relativeLuminance } from "./color";
/** Bounds every preset colour keeps (the colour picker's own warning). */
export const ACCENT_MAX_LUMINANCE = 0.6;
export const ACCENT_MIN_CONTRAST = 1.6;

/** True when `hex` is a readable accent: luminance ≤ 0.6 and no low-contrast warning. */
export function isReadableAccent(hex: string): boolean {
  return (
    isHexColor(hex) &&
    relativeLuminance(hex) <= ACCENT_MAX_LUMINANCE &&
    contrastRatio(hex, TYPE_COLOR_CONTRAST_BACKGROUNDS.light) >= ACCENT_MIN_CONTRAST &&
    contrastRatio(hex, TYPE_COLOR_CONTRAST_BACKGROUNDS.dark) >= ACCENT_MIN_CONTRAST
  );
}

export type { PaletteChange } from "@/types";

function hexToHsl(hex: string): [number, number, number] {
  const r = Number.parseInt(hex.slice(1, 3), 16) / 255;
  const g = Number.parseInt(hex.slice(3, 5), 16) / 255;
  const b = Number.parseInt(hex.slice(5, 7), 16) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  const h =
    max === r
      ? ((g - b) / d + (g < b ? 6 : 0)) / 6
      : max === g
        ? ((b - r) / d + 2) / 6
        : ((r - g) / d + 4) / 6;
  return [h, s, l];
}

function hslToHex(h: number, s: number, l: number): string {
  const hue = (p: number, q: number, t: number) => {
    let tt = t;
    if (t < 0) tt += 1;
    if (t > 1) tt -= 1;
    if (tt < 1 / 6) return p + (q - p) * 6 * tt;
    if (tt < 1 / 2) return q;
    if (tt < 2 / 3) return p + (q - p) * (2 / 3 - tt) * 6;
    return p;
  };
  let r = l;
  let g = l;
  let b = l;
  if (s !== 0) {
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    const p = 2 * l - q;
    r = hue(p, q, h + 1 / 3);
    g = hue(p, q, h);
    b = hue(p, q, h - 1 / 3);
  }
  const to = (v: number) =>
    Math.round(Math.min(1, Math.max(0, v)) * 255)
      .toString(16)
      .padStart(2, "0");
  return `#${to(r)}${to(g)}${to(b)}`;
}

/** Largest HSL lightness step between two neighbouring shades. */
const SHADE_STEP = 0.08;
/** The whole spread of one layer's shades, darkest to lightest. */
const SHADE_SPREAD = 0.32;

/**
 * `base` moved by `offset` in HSL lightness, pulled back toward `base` until it
 * is a readable accent again (the base itself always is).
 */
function shade(base: string, offset: number): string {
  const [h, s, l] = hexToHsl(base);
  for (let f = 1; f > 0.01; f /= 2) {
    const candidate = hslToHex(h, s, Math.min(1, Math.max(0, l + offset * f)));
    if (isReadableAccent(candidate)) return candidate;
  }
  return base;
}

function accentFamily(layer: ArchimateLayer | "common" | undefined) {
  if (layer === "physical") return "technology";
  if (layer === "other") return "common";
  return layer;
}

/**
 * The colour changes "Apply ArchiMate colours" makes: every card type with a
 * mapped (known) element gets its layer's accent, and the ones already that
 * colour are left out. With `shade`, types sharing a layer get evenly spaced
 * lightness steps of the accent instead, assigned by sorted type key — the same
 * types give the same colours whatever order they arrive in.
 */
export function buildArchimatePalette(
  types: CardType[],
  {
    shade: shadeLayers = false,
    layerByTypeKey,
  }: { shade?: boolean; layerByTypeKey: ReadonlyMap<string, ArchimateLayer | "common"> },
): PaletteChange[] {
  const byLayer = new Map<keyof typeof ARCHIMATE_LAYER_ACCENT, CardType[]>();
  for (const type of types) {
    const nativeLayer = layerByTypeKey.get(type.key);
    const layer = accentFamily(nativeLayer);
    if (!layer) continue;
    byLayer.set(layer, [...(byLayer.get(layer) ?? []), type]);
  }
  const target = new Map<string, string>();
  for (const [layer, members] of byLayer) {
    const accent = ARCHIMATE_LAYER_ACCENT[layer];
    const sorted = [...members].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
    const n = sorted.length;
    const step = n > 1 ? Math.min(SHADE_STEP, SHADE_SPREAD / (n - 1)) : 0;
    sorted.forEach((type, i) => {
      const offset = shadeLayers ? (i - (n - 1) / 2) * step : 0;
      target.set(type.key, offset === 0 ? accent : shade(accent, offset));
    });
  }
  return changesFor(types, (type) => target.get(type.key) ?? null);
}

/**
 * The colour changes "Restore default colours" makes: every type with a
 * `default_color` (the built-ins) that is not already that colour.
 */
export function buildDefaultPalette(types: CardType[]): PaletteChange[] {
  return changesFor(types, (type) => (isHexColor(type.default_color) ? type.default_color : null));
}

function changesFor(
  types: CardType[],
  colourOf: (type: CardType) => string | null,
): PaletteChange[] {
  const out: PaletteChange[] = [];
  for (const type of types) {
    const to = colourOf(type);
    if (!to || (type.color || "").toLowerCase() === to.toLowerCase()) continue;
    out.push({ key: type.key, type, from: type.color, to });
  }
  return out;
}
