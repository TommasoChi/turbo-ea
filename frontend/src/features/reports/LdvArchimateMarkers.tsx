import { memo } from "react";
import type { MarkerId } from "@/features/archimate/engine/connectionStyle";
export interface LdvMarkerPlacement {
  x: number;
  y: number;
  angle: number;
}
function MarkerAt({
  marker,
  at,
  color,
  backdrop,
  strokeWidth,
}: {
  marker: MarkerId;
  at: LdvMarkerPlacement;
  color: string;
  backdrop: string;
  strokeWidth: number;
}) {
  const filled = marker === "diamond-filled" || marker === "arrow-filled" || marker === "dot";
  const fill = marker === "arrow-open" ? "none" : filled ? color : backdrop;
  const d = marker.startsWith("diamond")
    ? "M0 5L5 0L10 5L5 10Z"
    : marker === "arrow-open"
      ? "M0 0L10 5L0 10"
      : "M0 0L10 5L0 10Z";
  return (
    <g
      data-archimate-marker={marker}
      transform={`translate(${at.x} ${at.y}) rotate(${at.angle}) translate(-10 -5)`}
      fill={fill}
      stroke={color}
      strokeWidth={strokeWidth}
      style={{ pointerEvents: "none" }}
    >
      {marker === "dot" ? <circle cx={5} cy={5} r={3.5} /> : <path d={d} />}
    </g>
  );
}
function LdvArchimateMarkers({
  atStart,
  atEnd,
  start,
  end,
  ...paint
}: {
  atStart: MarkerId | null;
  atEnd: MarkerId | null;
  start: LdvMarkerPlacement;
  end: LdvMarkerPlacement;
  color: string;
  backdrop: string;
  strokeWidth: number;
}) {
  return (
    <>
      {atStart && <MarkerAt marker={atStart} at={start} {...paint} />}
      {atEnd && <MarkerAt marker={atEnd} at={end} {...paint} />}
    </>
  );
}
export default memo(LdvArchimateMarkers);
