import { createInstance } from "i18next";
import { describe, expect, it } from "vitest";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationActionOutcome } from "@/types";
import { actionPlainText, actionSentence, countsSentence, failureText } from "./jobWords";
import { labelsFixture, resultFixture } from "./jobFixtures";

const i18n = createInstance();
i18n.init({ lng: "en", resources: { en: { automations: en } }, ns: ["automations"], defaultNS: "automations", interpolation: { escapeValue: false } });
const t = i18n.getFixedT("en", "automations") as never;

const outcome = (over: Partial<AutomationActionOutcome>): AutomationActionOutcome => ({
  kind: "set_parent",
  status: "done",
  code: "parent_set",
  refs: [],
  params: {},
  ...over,
});
const fmt = (iso: string) => `on ${iso}`;

describe("countsSentence", () => {
  const counted = (counters: Record<string, number>) => resultFixture({ counters });

  it("words a test run in the conditional and a real run in the past", () => {
    expect(countsSentence(t, counted({ cards_updated: 3 }), "test")).toBe("It would update 3 cards.");
    expect(countsSentence(t, counted({ cards_updated: 1 }), "run")).toBe("It updated 1 card.");
  });

  it("joins two and three counters with the sentence's own joiners, in counter order", () => {
    expect(countsSentence(t, counted({ risks_created: 2, cards_updated: 3 }), "test")).toBe("It would update 3 cards and raise 2 risks.");
    expect(countsSentence(t, counted({ risks_created: 2, cards_updated: 3, cards_created: 1 }), "test")).toBe(
      "It would update 3 cards, create 1 card and raise 2 risks.",
    );
  });

  it("says nothing changed when every counter is zero or missing", () => {
    expect(countsSentence(t, counted({ cards_updated: 0 }), "test")).toBe("No card would change.");
    expect(countsSentence(t, counted({}), "run")).toBe("No card was changed.");
  });
});

describe("actionSentence", () => {
  it("keeps the card slot when a card is named and uses the hidden variant when none is", () => {
    const named = actionSentence(t, labelsFixture, fmt, outcome({ refs: [{ id: "c1", name: "Billing" }] }));
    expect(named.key).toBe("action.parent_set");
    expect(named.card).toEqual({ id: "c1", name: "Billing" });
    expect(actionSentence(t, labelsFixture, fmt, outcome({})).key).toBe("action.parent_set_hidden");
  });

  it("uses the reference variant of a risk sentence only when the result carries a reference", () => {
    expect(actionSentence(t, labelsFixture, fmt, outcome({ code: "risk_raised", params: { reference: "R-1" } })).key).toBe("action.risk_raised_ref");
    expect(actionSentence(t, labelsFixture, fmt, outcome({ code: "risk_raised" })).key).toBe("action.risk_raised");
  });

  it("names a field from the labels, and falls back to a neutral word for one it cannot name", () => {
    const known = actionSentence(t, labelsFixture, fmt, outcome({ params: { field: "criticality" } }));
    expect(known.values.field).toBe("Criticality");
    expect(actionSentence(t, labelsFixture, fmt, outcome({ params: { field: "gone" } })).values.field).not.toBe("Criticality");
  });

  it("formats a date param with the caller's formatter", () => {
    expect(actionSentence(t, labelsFixture, fmt, outcome({ params: { date: "2027-01-01" } })).values.date).toBe("on 2027-01-01");
  });
});

describe("failureText and actionPlainText", () => {
  it("gives the reason an action was refused, and a neutral one for a code it has no words for", () => {
    expect(failureText(t, labelsFixture, outcome({ status: "failed", code: "nonsense" }))).toBe("Could not do it: the action was refused");
  });

  it("words a failed action as its failure", () => {
    expect(actionPlainText(t, labelsFixture, fmt, outcome({ status: "failed", code: "nonsense" }))).toMatch(/^Could not do it/);
  });

  it("names the card in a plain line, never links it, and says nothing for a hidden one", () => {
    expect(actionPlainText(t, labelsFixture, fmt, outcome({ refs: [{ id: "c1", name: "Billing" }] }))).toBe("Set the parent to Billing");
    expect(actionPlainText(t, labelsFixture, fmt, outcome({}))).toBe("Set the parent to a card you cannot see");
  });

  it("reads an unknown code as a neutral phrase", () => {
    expect(actionPlainText(t, labelsFixture, fmt, outcome({ code: "nonsense" }))).toBe("Act on the card");
  });
});

describe("notifications in a result", () => {
  const t = i18n.getFixedT("en", ["automations", "common"]) as unknown as Parameters<typeof countsSentence>[0];

  const counted = (counters: Record<string, number>) => resultFixture({ counters });

  it("words the people notified, in the tense of the run", () => {
    const result = counted({ notified: 3 });
    expect(countsSentence(t, result, "test")).toBe("It would notify 3 people.");
    expect(countsSentence(t, result, "run")).toBe("It notified 3 people.");
  });

  it("says nothing changed when nobody was notified, and words no held notices", () => {
    expect(countsSentence(t, counted({ notified: 0, queued: 3 }), "test")).toBe("No card would change.");
    expect(countsSentence(t, counted({ queued: 3 }), "run")).toBe("No card was changed.");
  });

  it("words a notice without claiming it is held back", () => {
    const line = (count: number) =>
      actionPlainText(t as never, labelsFixture, fmt, outcome({ code: "notice_queued", params: { count } }));
    expect(line(1)).toBe("Include in a notification for 1 person");
    expect(line(2)).toBe("Include in a notification for 2 people");
  });
});
