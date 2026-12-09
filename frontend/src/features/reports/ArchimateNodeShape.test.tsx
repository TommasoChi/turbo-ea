import { render } from "@testing-library/react";
import { expect, it } from "vitest";
import { bodyPath } from "@/features/archimate/engine/notation";
import { SCREEN_INK } from "@/theme/tokens";
import ArchimateNodeShape from "./ArchimateNodeShape";

it("draws the native Device body, detail and device glyph", () => {
  const { container } = render(
    <ArchimateNodeShape
      element="Device"
      outline={{ stroke: SCREEN_INK.secondary, strokeWidth: 2 }}
    />,
  );
  expect(container.querySelector("[data-native-body]")).toHaveAttribute(
    "d",
    bodyPath("box3d", 200, 80),
  );
  expect(container.querySelector("[data-native-detail]")).toBeTruthy();
  expect(container.querySelector("[data-native-glyph=device]")).toBeTruthy();
});
