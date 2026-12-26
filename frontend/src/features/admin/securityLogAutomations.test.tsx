/**
 * The Security & admin log says which PART of an Automations rule changed
 * (its trigger, a condition's field, an action, the order of the actions, an
 * option), never what the parameters hold. One sentence per kind, worded from
 * the few arguments the backend sends; the words of codes are the rule
 * editor's own (`automations` namespace).
 */
import fs from "node:fs";
import path from "node:path";

import { renderHook } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";

import i18n from "@/i18n";
import automations from "@/i18n/locales/en/automations.json";
import en from "@/i18n/locales/en/admin.json";
import { describeSourceScan, itSourceScan } from "@/test/sourceScan";

vi.mock("@/hooks/useDateFormat", async () => {
  const actual = await vi.importActual<typeof import("@/hooks/useDateFormat")>("@/hooks/useDateFormat");
  return {
    ...actual,
    useDateFormat: () => ({
      dateFormat: "YYYY-MM-DD",
      loading: false,
      formatDate: (d?: string | null) => (d ? `D[${d}]` : ""),
      formatDateTime: (d?: string | null) => (d ? `DT[${d}]` : ""),
      invalidate: vi.fn(),
      example: "",
    }),
  };
});

import { humanise, type ChangeItem } from "./securityLogDetails";
import { actionLabelKey } from "./SecurityLogTypes";
import { useItemSentence, useValueFormatter } from "./SecurityLogEntryDrawer";

const labels = en as Record<string, string>;
const editor = automations as Record<string, string>;
const t = (key: string) => i18n.t(`admin:${key}`, { lng: "en" }) as string;
const YES = i18n.t("common:labels.yes", { lng: "en" }) as string;
const NO = i18n.t("common:labels.no", { lng: "en" }) as string;

function sentence(item: ChangeItem): string {
  const { result } = renderHook(() => useItemSentence(useValueFormatter({}, "automation")));
  return result.current(item);
}

