/** Only the server-selected active role permits automatic assignment. */
export interface DefaultRoleCandidate {
  key: string;
  is_default: boolean;
  is_archived: boolean;
  is_automatic?: boolean;
}

export function defaultRoleKey(roles: readonly DefaultRoleCandidate[]): string | null {
  return roles.find((r) => r.is_automatic === true && !r.is_archived)?.key ?? null;
}
