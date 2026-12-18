import { describe, expect, it } from "vitest";

import { defaultRoleKey } from "./defaultRole";

const role = (key: string, is_default = false, is_archived = false) => ({
  key,
  is_default,
  is_archived,
});

describe("defaultRoleKey", () => {
  it("returns the role flagged as default", () => {
    expect(defaultRoleKey([role("member"), role("architect", true), role("viewer")])).toBe(
      "architect",
    );
  });

  it("falls back to active viewer when no role is flagged", () => {
    expect(defaultRoleKey([role("admin"), role("viewer")])).toBe("viewer");
    expect(defaultRoleKey([])).toBeNull();
  });

  it("ignores an archived default role", () => {
    expect(defaultRoleKey([role("legacy", true, true), role("viewer")])).toBe("viewer");
    expect(defaultRoleKey([role("legacy", true, true), role("architect", true)])).toBe(
      "architect",
    );
  });

  it("uses viewer without relying on the label", () => {
    expect(defaultRoleKey([role("viewer", false, false), role("legacy", false, true)])).toBe(
      "viewer",
    );
  });
});

it("does not assign an archived viewer or an arbitrary active role", () => {
  expect(defaultRoleKey([role("viewer", false, true), role("member")])).toBeNull();
});

it("preserves a deliberate member default", () => {
  expect(defaultRoleKey([role("member", true), role("viewer")])).toBe("member");
});
