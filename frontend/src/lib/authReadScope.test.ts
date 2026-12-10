import { describe, expect, it } from "vitest";
import type { User } from "@/types";
import { authReadScope } from "./authReadScope";

const user = { id: "reader", role: "admin", permissions: { "*": true } } as User;

describe("authReadScope", () => {
  it("has no authenticated scope when signed out", () => {
    expect(authReadScope(null)).toBeNull();
  });

  it.each([
    { id: "other" },
    { role: "viewer" },
    { impersonated_role: "viewer" },
    { permissions: { "reports.dependencies": true } },
    { type_permissions: { Application: { "inventory.view": false } } },
  ])("changes when authorization changes: %j", (patch) => {
    expect(authReadScope({ ...user, ...patch })).not.toBe(authReadScope(user));
  });

  it("keeps the scope across refreshed identities and display preferences", () => {
    expect(authReadScope({ ...user, locale: "it", display_name: "Changed" })).toBe(
      authReadScope(user),
    );
  });
});
