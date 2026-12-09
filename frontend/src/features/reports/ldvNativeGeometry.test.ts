import { expect, it } from "vitest";
import { nativeHandleOffset } from "./ldvNativeGeometry";

it("keeps rectangular handles and moves ellipse handles onto the native outline", () => {
  expect(nativeHandleOffset("ApplicationComponent", "top", 0.12)).toEqual({ top: 0 });
  expect(nativeHandleOffset("Value", "top", 0.12).top).toBeGreaterThan(10);
  expect(nativeHandleOffset("Value", "bottom", 0.12).bottom).toBeGreaterThan(10);
  expect(nativeHandleOffset("Device", "top", 0.5)).toEqual({ top: 0 });
});
