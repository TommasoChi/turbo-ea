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
