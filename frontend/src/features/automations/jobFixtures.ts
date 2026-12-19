import type { AutomationJob, AutomationJobStarted, AutomationRun, AutomationScanResult } from "@/types";
import type { SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

/** The 202 that starts a job: its id and kind, nothing more. */
export const startedFixture = (over: Partial<AutomationJobStarted> = {}): AutomationJobStarted => ({
  job_id: "j1",
  rule_id: "r1",
  kind: "simulate",
  state: "running",
  ...over,
});

/** A job as the server answers it, for the tests of the dialogs that follow one. */
export const jobFixture = (over: Partial<AutomationJob> = {}): AutomationJob => ({
  job_id: "j1",
  rule_id: "r1",
  kind: "simulate",
  state: "running",
  progress: {},
  result: null,
  error: null,
  started_at: null,
  finished_at: null,
  ...over,
});

export const resultFixture = (over: Partial<AutomationScanResult> = {}): AutomationScanResult => ({
  scanned: 40,
  matched: 5,
  fired: 5,
  failed: 0,
  counters: {},
  reports: [],
  note: null,
  truncated: false,
  ...over,
});

/** Real-looking ids: the Activity filters accept only UUIDs, as the server does. */
export const RULE_ID = "11111111-1111-4111-8111-111111111111";
export const CARD_ID = "33333333-3333-4333-8333-333333333333";

/** A run as `GET /automations/runs` answers it, for the Activity tests. */
export const runFixture = (over: Partial<AutomationRun> = {}): AutomationRun => ({
  id: "run1",
  rule_id: RULE_ID,
  rule_name: "Owner check",
  subject_id: CARD_ID,
  subject_type: "Application",
  subject_name: "CRM",
  trigger_kind: "card.updated",
  state: "done",
  batch_id: null,
  execution_id: "e1",
  summary: { actions: [], counters: {} },
  error: null,
  started_at: "2026-12-01T10:00:00Z",
  finished_at: "2026-12-01T10:00:01Z",
  ...over,
});

/** The names a sentence needs, without the metamodel behind them. */
export const labelsFixture: SummaryLabels = {
  t: (key) => key,
  vocabulary: vocabularyFixture,
  typeNames: {},
  fieldNames: { "attributes.criticality": "Criticality" },
  optionNames: {},
  roleNames: { owner: "Owner" },
  relationNames: { uses: "uses" },
  tagNames: {},
  userNames: {},
  cardNames: {},
  subtypeNames: {},
};
