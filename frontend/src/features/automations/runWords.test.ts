import type { TFunction } from "i18next";
import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import type { AutomationRun } from "@/types";
import { fixtureLabels } from "./formEnvFixture";
import { runFixture } from "./jobFixtures";
import { outcomeWord, runSummary, triggerWord, unrecordedFailure } from "./runWords";

const t = i18n.getFixedT("en", ["automations", "common"]) as unknown as TFunction<["automations", "common"]>;

describe("run words", () => {
  it("words the triggers a run holds that the rule editor has no word for", () => {
    expect(triggerWord(t, "reconcile")).toBe("Nightly check");
    expect(triggerWord(t, "test_run")).toBe("Test run");
  });

  it("reads a trigger nobody knows as a neutral phrase", () => {
    expect(triggerWord(t, "card.sneezed")).toBe("When something happens");
  });

  it("reads a state nobody knows as an unknown result", () => {
    expect(outcomeWord(t, "exploded")).toBe("Unknown result");
    expect(outcomeWord(t, "failed")).toBe("Failed");
  });

  it("words a failure only when no action already says so", () => {
    const bare: AutomationRun = runFixture({ state: "failed", error: "not_found", summary: null });
    expect(unrecordedFailure(bare)).toMatchObject({ status: "failed", code: "not_found" });
    const recorded = runFixture({
      state: "failed",
      error: "not_found",
      summary: { actions: [{ kind: "set_field", status: "failed", code: "not_found", refs: [], params: {} }] },
    });
    expect(unrecordedFailure(recorded)).toBeNull();
    expect(unrecordedFailure(runFixture({ error: null }))).toBeNull();
  });
});

describe("a grouped notification row", () => {
  it("says who was told about how many cards", () => {
    const row = runFixture({
      trigger_kind: "summary",
      subject_id: null,
      summary: { code: "summary_sent", people: 3, cards: 12 },
    });
    expect(triggerWord(t, "summary")).toBe("Grouped notification");
    expect(runSummary(t, fixtureLabels(), (d) => d, row)).toBe("Summary sent to 3 people about 12 cards");
    const one = runFixture({ summary: { code: "summary_sent", people: 1, cards: 1 } });
    expect(runSummary(t, fixtureLabels(), (d) => d, one)).toBe("Summary sent to 1 person about 1 card");
  });
});
