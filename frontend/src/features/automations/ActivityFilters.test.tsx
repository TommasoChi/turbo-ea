import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AutomationRule } from "@/types";
import ActivityFilters from "./ActivityFilters";

const RULES = [
  { id: "r1", name: "Owner check" },
  { id: "r2", name: "Stale cards" },
] as AutomationRule[];
const NONE = { rule: "", state: "", card: "" };

const renderFilters = (over: Partial<Parameters<typeof ActivityFilters>[0]> = {}) => {
  const onChange = vi.fn();
  render(<ActivityFilters values={NONE} rules={RULES} rulesFailed={false} cardName={undefined} onChange={onChange} {...over} />);
  return onChange;
};

describe("ActivityFilters", () => {
  it("shows no chip while no filter is on", () => {
    renderFilters();
    expect(screen.queryByText(/^(Rule|Outcome|Card): /)).not.toBeInTheDocument();
  });

  it("reports the rule picked", async () => {
    const onChange = renderFilters();
    await userEvent.click(screen.getByRole("combobox", { name: "Rule" }));
    await userEvent.click(within(screen.getByRole("listbox")).getByRole("option", { name: "Stale cards" }));
    expect(onChange).toHaveBeenCalledWith("rule", "r2");
  });

  it("reports the outcome picked", async () => {
    const onChange = renderFilters();
    await userEvent.click(screen.getByRole("combobox", { name: "Outcome" }));
    await userEvent.click(within(screen.getByRole("listbox")).getByRole("option", { name: "Failed" }));
    expect(onChange).toHaveBeenCalledWith("state", "failed");
  });

  it("names each filter in a chip that removes it", async () => {
    const onChange = renderFilters({ values: { rule: "r1", state: "done", card: "c1" }, cardName: "Billing" });
    expect(screen.getByText("Rule: Owner check")).toBeInTheDocument();
    expect(screen.getByText("Outcome: Done")).toBeInTheDocument();
    const chip = screen.getByText("Card: Billing").closest(".MuiChip-root") as HTMLElement;
    await userEvent.click(chip.querySelector(".MuiChip-deleteIcon") as Element);
    expect(onChange).toHaveBeenCalledWith("card", "");
  });

  it("says a rule is gone only once the rules are known, and never invents a card name", () => {
    renderFilters({ values: { rule: "gone", state: "", card: "c1" } });
    expect(screen.getByText("Rule: a rule that no longer exists")).toBeInTheDocument();
    expect(screen.getByText("Card: the chosen card")).toBeInTheDocument();
  });

  it("says the chosen rule, not that it is gone, while the rules load", () => {
    renderFilters({ values: { rule: "r1", state: "", card: "" }, rules: undefined });
    expect(screen.getByText("Rule: the chosen rule")).toBeInTheDocument();
  });

  it("disables the rule picker and says why when the rules failed to load", () => {
    renderFilters({ rulesFailed: true, rules: undefined });
    expect(screen.getByRole("alert")).toHaveTextContent("The rules could not be loaded.");
    expect(screen.getByRole("combobox", { name: "Rule" })).toHaveAttribute("aria-disabled", "true");
  });
});
