import type { Element } from "diagram-js/lib/model/Types";
import UpdateStyleHandler, { type UpdateStyleContext } from "./UpdateStyleHandler";

it("keeps independent styles and local names through a mixed patch, reset, undo and redo", () => {
  const first = {
    businessObject: { type: "ApplicationComponent" },
    style: { fillColor: { r: 1, g: 2, b: 3 } },
    appearance: { localName: "Local", font: "Georgia" },
  } as Element;
  const second = {
    businessObject: { type: "Serving" },
    waypoints: [],
    appearance: { dx: 30, orientation: "vertical" },
  } as unknown as Element;
  const handler = new UpdateStyleHandler();
  const context: UpdateStyleContext = {
    elements: [first, second],
    patch: { lineColor: { r: 10, g: 20, b: 30 }, size: 28 },
  };
  handler.execute(context);
  expect(first.style?.fillColor).toEqual({ r: 1, g: 2, b: 3 });
  expect(first.appearance).toEqual({ localName: "Local", font: "Georgia", size: 28 });
  expect(second.appearance).toEqual({ dx: 30, orientation: "vertical" });
  handler.revert(context);
  expect(first.appearance).toEqual({ localName: "Local", font: "Georgia" });
  expect(second.style).toBeUndefined();
  handler.execute(context);
  const reset: UpdateStyleContext = { elements: [first, second], reset: true, patch: {} };
  handler.execute(reset);
  expect(first.appearance).toEqual({ localName: "Local" });
  expect(second.appearance).toBeUndefined();
  handler.revert(reset);
  expect(first.appearance?.size).toBe(28);
  expect(second.appearance?.orientation).toBe("vertical");
});

it("updates the legacy custom fill in the Label carrier without retaining a stale style", () => {
  const custom = {
    businessObject: { isCustomObject: true },
    style: { fillColor: { r: 1, g: 2, b: 3 } },
  } as Element;
  new UpdateStyleHandler().execute({
    elements: [custom],
    patch: { fillColor: { r: 10, g: 20, b: 30 } },
  });
  expect(custom.appearance?.fill).toEqual([10, 20, 30]);
  expect(custom.style).toBeUndefined();
});
