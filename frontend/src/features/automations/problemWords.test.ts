import { describe, expect, it } from "vitest";
import type { AutomationProblem } from "@/types";
import { withoutRepeats } from "./problemWords";

const p = (code: string, path: string): AutomationProblem => ({ code, path, params: {} });

describe("withoutRepeats", () => {
  it("keeps one problem per code and place, in order", () => {
    expect(withoutRepeats([p("a", "x"), p("a", "x"), p("a", "y"), p("b", "x")])).toEqual([p("a", "x"), p("a", "y"), p("b", "x")]);
  });
});
