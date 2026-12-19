import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "@/test/render";
import type { AutomationActionOutcome } from "@/types";
import ActionLine, { CardLink } from "./ActionLine";
import { labelsFixture } from "./jobFixtures";

const action = (over: Partial<AutomationActionOutcome>): AutomationActionOutcome => ({
  kind: "set_parent",
  status: "would",
  code: "parent_set",
  refs: [],
  params: {},
  ...over,
});

describe("ActionLine", () => {
  it("links the card its sentence names", () => {
    renderWithProviders(<ActionLine labels={labelsFixture} action={action({ refs: [{ id: "c1", name: "Billing" }] })} />);
    expect(screen.getByRole("link", { name: "Billing" })).toHaveAttribute("href", "/cards/c1");
    expect(screen.getByText(/Set the parent to/)).toBeInTheDocument();
  });

  it("uses the sentence that names no card when the reader cannot see it", () => {
    renderWithProviders(<ActionLine labels={labelsFixture} action={action({})} />);
    expect(screen.getByText("Set the parent to a card you cannot see")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("words a failure with its reason, in the error colour", () => {
    renderWithProviders(<ActionLine labels={labelsFixture} action={action({ status: "failed", code: "nonsense" })} />);
    const line = screen.getByText("Could not do it: the action was refused");
    expect(line).toHaveClass("MuiTypography-root");
    expect(line).toHaveStyle({ color: "rgb(211, 47, 47)" });
  });

  it("reads a code it has no sentence for as a neutral phrase", () => {
    renderWithProviders(<ActionLine labels={labelsFixture} action={action({ code: "nonsense" })} />);
    expect(screen.getByText("Act on the card")).toBeInTheDocument();
  });
});

describe("CardLink", () => {
  it("is plain text for a card with no id", () => {
    renderWithProviders(<CardLink id={null} name="New card" />);
    expect(screen.getByText("New card")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
