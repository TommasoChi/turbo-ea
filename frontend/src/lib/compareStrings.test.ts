import { expect, it } from "vitest";
import { compareStrings } from "./compareStrings";

it("orders strings by UTF-16 code units regardless of locale", () => {
  expect(compareStrings("10", "2")).toBeLessThan(0);
  expect(compareStrings("Z", "a")).toBeLessThan(0);
  expect(compareStrings("\uE000", "\u{1F600}")).toBeGreaterThan(0);
  expect(compareStrings("same", "same")).toBe(0);
});
