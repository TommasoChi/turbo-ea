import { afterEach, describe, expect, it } from "vitest";
import { focusField } from "./focusField";

afterEach(() => {
  document.body.innerHTML = "";
});

const html = (s: string) => {
  document.body.innerHTML = s;
};

describe("focusField", () => {
  it("focuses the input a path names", () => {
    html('<input data-problem-path="name" /><input data-problem-path="other" />');
    focusField("name");
    expect(document.activeElement).toBe(document.querySelector('[data-problem-path="name"]'));
  });

  it("focuses the first field inside a wrapper that carries the path", () => {
    html('<div data-problem-path="when"><span>x</span><input id="inner" /></div>');
    focusField("when");
    expect(document.activeElement?.id).toBe("inner");
  });

  it("falls back to the closest part around a path with no field of its own", () => {
    html('<input id="row" data-problem-path="conditions.members[0]" /><input id="all" data-problem-path="conditions" />');
    focusField("conditions.members[0].value");
    expect(document.activeElement?.id).toBe("row");
    focusField("conditions.members[3].value");
    expect(document.activeElement?.id).toBe("all");
  });

  it("lands on the page heading when nothing answers to the path", () => {
    html('<h1 tabindex="-1" data-problem-fallback id="h">Title</h1><input data-problem-path="x" />');
    focusField("nothing.here");
    expect(document.activeElement?.id).toBe("h");
  });

  it("never treats the path as a selector", () => {
    html('<h1 tabindex="-1" data-problem-fallback id="h">Title</h1>');
    expect(() => focusField('a"] , [x')).not.toThrow();
    expect(document.activeElement?.id).toBe("h");
  });
});