describe("Automations sentences in the Security & admin log", () => {
  it("words a trigger that changed kind", () => {
    expect(
      sentence({ kind: "automation.trigger_changed", old_kind: "card.created", new_kind: "schedule" }),
    ).toBe("Changed the trigger from “When created” to “On a schedule”");
  });

  it("words a trigger whose kind stayed and whose settings changed", () => {
    expect(
      sentence({ kind: "automation.trigger_changed", old_kind: "schedule", new_kind: "schedule" }),
    ).toBe("Changed the settings of the trigger “On a schedule”");
    expect(
      sentence({
        kind: "automation.trigger_changed",
        old_kind: "relation.created",
        new_kind: "relation.created",
      }),
    ).toBe("Changed the settings of the trigger “When a relation is added”");
  });

  it("words an added, a removed and a changed condition by the field it is about", () => {
    expect(sentence({ kind: "automation.condition_added", field: "Business criticality" })).toBe(
      "Added a condition on “Business criticality”",
    );
    expect(sentence({ kind: "automation.condition_removed", field: "Cost centre" })).toBe(
      "Removed the condition on “Cost centre”",
    );
    expect(sentence({ kind: "automation.condition_changed", field: "Runs on" })).toBe(
      "Changed the condition on “Runs on”",
    );
  });

  it("shows a field label exactly as given, whatever characters it holds", () => {
    const label = "R&D <b>cost</b> {{x}} {{label}} {{field}} $t(common:labels.yes) $& \"q\" it's $1";
    expect(sentence({ kind: "automation.condition_added", field: label })).toBe(
      `Added a condition on “${label}”`,
    );
  });

  it("words the path of a built-in field", () => {
    expect(sentence({ kind: "automation.condition_added", field_code: "lifecycle.phase" })).toBe(
      "Added a condition on the lifecycle phase",
    );
    expect(sentence({ kind: "automation.condition_removed", field_code: "parent_id" })).toBe(
      "Removed the condition on the parent",
    );
    expect(sentence({ kind: "automation.condition_changed", field_code: "eol.status" })).toBe(
      "Changed the condition on the end-of-life status",
    );
    expect(sentence({ kind: "automation.condition_added", field_code: "lifecycle.phaseOut" })).toBe(
      "Added a condition on the Phase Out date",
    );
    expect(sentence({ kind: "automation.condition_added", field_code: "change.name" })).toBe(
      "Added a condition on the change of the name",
    );
  });

  it("words an action by its kind", () => {
    expect(sentence({ kind: "automation.action_added", action: "set_field" })).toBe(
      "Added the action “Set a field”",
    );
    expect(sentence({ kind: "automation.action_removed", action: "create_risk" })).toBe(
      "Removed the action “Raise a risk”",
    );
    expect(sentence({ kind: "automation.action_changed", action: "stop" })).toBe(
      "Changed the action “Stop”",
    );
  });

  it("says the actions were reordered, with no list", () => {
    expect(sentence({ kind: "automation.actions_reordered" })).toBe("Reordered the actions");
  });

  it("words an option change with the editor's name for the option", () => {
    expect(
      sentence({ kind: "automation.option_changed", option: "once_per_subject", old: true, new: false }),
    ).toBe(`Changed the option “Act once per card” from ${YES} to ${NO}`);
    expect(
      sentence({ kind: "automation.option_changed", option: "reconcile", old: false, new: true }),
    ).toBe(`Changed the option “Check again every night” from ${NO} to ${YES}`);
  });

  it("words a trigger with only one side known, or neither", () => {
    expect(sentence({ kind: "automation.trigger_changed", old_kind: "card.created" })).toBe(
      "Changed the trigger from “When created”",
    );
    expect(sentence({ kind: "automation.trigger_changed", new_kind: "schedule" })).toBe(
      "Changed the trigger to “On a schedule”",
    );
    expect(sentence({ kind: "automation.trigger_changed" })).toBe("Changed the trigger");
  });

  it("words an action and a condition that carry no code", () => {
    expect(sentence({ kind: "automation.action_added" })).toBe("Added an action");
    expect(sentence({ kind: "automation.action_removed" })).toBe("Removed an action");
    expect(sentence({ kind: "automation.action_changed" })).toBe("Changed an action");
    expect(sentence({ kind: "automation.condition_added" })).toBe("Added a condition on a field");
    expect(sentence({ kind: "automation.condition_removed" })).toBe("Removed the condition on a field");
    expect(sentence({ kind: "automation.condition_changed" })).toBe("Changed the condition on a field");
  });

  it("words an option change that carries no option", () => {
    expect(sentence({ kind: "automation.option_changed" })).toBe("Changed an option");
    expect(sentence({ kind: "automation.option_changed", option: ["x"], old: true, new: false })).toBe(
      "Changed an option",
    );
  });

  it("reads an unknown code as something readable, never a raw code", () => {
    expect(sentence({ kind: "automation.action_added", action: "frobnicate_all" })).toBe(
      "Added the action “Other action”",
    );
    expect(sentence({ kind: "automation.condition_added", field_code: "something.new" })).toBe(
      "Added a condition on a field",
    );
    expect(
      sentence({ kind: "automation.trigger_changed", old_kind: "card.created", new_kind: "card.vanished" }),
    ).toBe("Changed the trigger from “When created” to “When something happens”");
    expect(sentence({ kind: "automation.option_changed", option: "new_flag", old: true, new: false })).toBe(
      `Changed the option “New flag” from ${YES} to ${NO}`,
    );
  });

  it("never throws or prints undefined for an item with no arguments or odd ones", () => {
    const items: ChangeItem[] = [
      { kind: "automation.trigger_changed" },
      { kind: "automation.condition_added" },
      { kind: "automation.condition_removed", field: 7, field_code: ["x"] },
      { kind: "automation.condition_changed", field: { a: 1 } },
      { kind: "automation.action_added" },
      { kind: "automation.action_removed", action: 5 },
      { kind: "automation.action_changed", action: { a: 1 } },
      { kind: "automation.actions_reordered" },
      { kind: "automation.option_changed" },
      { kind: "automation.option_changed", option: ["x"], old: "yes", new: null },
      { kind: "automation.something_new" },
    ];
    for (const item of items) {
      const text = sentence(item);
      expect(text.length, item.kind).toBeGreaterThan(0);
      expect(text, item.kind).not.toMatch(/undefined|null|\[object|\{\{|securityLog\.|automations:|“—”/);
    }
  });

  it("leaves the arguments of another feature's item exactly as they were", () => {
    expect(sentence({ kind: "image.replaced", image: "on" })).toBe("on replaced");
    expect(sentence({ kind: "image.replaced", image: "is_not" })).toBe("is_not replaced");
  });
});

describe("Automations labels in the Security & admin log", () => {
  it("names every key an Automations entry changes or carries", () => {
    const fields: Record<string, string> = {
      name: "Name",
      description: "Description",
      card_type: "Card type",
      fallback_user: "Fallback person",
      max_cards_per_scan: "Most cards a scan reads",
      notify_window_minutes: "Minutes notifications are grouped for",
      template: "Template",
      cards: "Cards",
      again: "Include cards it already acted on",
      webhook_allow_hosts: "Allowed webhook hosts",
    };
    for (const [key, label] of Object.entries(fields)) {
      expect(t(`securityLog.fields.${key}`), key).toBe(label);
    }
    expect(t("securityLog.targetTypes.automation")).toBe("Automation rule");
    expect(t("securityLog.targetTypes.automation_webhook_secret")).toBe("Webhook signing secret");
  });

  it("labels every action the Automations routes record", () => {
    const names: Record<string, string> = {
      created: "Automation rule created",
      updated: "Automation rule updated",
      enabled: "Automation rule turned on",
      disabled: "Automation rule paused",
      deleted: "Automation rule deleted",
      holds_cleared: "Automation rule allowed to act again",
      run_started: "Automation rule run started",
      settings_changed: "Automations settings changed",
      webhook_secret_added: "Webhook signing secret added",
      webhook_secret_replaced: "Webhook signing secret replaced",
      webhook_secret_deleted: "Webhook signing secret deleted",
    };
    for (const [verb, label] of Object.entries(names)) {
      expect(t(actionLabelKey(`admin.automation.${verb}`)), verb).toBe(label);
    }
  });

  it("keeps no word of its own for a code the editor already names", () => {
    expect(Object.keys(labels).filter((k) => k.startsWith("securityLog.automation."))).toEqual([
      "securityLog.automation.label",
    ]);
  });
});

/** The backend's rule model, read as text, like the other guards over `backend/app/services/automations`. */
// vitest runs from `frontend/`, beside `backend/`.
const BACKEND = path.resolve(process.cwd(), "../backend/app");
const read = (file: string) => fs.readFileSync(path.join(BACKEND, file), "utf8").replace(/\r\n/g, "\n");
const strings = (source: string) => [...source.matchAll(/"([A-Za-z_.]+)"/g)].map((m) => m[1]);
/** The text between an assignment at the start of a line and the line that closes it. */
const block = (source: string, name: string, close: string) => {
  const start = source.search(new RegExp(`^${name}\\b[^\\n]*=`, "m"));
  expect(start, `${name} is declared`).toBeGreaterThan(-1);
  return source.slice(start, source.indexOf(close, start));
};

let ACTIONS: string[] = [];
let TRIGGERS: string[] = [];
let FIELDS: string[] = [];
let OPTIONS: string[] = [];
let SOURCES: string[] = [];
let UNRELEASED: string[] = [];

describeSourceScan("every code the backend can send has an English word", () => {
  beforeAll(() => {
    const model = read("services/automations/model.py");
    // The log passes on what `audit_codes()` spreads: follow it, so a new source has to be worded here on purpose.
    const start = model.indexOf("def audit_codes");
    expect(start, "audit_codes is declared").toBeGreaterThan(-1);
    const body = model.slice(start, model.indexOf("\ndef ", start + 1));
    SOURCES = [...body.matchAll(/\*(?:\(.*?\bin\s+)?([A-Z][A-Z_]+)/g)].map((m) => m[1]).sort();
    const released = /^RELEASED_TRIGGERS\s*=\s*frozenset\(TRIGGER_KINDS\)\s*-\s*\{([^}]*)\}/m.exec(model);
    expect(released, "RELEASED_TRIGGERS is TRIGGER_KINDS minus a literal set").not.toBeNull();
    UNRELEASED = strings(released?.[1] ?? "");
    ACTIONS = [...block(model, "ACTION_KINDS", "\n}").matchAll(/^ {4}"([a-z_]+)":/gm)].map((m) => m[1]);
    TRIGGERS = strings(block(model, "TRIGGER_KINDS", "\n)")).filter((k) => !UNRELEASED.includes(k));
    const phases = strings(block(model, "LIFECYCLE_PHASES", "\n"));
    const card = [...block(model, "CARD_FIELDS", "\n}").matchAll(/^ {4}"([a-z_.]+)":/gm)].map((m) => m[1]);
    const eol = [...block(model, "EOL_FIELDS", "\n}").matchAll(/^ {4}"([a-z_]+)":/gm)].map((m) => `eol.${m[1]}`);
    const survey = [...block(model, "SURVEY_FIELDS", "\n}").matchAll(/^ {4}"([a-z_]+)":/gm)].map((m) => m[1]);
    FIELDS = [...card, ...survey, ...phases.map((p) => `lifecycle.${p}`), ...eol];
    OPTIONS = strings(block(read("services/audit_changes.py"), "_RULE_OPTIONS", "\n\n"));
  });

  itSourceScan("finds the codes it checks, so a changed backend layout cannot empty the guard", () => {
    expect(ACTIONS.length).toBeGreaterThanOrEqual(18);
    expect(TRIGGERS).toContain("schedule");
    expect(UNRELEASED.length).toBeGreaterThan(0);
    expect(SOURCES).toEqual(["ACTION_KINDS", "CARD_FIELDS", "EOL_FIELDS", "LIFECYCLE_PHASES", "RELEASED_TRIGGERS", "SURVEY_FIELDS"]);
    expect(FIELDS).toContain("lifecycle.phase");
    expect(FIELDS).toContain("lifecycle.endOfLife");
    expect(FIELDS).toContain("eol.status");
    expect(OPTIONS.sort()).toEqual(["once_per_subject", "reconcile"]);
  });

  itSourceScan("has a word for every action kind and trigger kind", () => {
    expect(ACTIONS.filter((c) => !editor[`act.${c}`])).toEqual([]);
    expect(TRIGGERS.filter((c) => !editor[`trigger.${c.replace(/\./g, "_")}`])).toEqual([]);
  });

  itSourceScan("has a word for every built-in field path", () => {
    const missing = FIELDS.filter((p) => {
      if (/^lifecycle\.(plan|phaseIn|active|phaseOut|endOfLife)$/.test(p)) {
        return !editor["field.lifecycle_date"] || !i18n.exists(`common:lifecycle.${p.slice(10)}`);
      }
      return !editor[`field.${p.replace(/\./g, "_")}`];
    });
    expect(missing).toEqual([]);
  });

  itSourceScan("words every option of a rule with the editor's name for it", () => {
    const names = Object.values(editor);
    const unworded = OPTIONS.filter((o) => {
      const text = sentence({ kind: "automation.option_changed", option: o, old: true, new: false });
      return text.includes(humanise(o)) || !names.some((name) => text.includes(`“${name}”`));
    });
    expect(unworded).toEqual([]);
  });
});

describe("survey condition fields", () => {
  it("have words in the log", async () => {
    const { default: i18n } = await import("@/i18n");
    const { automationSentence } = await import("./securityLogAutomation");
    const t = i18n.getFixedT("en", ["admin", "automations", "common"]) as never;
    expect(automationSentence({ kind: "automation.condition_added", field_code: "sent_days_ago" }, t)).toContain("the days since it was sent");
  });
});
