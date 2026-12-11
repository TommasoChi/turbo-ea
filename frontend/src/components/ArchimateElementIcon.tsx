import Box from "@mui/material/Box";
import { GLYPH_STROKE, glyphMarkup } from "@/features/archimate/engine/icons";
import { bodyDetail, bodyPath, NOTATION } from "@/features/archimate/engine/notation";
import { ELEMENT_INFO, isElementType } from "@/features/archimate/taxonomy/elements";
import { ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import type { ArchimateElementIconProps } from "@/types";

export type { ArchimateElementIconProps } from "@/types";

import {
  GROUPING_DASH,
  glyphOrigin,
  HEADER_HEIGHT,
  nativeElementColors,
  SHAPE_IS_THE_SYMBOL,
} from "@/features/archimate/engine/nativeAppearance";

/** A plain native instance: no linked card, saved formatting, name or badge. */
export default function ArchimateElementIcon({
  elementId,
  size = 24,
  alt = "",
  color,
}: ArchimateElementIconProps) {
  if (!isElementType(elementId)) return null;
  const { width, height } = ELEMENT_INFO[elementId];
  const { body, header, glyph } = NOTATION[elementId];
  const colors = nativeElementColors(elementId, color);
  const detail = bodyDetail(body, width, height);
  const origin = glyphOrigin(body, width);
  // Only token/registry colours and native geometry enter this SVG; no user HTML.
  const safeColor = (value: string) => value.replace(/[&<>"']/g, "");
  const stroke = safeColor(colors.stroke);
  const fill =
    elementId === "AndJunction"
      ? ARCHIMATE_TEXT_COLOR
      : elementId === "OrJunction"
        ? "white"
        : colors.fill;
  const markup =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 ${width + 4} ${height + 4}">` +
    `<path class="archimate-body" d="${bodyPath(body, width, height)}" fill="${safeColor(fill)}" stroke="${stroke}" stroke-width="1.5"${elementId === "Grouping" ? ` stroke-dasharray="${GROUPING_DASH}"` : ""}/>` +
    (detail
      ? `<path class="archimate-detail" d="${detail}" fill="none" stroke="${stroke}" stroke-width="1.5"/>`
      : "") +
    (header
      ? `<rect class="archimate-header" x="0" y="0" width="${width}" height="${HEADER_HEIGHT}" fill="${stroke}" fill-opacity="0.3" stroke="${stroke}" stroke-width="1.5"/>`
      : "") +
    (glyph && !SHAPE_IS_THE_SYMBOL.has(body)
      ? `<g class="archimate-glyph" transform="translate(${origin.x}, ${origin.y})" ${Object.entries(
          GLYPH_STROKE,
        )
          .map(([key, value]) => `${key}="${value}"`)
          .join(" ")}>${glyphMarkup(glyph)}</g>`
      : "") +
    "</svg>";
  return (
    <Box
      component="img"
      src={`data:image/svg+xml,${encodeURIComponent(markup)}`}
      alt={alt}
      data-archimate-element={elementId}
      sx={{
        width: Math.round((size * (width + 4)) / (height + 4)),
        height: size,
        flexShrink: 0,
        display: "block",
      }}
    />
  );
}
