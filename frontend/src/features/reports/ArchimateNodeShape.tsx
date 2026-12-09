import { createElement, memo } from "react";
import { GLYPHS, type GlyphOp } from "@/features/archimate/engine/icons";
import { bodyDetail, bodyPath, NOTATION } from "@/features/archimate/engine/notation";
import type { ElementType } from "@/features/archimate/taxonomy/elements";
import { ARCHIMATE_TEXT_COLOR, SCREEN_INK } from "@/theme/tokens";
import { LDV_NODE_H, LDV_NODE_W } from "./ldvHandles";

function glyph(op: GlyphOp, key: number) {
  switch (op[0]) {
    case "circle":
      return createElement("circle", { key, cx: op[1], cy: op[2], r: op[3] });
    case "line":
      return createElement("line", { key, x1: op[1], y1: op[2], x2: op[3], y2: op[4] });
    case "rect":
      return createElement("rect", { key, x: op[1], y: op[2], width: op[3], height: op[4] });
    case "polyline":
      return createElement("polyline", { key, points: op[1].join(" ") });
    case "path":
      return createElement("path", { key, d: op[1] });
  }
}
function ArchimateNodeShape({
  element,
  outline,
}: {
  element: ElementType;
  outline: { stroke: string; strokeWidth: number; dash?: string };
}) {
  const { body, header, glyph: icon } = NOTATION[element];
  const detail = bodyDetail(body, LDV_NODE_W, LDV_NODE_H);
  return (
    <svg
      data-archimate-element={element}
      aria-hidden
      width="100%"
      height="100%"
      viewBox={`0 0 ${LDV_NODE_W} ${LDV_NODE_H}`}
      preserveAspectRatio="none"
      style={{
        position: "absolute",
        inset: 0,
        zIndex: -1,
        overflow: "visible",
        pointerEvents: "none",
      }}
    >
      <path
        data-native-body
        d={bodyPath(body, LDV_NODE_W, LDV_NODE_H)}
        fill={SCREEN_INK.paper}
        stroke={outline.stroke}
        strokeWidth={outline.strokeWidth}
        strokeDasharray={outline.dash}
      />
      {detail && (
        <path
          data-native-detail
          d={detail}
          fill="none"
          stroke={outline.stroke}
          strokeWidth={outline.strokeWidth}
        />
      )}
      {header && <path d={`M0 20H${LDV_NODE_W}`} stroke={outline.stroke} fill="none" />}
      {icon && (
        <g
          data-native-glyph={icon}
          transform={`translate(${LDV_NODE_W - 28} 8)`}
          fill="none"
          stroke={ARCHIMATE_TEXT_COLOR}
          strokeWidth={1}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          {GLYPHS[icon].map(glyph)}
        </g>
      )}
    </svg>
  );
}
export default memo(ArchimateNodeShape);
