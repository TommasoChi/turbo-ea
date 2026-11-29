import { describe, expect, it } from "vitest";
import { CAPTURE_IGNORE_ATTR, keepInCapture } from "./captureIgnore";

describe("captureIgnore", () => {
  it("names the attribute data-capture-ignore", () => {
    expect(CAPTURE_IGNORE_ATTR).toBe("data-capture-ignore");
  });

  it("drops an element carrying the attribute and keeps the rest", () => {
    const ignored = document.createElement("div");
    ignored.setAttribute("data-capture-ignore", "");
    expect(keepInCapture(ignored)).toBe(false);
    expect(keepInCapture(document.createElement("div"))).toBe(true);
  });

  it("keeps a node that is not an element", () => {
    expect(keepInCapture(document.createTextNode("x"))).toBe(true);
  });
});
