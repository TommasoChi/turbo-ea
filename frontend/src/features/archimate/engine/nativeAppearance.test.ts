import type { Element } from "diagram-js/lib/model/Types";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import { changedAppearancePatch, nativeFormatDefaults } from "./nativeAppearance";

it("resolves native note and relation defaults, including a custom registry colour", () => {
  expect(nativeFormatDefaults("Note").appearance.horizontal).toBe("left");
  const relation = nativeFormatDefaults("Serving");
  const asHex = (value: { r: number; g: number; b: number }) =>
    `#${[value.r, value.g, value.b].map((n) => n.toString(16).padStart(2, "0")).join("")}`;
  expect(asHex(relation.lineColor)).toBe(ARCHIMATE_TEXT_COLOR);
  expect(asHex(nativeFormatDefaults("ApplicationComponent").lineColor)).toBe(
    ARCHIMATE_LAYER_COLORS.application.stroke,
  );
  expect(asHex(nativeFormatDefaults("Note", "#123456").lineColor)).toBe("#123456");
});

it("keeps explicit clearing while excluding effective no-op patch members", () => {
  const element = {
    businessObject: { type: "ApplicationComponent" },
    appearance: { size: 12 },
  } as Element;
  expect(
    changedAppearancePatch(
      element,
      { size: 12, horizontal: "center", font: "Arial", vertical: "top" },
      [],
    ),
  ).toEqual({});
  expect(changedAppearancePatch(element, { size: null }, [])).toEqual({ size: null });
});
