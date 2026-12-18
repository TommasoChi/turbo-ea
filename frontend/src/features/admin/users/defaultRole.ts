/** Active configured default, then the active system Viewer; null requires an explicit choice. */
export interface DefaultRoleCandidate {
  key: string;
  is_default: boolean;
  is_archived: boolean;
}

export function defaultRoleKey(roles: readonly DefaultRoleCandidate[]): string | null {
  return roles.find((r) => r.is_default && !r.is_archived)?.key
    ?? roles.find((r) => r.key === "viewer" && !r.is_archived)?.key
    ?? null;
}
