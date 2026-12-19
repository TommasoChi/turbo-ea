import { describe, expect, it } from "vitest";

import { defaultRoleKey } from "./defaultRole";

const role = (key: string, is_default = false, is_archived = false, is_automatic?: boolean) => ({
  key,
  is_default,
  is_archived,
  is_automatic,
});

describe("defaultRoleKey", () => {
  it("uses the server marker independently of the configured default and role key", () => {
    expect(defaultRoleKey([role("member", true), role("architect", false, false, true), role("viewer")])).toBe(
      "architect",
    );
  });

  it("does not guess from a default or viewer when the server marker is missing", () => {
    expect(defaultRoleKey([role("member", true), role("viewer")])).toBeNull();
  });

  it("does not choose a role the server explicitly marked unavailable for automatic assignment", () => {
    expect(defaultRoleKey([role("member", true, false, false), role("viewer", false, false, false)])).toBeNull();
  });

  it("ignores an archived automatic role", () => {
    expect(defaultRoleKey([role("legacy", true, true, true), role("viewer")])).toBeNull();
  });

  it("chooses an active automatic role after an archived automatic role", () => {
    expect(defaultRoleKey([role("legacy", true, true, true), role("reader", false, false, true)])).toBe("reader");
  });

  it("returns no assignment when no roles are available", () => {
    expect(defaultRoleKey([])).toBeNull();
  });
});
