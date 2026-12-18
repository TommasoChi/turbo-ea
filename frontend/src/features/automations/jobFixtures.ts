import type { AutomationJob, AutomationScanResult } from "@/types";
import type { SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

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
