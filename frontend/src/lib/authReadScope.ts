import type { User } from "@/types";

export function authReadScope(user: User | null): string | null {
  return user
    ? JSON.stringify([
        user.id,
        user.role,
        user.impersonated_role,
        user.permissions,
        user.type_permissions,
      ])
    : null;
}
