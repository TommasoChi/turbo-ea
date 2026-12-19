import { decomposeColor, getContrastRatio } from "@mui/material/styles";
import { expect } from "vitest";
import { surface } from "@/theme/tokens";

/** Keep the configured tint and check the rendered text against its composite on paper. */
export function expectReadableTint(
  element: Element,
  hue: string,
  alpha: number,
  paper: string = surface.light.paper,
) {
  const style = getComputedStyle(element);
  const rgba = decomposeColor(style.backgroundColor).values;
  expect(rgba.slice(0, 3)).toEqual(decomposeColor(hue).values);
  const opacity = rgba[3] ?? 1;
  expect(opacity).toBeCloseTo(alpha, 2);
  const channels = decomposeColor(paper).values.map((channel, i) =>
    Math.round(channel * (1 - opacity) + rgba[i] * opacity),
  );
  expect(getContrastRatio(style.color, `rgb(${channels.join(",")})`)).toBeGreaterThanOrEqual(4.5);
}
