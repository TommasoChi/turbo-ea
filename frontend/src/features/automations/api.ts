import { api, ApiError } from "@/api/client";
import type {
  AutomationJob,
  AutomationJobStarted,
  AutomationProblem,
  AutomationOverview,
  AutomationRule,
  AutomationRuleDraft,
  AutomationRun,
  AutomationSettings,
  AutomationVocabulary,
} from "@/types";

const BASE = "/automations";

const isProblem = (p: unknown): p is AutomationProblem =>
  !!p && typeof p === "object" && typeof (p as AutomationProblem).code === "string" && typeof (p as AutomationProblem).path === "string";

/**
 * The problems a refused request carries (`{"detail": {"problems": [...]}}`), or the single code of a
 * refusal that names no place (`{"detail": {"code": "..."}}`); none for any other failure.
 */
export function problemsOf(err: unknown): AutomationProblem[] {
  const detail = err instanceof ApiError ? (err.detail as { problems?: unknown; code?: unknown } | null) : null;
  if (Array.isArray(detail?.problems)) return detail.problems.filter(isProblem);
  return typeof detail?.code === "string" ? [{ code: detail.code, path: "", params: {} }] : [];
}

export const vocabularyPath = (type: string) => `${BASE}/vocabulary?type=${encodeURIComponent(type)}`;

export const rulesPath = `${BASE}/rules`;
export const listRules = () => api.get<AutomationRule[]>(rulesPath);
export const rulePath = (id: string) => `${BASE}/rules/${id}`;
export const getRule = (id: string) => api.get<AutomationRule>(rulePath(id));
export const createRule = (draft: AutomationRuleDraft) =>
  api.post<AutomationRule>(`${BASE}/rules`, draft);
export const updateRule = (id: string, draft: AutomationRuleDraft) =>
  api.put<AutomationRule>(rulePath(id), draft);
export const deleteRule = (id: string) => api.delete<void>(rulePath(id));
export const setEnabled = (id: string, enabled: boolean) =>
  api.post<AutomationRule>(`${BASE}/rules/${id}/enabled`, { enabled });
export const startTestRun = (id: string) => api.post<AutomationJobStarted>(`${BASE}/rules/${id}/test-run`);
/** `ruleId` goes with a draft that belongs to a saved rule, so the hidden card references in it still resolve. */
export const startDraftTestRun = (draft: AutomationRuleDraft, ruleId?: string) =>
  api.post<AutomationJobStarted>(`${BASE}/rules/test-run`, ruleId ? { ...draft, rule_id: ruleId } : draft);
export const startRun = (id: string, again = false) =>
  api.post<AutomationJobStarted>(`${BASE}/rules/${id}/run`, { again });
export const clearHolds = (id: string) => api.delete<{ cleared: number }>(`${BASE}/rules/${id}/holds`);
export const getJob = (id: string, signal?: AbortSignal) =>
  signal ? api.get<AutomationJob>(`${BASE}/jobs/${id}`, { signal }) : api.get<AutomationJob>(`${BASE}/jobs/${id}`);

export interface RunFilters {
  rule_id?: string;
  subject_id?: string;
  state?: string;
  limit?: number;
}
export function listRuns(filters: RunFilters = {}) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) if (v !== undefined) qs.set(k, String(v));
  const q = qs.toString();
  return api.get<AutomationRun[]>(`${BASE}/runs${q ? `?${q}` : ""}`);
}
export const getRun = (id: string) => api.get<AutomationRun>(`${BASE}/runs/${id}`);
/** How many runs the log asks for: the server's own default, newest first; it has no offset. */
export const RUNS_PAGE = 200;
/** The runs the log asks for, narrowed by the filters in the address. */
export const runsPath = (f: { rule?: string; state?: string; card?: string }) => {
  const qs = new URLSearchParams({ limit: String(RUNS_PAGE) });
  if (f.rule) qs.set("rule_id", f.rule);
  if (f.state) qs.set("state", f.state);
  if (f.card) qs.set("subject_id", f.card);
  return `${BASE}/runs?${qs}`;
};
export const batchPath = (id: string) => `/mutation-batches/${id}`;

export const getOverview = () => api.get<AutomationOverview>(`${BASE}/overview`);
export const getVocabulary = (type: string) => api.get<AutomationVocabulary>(vocabularyPath(type));
export const settingsPath = `${BASE}/settings`;
export const getSettings = () => api.get<AutomationSettings>(settingsPath);
export const saveSettings = (s: AutomationSettings) => api.put<AutomationSettings>(settingsPath, s);
