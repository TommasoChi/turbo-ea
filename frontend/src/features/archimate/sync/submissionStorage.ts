import type { User } from "@/types";
export const ARCHIMATE_SUBMISSION_PREFIX = "archimate-sync-pending:";
export const archimateSubmissionKey = (identity: string, diagramId: string) =>
  `${ARCHIMATE_SUBMISSION_PREFIX}${encodeURIComponent(JSON.stringify([identity, diagramId]))}`;

export function clearArchimateSubmissions() {
  try {
    const keys = Array.from({ length: sessionStorage.length }, (_, index) =>
      sessionStorage.key(index),
    );
    for (const key of keys)
      if (key?.startsWith(ARCHIMATE_SUBMISSION_PREFIX)) sessionStorage.removeItem(key);
  } catch {
    return;
  }
}

const AUTH_CONTEXT_KEY = "archimate-sync-auth-context";
export function reconcileArchimateSession(user: User | null) {
  try {
    const previous = sessionStorage.getItem(AUTH_CONTEXT_KEY);
    const next = user ? JSON.stringify([user.id, user.role, user.impersonated_role, user.permissions, user.type_permissions]) : null;
    if (!user || (previous !== null && previous !== next)) clearArchimateSubmissions();
    if (next === null) sessionStorage.removeItem(AUTH_CONTEXT_KEY);
    else sessionStorage.setItem(AUTH_CONTEXT_KEY, next);
  } catch { clearArchimateSubmissions(); }
}
