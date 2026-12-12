import { ThemeProvider } from "@mui/material/styles";
import { render } from "@testing-library/react";
import Diagram from "diagram-js";
import type Canvas from "diagram-js/lib/core/Canvas";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import { attr } from "tiny-svg";
import { beforeAll, describe, expect, it } from "vitest";
import type ArchimateElementFactory from "@/features/archimate/engine/ArchimateElementFactory";
import type ArchimateModeling from "@/features/archimate/engine/ArchimateModeling";
import { ELEMENT_INFO } from "@/features/archimate/taxonomy/elements";
import { withBridge } from "@/test/archimateBridge";
import { installSvgStubs } from "@/test/svgStubs";
import { buildTheme } from "@/theme";
import ArchimateElementIcon from "./ArchimateElementIcon";

beforeAll(installSvgStubs);

function compareNativePart(native: Element | null, preview: Element | null, className: string) {
  expect(!!preview).toBe(!!native);
  if (!native || !preview) return;
  for (const attribute of ["d", "transform", "height", "width"])
    expect(preview.getAttribute(attribute)).toBe(native.getAttribute(attribute));
  for (const name of ["fill", "stroke", "stroke-width", "stroke-dasharray", "fill-opacity"])
    expect((preview.getAttribute(name) ?? "").replace(/px/g, "")).toBe(
      ((attr(native as SVGElement, name) as string) || "").replace(/px/g, ""),
    );
  if (className === "archimate-glyph") {
    const geometry = (element: Element) =>
      [...element.children].map((child) => ({
        tag: child.localName,
        attributes: Object.fromEntries(
          [...child.attributes]
            .filter((attribute) => attribute.name !== "xmlns")
            .map((attribute) => [attribute.name, attribute.value]),
        ),
      }));
    expect(geometry(preview)).toEqual(geometry(native));
  }
}

describe("ArchimateElementIcon", () => {
  it.each(["light", "dark"] as const)("matches the native standalone renderer in %s", (mode) => {
    const diagram = new Diagram({
      canvas: { container: document.createElement("div") },
      modules: withBridge(),
    });
    try {
      const factory = diagram.get<ArchimateElementFactory>("elementFactory");
      const modeling = diagram.get<ArchimateModeling>("modeling");
      const canvas = diagram.get<Canvas>("canvas");
      const registry = diagram.get<ElementRegistry>("elementRegistry");
      for (const elementId of ["Device", "DataObject", "Grouping"] as const) {
        const shape = modeling.createShape(
          factory.createShape({ elementType: elementId, name: "" }),
          { x: 200, y: 200 },
          canvas.getRootElement(),
        );
        const expected = registry.getGraphics(shape);
        const result = render(
          <ThemeProvider theme={buildTheme(mode)}>
            <ArchimateElementIcon elementId={elementId} />
          </ThemeProvider>,
        );
        const img = result.container.querySelector("img")!;
        const actual = new DOMParser().parseFromString(
          decodeURIComponent(img.src.split(",")[1]),
          "image/svg+xml",
        );
        const { width, height } = ELEMENT_INFO[elementId];
        expect(actual.documentElement.getAttribute("viewBox")).toBe(
          `-2 -2 ${width + 4} ${height + 4}`,
        );
        for (const className of [
          "archimate-body",
          "archimate-detail",
          "archimate-header",
          "archimate-glyph",
        ]) {
          const native = expected.querySelector(`.${className}`);
          const preview = actual.querySelector(`.${className}`);
          compareNativePart(native, preview, className);
        }
        expect(img.alt).toBe("");
        result.unmount();
      }
    } finally {
      diagram.destroy();
    }
  });
  it("takes an alt text and a size and remains a block", () => {
    const { container } = render(
      <ArchimateElementIcon elementId="Device" size={16} alt="Device" />,
    );
    const img = container.querySelector("img")!;
    expect(img.alt).toBe("Device");
    expect(getComputedStyle(img).height).toBe("16px");
    expect(getComputedStyle(img).display).toBe("block");
  });
  it.each(["not-an-element", null, undefined, "toString"])(
    "renders nothing for %s",
    (elementId) => {
      expect(
        render(<ArchimateElementIcon elementId={elementId} />).container.firstChild,
      ).toBeNull();
    },
  );
});
