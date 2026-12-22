import { screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/useDateFormat", () => ({
  useDateFormat: () => ({ formatDate: (d: string) => d, formatDateTime: (d: string) => `at ${d}` }),
}));
import { renderWithProviders } from "@/test/render";
import type { AutomationActionOutcome } from "@/types";

import { CARD_ID, labelsFixture, runFixture } from "./jobFixtures";
import RunDetailDialog from "./RunDetailDialog";

const action = (over: Partial<AutomationActionOutcome>): AutomationActionOutcome => ({
  kind: "set_parent",
  status: "done",
  code: "parent_set",
  refs: [],
  params: {},
  ...over,
});

function renderDialog(run = runFixture(), onClose = vi.fn()) {
  return { onClose, ...renderWithProviders(<RunDetailDialog run={run} labels={labelsFixture} onClose={onClose} />) };
}

describe("RunDetailDialog", () => {
  it("words each action of the run and links the card the server returned", () => {
    renderDialog(
      runFixture({
        summary: {
          actions: [
            action({ refs: [{ id: "p1", name: "Portfolio", type: "Application" }] }),
            action({ kind: "archive_card", code: "card_archived" }),
          ],
        },
      }),
    );
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("link", { name: "Portfolio" })).toHaveAttribute("href", "/cards/p1");
    expect(within(dialog).getByText("Archive the card")).toBeInTheDocument();
  });

  it("uses the plain sentence for a card that was removed from the answer", () => {
    renderDialog(runFixture({ summary: { actions: [action({ refs: [] })] } }));
    expect(screen.getByText("Set the parent to a card you cannot see")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /cannot see/ })).not.toBeInTheDocument();
  });

  it("says why an action could not be done and what the run ended with, never a code", () => {
    renderDialog(
      runFixture({
        state: "failed",
        error: "not_found",
        summary: { actions: [action({ status: "failed", code: "not_found" })] },
      }),
    );
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getAllByText(/a card or person it needs no longer exists/)).not.toHaveLength(0);
    expect(within(dialog).getByText("Failed")).toBeInTheDocument();
    expect(dialog).not.toHaveTextContent("not_found");
  });

  it("shows the rule, the card, what started it and when, and says so when there was nothing to do", () => {
    renderDialog(runFixture({ trigger_kind: "run_now" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Owner check")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "CRM" })).toHaveAttribute("href", `/cards/${CARD_ID}`);
    expect(within(dialog).getByText("Run now")).toBeInTheDocument();
    expect(within(dialog).getByText("at 2026-12-01T10:00:00Z")).toBeInTheDocument();
    expect(within(dialog).getByText("This run recorded no action.")).toBeInTheDocument();
  });

  it("closes", async () => {
    const { user, onClose } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe("RunDetailDialog on a grouped notification", () => {
  it("says what was sent in place of the actions", () => {
    renderDialog(
      runFixture({ trigger_kind: "summary", subject_id: null, subject_name: null, summary: { code: "summary_sent", people: 2, cards: 5 } }),
    );
    expect(screen.getByText("Summary sent to 2 people about 5 cards")).toBeInTheDocument();
  });
});
