import type { Shape } from "diagram-js/lib/model/Types";
import { attr, create } from "tiny-svg";
import { installSvgStubs } from "@/test/svgStubs";
import { measuredName } from "./nativeText";

beforeAll(installSvgStubs);

it.each([
  { businessObject: { type: "Value" }, right: 124 },
  { businessObject: { isCustomObject: true, enterpriseObjectKey: "custom" }, right: 168 },
])("reserves the actual glyph region for $businessObject", ({ businessObject, right }) => {
  const shape = { width: 200, height: 100, businessObject, appearance: { horizontal: "right" } } as Shape;
  const text = measuredName(create("g"), shape, "Example", { top: 0, first: 13, horizontal: "center" });
  expect(Number(text.getAttribute("x"))).toBe(right);
});

it.each(["left", "center", "right"] as const)(
  "keeps %s alignment independent of all vertical choices",
  (horizontal) => {
    const y: number[] = [];
    for (const vertical of ["top", "middle", "bottom"] as const) {
      const shape = {
        width: 200,
        height: 160,
        businessObject: { type: "ApplicationComponent" },
        appearance: { horizontal, vertical, size: 20 },
      } as Shape;
      const text = measuredName(create("g"), shape, "Example", {
        top: 0,
        first: 13,
        horizontal: "center",
      });
      expect(attr(text, "text-anchor")).toBe(
        ({ left: "start", center: "middle", right: "end" } as const)[horizontal],
      );
      expect(Number(text.getAttribute("x"))).toBe(
        ({ left: 8, center: 88, right: 168 } as const)[horizontal],
      );
      y.push(Number(text.getAttribute("y")));
    }
    expect(y[0]).toBeLessThan(y[1]);
    expect(y[1]).toBeLessThan(y[2]);
  },
);

it("uses font measurements and reserves the region before a nested child", () => {
  const measure = vi
    .spyOn(SVGElement.prototype as SVGTextElement, "getComputedTextLength")
    .mockImplementation(function (this: SVGTextElement) {
      return [...(this.textContent ?? "")].reduce(
        (width, char) => width + (char === "W" ? 20 : 2),
        0,
      );
    });
  const shape = {
    x: 0,
    y: 0,
    width: 100,
    height: 160,
    businessObject: { type: "ApplicationComponent" },
    children: [{ x: 5, y: 50, width: 30, height: 40 }],
    appearance: { font: "Georgia", size: 20 },
  } as Shape;
  const wide = measuredName(create("g"), shape, "WWWWWWWWWWWW", {
    top: 0,
    first: 13,
    horizontal: "center",
  });
  expect(wide.querySelectorAll("tspan")).toHaveLength(1);
  expect(wide.textContent).toContain("…");
  const narrow = measuredName(create("g"), shape, "iiiiiiiiiiii", {
    top: 0,
    first: 13,
    horizontal: "center",
  });
  expect(narrow.textContent).toBe("iiiiiiiiiiii");
  expect(measure).toHaveBeenCalled();
  measure.mockRestore();
});

it("keeps bottom-aligned text clear of a linked-card caption", () => {
  const shape = {
    x: 0,
    y: 0,
    width: 200,
    height: 100,
    businessObject: { type: "ApplicationComponent" },
    appearance: { vertical: "bottom" },
  } as Shape;
  const text = measuredName(create("g"), shape, "Example", {
    top: 0,
    first: 13,
    horizontal: "center",
    caption: true,
  });
  expect(Number(text.getAttribute("y"))).toBe(76);
});

it.each(["child", "caption"])("renders no overflowing line when a %s leaves less height than the font", blocker => {
  const shape = { x: 0, y: 0, width: 200, height: 32, businessObject: { type: "ApplicationComponent" }, appearance: { size: 48 },
    children: blocker === "child" ? [{ x: 8, y: 14, width: 80, height: 40 }] : [],
  } as Shape;
  const text = measuredName(create("g"), shape, "Example", { top: 0, first: 13, horizontal: "center", caption: blocker === "caption" });
  expect(text.querySelectorAll("tspan")).toHaveLength(0);
});

it("keeps a full-width centered line within the usable rectangle before its glyph", () => {
  const measure = vi.spyOn(SVGElement.prototype as SVGTextElement, "getComputedTextLength").mockImplementation(function(this: SVGTextElement) { return (this.textContent?.length ?? 0) * 10; });
  const shape = { width: 200, height: 100, businessObject: { type: "ApplicationComponent" } } as Shape;
  const text = measuredName(create("g"), shape, "abcdefghijklmnop", { top: 0, first: 13, horizontal: "center" });
  expect(Number(text.getAttribute("x")) + 80).toBe(168);
  measure.mockRestore();
});
