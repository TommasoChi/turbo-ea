import fs from "node:fs";
import path from "node:path";
import { beforeAll, expect } from "vitest";

import en from "@/i18n/locales/en/automations.json";
import { describeSourceScan, itSourceScan } from "@/test/sourceScan";
import { MAX_AFTER_DAYS, MAX_REMINDERS_CAP, MAX_SURVEY_FIELDS } from "./actionModel";
import { CARD_CODES, REFERENCE_CODES } from "./jobWords";

/** The backend's automations package, read as text: a code added there with no sentence here fails this file. */
// vitest runs from `frontend/`, beside `backend/`.
const BACKEND = path.resolve(process.cwd(), "../backend/app/services/automations");
const read = (name: string) => fs.readFileSync(path.join(BACKEND, name), "utf8");

const strings = (source: string, pattern: RegExp) => [...source.matchAll(pattern)].map((m) => m[1]);
const unique = (list: string[]) => [...new Set(list)].sort();

/** Failure codes read through the generic sentence on purpose: a bare validation answer; `http_<n>` is built, never written out. */
const GENERIC_FAILURES = ["invalid", "invalid_id"];

const table = en as Record<string, string>;
/** A sentence key without its plural suffix or its variant: `action.x_one` and `action.x_hidden` belong to code `x`. */
const codeOf = (key: string, prefix: string) =>
  key
    .slice(prefix.length)
    .replace(/_(one|other)$/, "")
    .replace(/_(hidden|ref)$/, "");
const has = (prefix: string, code: string) =>
  Object.keys(table).some((k) => k.startsWith(prefix) && codeOf(k, prefix) === code);

let SUCCESS: string[] = [];
let FAILURE: string[] = [];
let PROBLEMS: string[] = [];
let SENT: string[] = [];
let UNSENT: string[] = [];

describeSourceScan("backend codes and their English sentences", () => {
  beforeAll(() => {
    const actions = read("actions.py");
    SUCCESS = unique(strings(actions, /ActionResult\(\s*"[a-z_]+",\s*"([a-z_]+)"/g));
    FAILURE = unique(
      [
        ...strings(actions, /ActionError\(\s*"([a-z_]+)"/g),
        ...strings(read("gateway.py"), /Refused\(\s*"([a-z_]+)"/g),
        ...strings(read("webhook.py"), /WebhookError\(\s*"([a-z_]+)"/g),
        ...strings(read("engine.py"), /failed_action\(\s*\w+,\s*"([a-z_]+)"/g),
      ].filter((c) => !GENERIC_FAILURES.includes(c)),
    );
    const deliveries = ["survey_batch.py", "survey_reminders.py", "engine.py"].map(read).join("\n");
    SENT = unique(strings(deliveries, /Delivery\(\s*"[a-z_]+",\s*"done",\s*"([a-z_]+)"/g));
    UNSENT = unique(strings(deliveries, /Delivery\(\s*"[a-z_]+",\s*"failed",\s*"([a-z_]+)"/g));
    const block = /PROBLEM_CODES\s*=\s*frozenset\(\s*\{([\s\S]*?)\}\s*\)/.exec(read("model.py"));
    PROBLEMS = unique(strings(block?.[1] ?? "", /"([a-z_]+)"/g));
  });

  itSourceScan("finds the codes it checks, so a changed backend layout cannot empty the guard", () => {
    expect(SUCCESS.length).toBeGreaterThan(25);
    expect(FAILURE.length).toBeGreaterThan(15);
    expect(PROBLEMS.length).toBeGreaterThan(45);
    expect(FAILURE).toContain("webhook_redirected");
  });

  itSourceScan("holds the survey limits the server holds", () => {
    const model = read("model.py");
    const held = (pattern: RegExp) => Number(pattern.exec(model)?.[1]);
    expect(MAX_SURVEY_FIELDS).toBe(held(/^MAX_SURVEY_FIELDS = (\d+)/m));
    expect(MAX_AFTER_DAYS).toBe(held(/MAX_AFTER_DAYS = \d+, (\d+)/));
    expect(MAX_REMINDERS_CAP).toBe(held(/MAX_REMINDERS_CAP = \d+, (\d+)/));
  });

  itSourceScan("has a sentence for every code an action can succeed with", () => {
    expect(SUCCESS.filter((c) => !has("action.", c))).toEqual([]);
  });

  itSourceScan("has a sentence for every code an action can fail with", () => {
    expect(FAILURE.filter((c) => !has("failure.", c))).toEqual([]);
  });

  itSourceScan("has a sentence for every delivery a scan can make, sent or not", () => {
    expect(SENT.length).toBeGreaterThan(4);
    expect(UNSENT).toContain("unexpected_error");
    expect(SENT.filter((c) => !has("delivery.", c))).toEqual([]);
    expect(UNSENT.filter((c) => !has("failure.", c))).toEqual([]);
  });

  itSourceScan("has a sentence for every problem a rule can have", () => {
    expect(PROBLEMS.filter((c) => !table[`problems.${c}`])).toEqual([]);
  });

  itSourceScan("has no sentence for a code the backend no longer sends", () => {
    const stale = (prefix: string, codes: string[]) =>
      Object.keys(table)
        .filter((k) => k.startsWith(prefix))
        .map((k) => codeOf(k, prefix))
        .filter((c) => c !== "unknown" && !codes.includes(c));
    expect(stale("action.", SUCCESS)).toEqual([]);
    expect(stale("failure.", FAILURE)).toEqual([]);
    expect(Object.keys(table).filter((k) => k.startsWith("problems.") && k !== "problems.unknown" && !PROBLEMS.includes(k.slice(9)))).toEqual([]);
  });

  itSourceScan("has both sentences for a code worded one way with a card or reference and another without", () => {
    const missing = [
      ...CARD_CODES.flatMap((c) => [`action.${c}`, `action.${c}_hidden`]),
      ...REFERENCE_CODES.flatMap((c) => [`action.${c}`, `action.${c}_ref`]),
    ].filter((k) => !table[k]);
    expect(missing).toEqual([]);
  });
});
