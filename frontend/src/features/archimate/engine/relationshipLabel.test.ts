import { describe, expect, it } from "vitest";
import { relationshipLabelPlacement } from "./relationshipLabel";

describe("relationship label placement", () => {
  const route = [
    { x: 0, y: 0 },
    { x: 100, y: 0 },
    { x: 100, y: 200 },
  ];
  it("uses the length midpoint with zero offset", () => {
    expect(relationshipLabelPlacement(route)).toEqual({ x: 100, y: 50, rotation: 0 });
  });
  it("keeps canvas offsets when a bent route reverses", () => {
    expect(relationshipLabelPlacement([...route].reverse(), 30, -20)).toEqual({
      x: 130,
      y: 30,
      rotation: 0,
    });
  });
  it("rotates vertical text counterclockwise about the offset position", () => {
    expect(relationshipLabelPlacement(route, -25, -60, "vertical")).toEqual({
      x: 75,
      y: -10,
      rotation: -90,
    });
  });
});
