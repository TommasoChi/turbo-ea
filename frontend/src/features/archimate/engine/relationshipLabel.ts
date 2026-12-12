/** The native renderer's length midpoint, with offsets in canvas coordinates. */
export function relationshipLabelPlacement(
  points: readonly { x: number; y: number }[],
  dx = 0,
  dy = 0,
  orientation: "horizontal" | "vertical" = "horizontal",
): { x: number; y: number; rotation: number } {
  const lengths = points.slice(1).map((p, i) => Math.hypot(p.x - points[i].x, p.y - points[i].y));
  let left = lengths.reduce((a, b) => a + b, 0) / 2;
  let anchor = points[0] ?? { x: 0, y: 0 };
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i] || i === lengths.length - 1) {
      const t = lengths[i] ? left / lengths[i] : 0;
      anchor = {
        x: Math.round((points[i].x + (points[i + 1].x - points[i].x) * t) * 100) / 100,
        y: Math.round((points[i].y + (points[i + 1].y - points[i].y) * t) * 100) / 100,
      };
      break;
    }
    left -= lengths[i];
  }
  return { x: anchor.x + dx, y: anchor.y + dy, rotation: orientation === "vertical" ? -90 : 0 };
}
