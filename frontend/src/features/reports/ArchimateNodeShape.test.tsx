import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { bodyPath } from "@/features/archimate/engine/notation";
import type { ElementType } from "@/features/archimate/taxonomy/elements";
import { ARCHIMATE_TEXT_COLOR, SCREEN_INK } from "@/theme/tokens";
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

type GlyphCase = {
  element: ElementType;
  glyph: string;
  primitives: readonly (readonly [string, Record<string, string>])[];
};

const glyphCases: GlyphCase[] = [
  {
    element: "BusinessActor",
    glyph: "actor",
    primitives: [
      ["circle", { cx: "8", cy: "4", r: "2.5" }],
      ["line", { x1: "8", y1: "6.5", x2: "8", y2: "11" }],
      ["line", { x1: "4", y1: "8", x2: "12", y2: "8" }],
      ["polyline", { points: "4 15 8 11 12 15" }],
    ],
  },
  {
    element: "ApplicationComponent",
    glyph: "component",
    primitives: [
      ["rect", { x: "4", y: "2", width: "10", height: "12" }],
      ["rect", { x: "2", y: "4", width: "4", height: "3" }],
      ["rect", { x: "2", y: "9", width: "4", height: "3" }],
    ],
  },
  {
    element: "BusinessRole",
    glyph: "role",
    primitives: [
      ["path", { d: "M5 4H11A3 4 0 0 1 11 12H5A3 4 0 0 1 5 4Z" }],
      ["path", { d: "M11 4A3 4 0 0 0 11 12" }],
    ],
  },
];

describe("native element glyphs", () => {
  it.each(glyphCases)(
    "preserves the $element symbol primitives and stroke",
    ({ element, glyph, primitives }) => {
      const { container } = render(
        <ArchimateNodeShape
          element={element}
          outline={{ stroke: SCREEN_INK.secondary, strokeWidth: 3, dash: "4 2" }}
        />,
      );
      const svg = container.querySelector("svg");
      expect(svg).toHaveAttribute("viewBox", "0 0 200 80");
      expect(svg).toHaveAttribute("preserveAspectRatio", "none");
      expect(svg).toHaveStyle({
        position: "absolute",
        inset: "0",
        zIndex: "-1",
        overflow: "visible",
        pointerEvents: "none",
      });
      const body = container.querySelector("[data-native-body]");
      expect(body).toHaveAttribute("fill", SCREEN_INK.paper);
      expect(body).toHaveAttribute("stroke", SCREEN_INK.secondary);
      expect(body).toHaveAttribute("stroke-width", "3");
      expect(body).toHaveAttribute("stroke-dasharray", "4 2");
      const symbol = container.querySelector("[data-native-glyph]");
      expect(symbol).toHaveAttribute("data-native-glyph", glyph);
      expect(symbol).toHaveAttribute("transform", "translate(172 8)");
      expect(symbol).toHaveAttribute("fill", "none");
      expect(symbol).toHaveAttribute("stroke", ARCHIMATE_TEXT_COLOR);
      expect(symbol).toHaveAttribute("stroke-width", "1");
      expect(symbol).toHaveAttribute("stroke-linecap", "round");
      expect(symbol).toHaveAttribute("stroke-linejoin", "round");
      expect(symbol?.children).toHaveLength(primitives.length);
      primitives.forEach(([tag, attributes], index) => {
        const primitive = symbol?.children[index];
        expect(primitive?.localName).toBe(tag);
        for (const [name, value] of Object.entries(attributes))
          expect(primitive).toHaveAttribute(name, value);
      });
      expect(
        container.querySelector("svg > path:not([data-native-body]):not([data-native-detail])"),
      ).toBeNull();
    },
  );

  it("draws the passive-object header and removes it when switched to a grouping", () => {
    const { container, rerender } = render(
      <ArchimateNodeShape
        element="DataObject"
        outline={{ stroke: SCREEN_INK.secondary, strokeWidth: 2 }}
      />,
    );
    const header = container.querySelector(
      "svg > path:not([data-native-body]):not([data-native-detail])",
    );
    expect(header).toHaveAttribute("d", "M0 20H200");
    expect(header).toHaveAttribute("stroke", SCREEN_INK.secondary);
    expect(header).toHaveAttribute("fill", "none");
    expect(container.querySelector("[data-native-glyph]")).toBeTruthy();
    rerender(
      <ArchimateNodeShape
        element="Grouping"
        outline={{ stroke: SCREEN_INK.secondary, strokeWidth: 2 }}
      />,
    );
    expect(
      container.querySelector("svg > path:not([data-native-body]):not([data-native-detail])"),
    ).toBeNull();
    expect(container.querySelector("[data-native-glyph]")).toBeNull();
  });
});
