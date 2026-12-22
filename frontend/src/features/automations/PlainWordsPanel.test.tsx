import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AutomationProblem } from "@/types";
import PlainWordsPanel from "./PlainWordsPanel";

const problem = (code: string, path: string, params: Record<string, unknown> = {}): AutomationProblem => ({
  code,
  path,
  params,
});

const scrollIntoView = vi.fn();

function renderPanel(problems: AutomationProblem[], fieldNames?: Record<string, string>) {
  render(
    <>
      <PlainWordsPanel sentence="When a card is created, in every case, then stop here." problems={problems} fieldNames={fieldNames} />
      <div data-problem-path="name">
        <input aria-label="Rule name" />
      </div>
      <div data-problem-path="conditions.members[0]">
        <button type="button">row controls</button>
      </div>
      <div data-problem-path="actions" tabIndex={-1} data-testid="then" />
      <h1 data-problem-fallback tabIndex={-1}>
        Rule
      </h1>
    </>,
  );
}

// MUI's default `warning.dark`, as jsdom computes it.
const WARNING = "rgb(230, 81, 0)";

function expectIconOnlyWarning(text: HTMLElement, icon: HTMLElement) {
  for (let el: HTMLElement | null = text; el; el = el.parentElement) {
    expect(getComputedStyle(el).color).not.toBe(WARNING);
  }
  const painted = [];
  for (let el: HTMLElement | null = icon; el; el = el.parentElement) painted.push(getComputedStyle(el).color);
  expect(painted).toContain(WARNING);
}

describe("PlainWordsPanel", () => {
  beforeEach(() => {
    scrollIntoView.mockClear();
    Element.prototype.scrollIntoView = scrollIntoView;
  });

  it("names the field a problem is about by its label, or a plain word when it has none", () => {
    const wrong = problem("action_value_invalid", "actions[0].value", { field: "criticality" });
    renderPanel([wrong, problem("action_value_invalid", "actions[1].value", { field: "other" })], { "attributes.criticality": "Criticality" });
    expect(screen.getByText("The value set for Criticality must be a single value, not a list or a group.")).toBeInTheDocument();
    expect(screen.getByText("The value set for a field must be a single value, not a list or a group.")).toBeInTheDocument();
  });

  it("writes the reasons in the text colour and keeps the warning colour for the icon", () => {
    renderPanel([problem("name_required", "name")]);
    const icon = screen.getByText("warning");
    expectIconOnlyWarning(screen.getByText("1 thing to fix"), icon);
    expectIconOnlyWarning(screen.getByText("Give the rule a name."), icon);
  });

  it("shows the sentence", () => {
    renderPanel([]);
    expect(screen.getByText("When a card is created, in every case, then stop here.")).toBeInTheDocument();
  });

  it("says nothing is left to fix", () => {
    renderPanel([]);
    expect(screen.getByText("Nothing to fix so far.")).toBeInTheDocument();
  });

  it("lists a problem that belongs to no field as plain text, and keeps a problem with a field clickable", () => {
    renderPanel([problem("read_scope_restricted", ""), problem("name_required", "name")]);
    expect(screen.getByText(/Some cards are hidden from you/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Some cards are hidden from you/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Give the rule a name." })).toBeInTheDocument();
  });

  it("counts the things to fix and words each one", () => {
    renderPanel([problem("name_required", "name"), problem("too_many_actions", "actions", { max: 25 })]);
    expect(screen.getByText("2 things to fix")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Give the rule a name." })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "A rule has at most 25 actions." })).toBeInTheDocument();
  });

  it("uses the singular for one", () => {
    renderPanel([problem("name_required", "name")]);
    expect(screen.getByText("1 thing to fix")).toBeInTheDocument();
  });

  it("words a code it does not know as a neutral problem", () => {
    renderPanel([problem("from_a_newer_server", "name")]);
    expect(screen.getByRole("button", { name: "This rule has a problem." })).toBeInTheDocument();
  });

  it("scrolls to the field a problem names and focuses it", async () => {
    renderPanel([problem("name_required", "name")]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Give the rule a name." }));
    expect(screen.getByRole("textbox", { name: "Rule name" })).toHaveFocus();
    expect(scrollIntoView).toHaveBeenCalled();
  });

  it("falls back to the row around a field it cannot find", async () => {
    renderPanel([problem("condition_value_required", "conditions.members[0].value")]);
    await userEvent.setup().click(screen.getByRole("button", { name: "A condition needs a value." }));
    expect(screen.getByRole("button", { name: "row controls" })).toHaveFocus();
  });

  it.each([
    ["a path with a quote in it", 'na"me]'],
    ["a path no field answers to", "options.nothing"],
  ])("falls back to the page heading for %s", async (_label, path) => {
    renderPanel([problem("rule_not_object", path)]);
    await userEvent.setup().click(screen.getByRole("button", { name: "The rule is not written correctly." }));
    expect(screen.getByRole("heading", { name: "Rule" })).toHaveFocus();
  });

  it("hands the path to the page when it asks to take the click", async () => {
    const onFocusPath = vi.fn();
    render(<PlainWordsPanel sentence="s" problems={[problem("name_required", "name")]} onFocusPath={onFocusPath} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Give the rule a name." }));
    expect(onFocusPath).toHaveBeenCalledWith("name");
  });

  it("focuses a step itself when it holds no control", async () => {
    renderPanel([problem("actions_required", "actions")]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Add at least one action." }));
    expect(screen.getByTestId("then")).toHaveFocus();
  });
});
