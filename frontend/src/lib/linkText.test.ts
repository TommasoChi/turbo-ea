import { describe, expect, it } from "vitest";
import { looksLikeEmail, stripTrailingSlashes } from "./linkText";

describe("looksLikeEmail", () => {
  it.each([
    ["someone@example.org", true],
    ["a@b.co.uk", true],
    ["a@b..c", true],
    ["a@..c", true],
    ["a@b..", true],
    ["a@.com", false],
    ["a@b.", false],
    ["@example.org", false],
    ["a@b@c.org", false],
    ["a@b.c\n", false],
    ["a b@example.org", false],
    ["a@b\u00a0.c", false],
  ] as const)("checks %j", (address, expected) => {
    expect(looksLikeEmail(address)).toBe(expected);
  });
});

describe("stripTrailingSlashes", () => {
  it.each([
    ["", ""],
    ["///", ""],
    ["/ext/rules///", "/ext/rules"],
    ["https://service.test//v1", "https://service.test//v1"],
    ["/ext/rules/ ", "/ext/rules/ "],
  ])("trims only the final slash run in %j", (url, expected) => {
    expect(stripTrailingSlashes(url)).toBe(expected);
  });
});
