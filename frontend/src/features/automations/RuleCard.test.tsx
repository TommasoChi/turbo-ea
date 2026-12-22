import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/useDateFormat", () => ({ useDateFormat: () => ({ formatDateTime: (d: string) => `at ${d}` }) }));

import type { AutomationRule } from "@/types";
import RuleCard from "./RuleCard";

const rule = (over: Partial<AutomationRule> = {}): AutomationRule => ({
  id: "r1",
  name: "Owner check",
  description: "",
  subject_type: "Application",
  trigger: { kind: "card.updated" },
  conditions: { mode: "all", members: [] },
  actions: [{ kind: "stop" }],
  options: { once_per_subject: true, reconcile: false },
  enabled: true,
  template_key: null,
  last_run_at: null,
  last_outcome: null,
  problems: [],
  warnings: [],
  created_at: "",
  updated_at: "",
  ...over,
});

function setup(r: AutomationRule, canManage = true) {
  const onToggle = vi.fn();
  const onAction = vi.fn();
  render(
    <MemoryRouter>
      <RuleCard
        rule={r}
        sentence="When X, then Y."
        typeLabel="Application"
        busy={false}
        canManage={canManage}
        onToggle={onToggle}
        onAction={onAction}
      />
    </MemoryRouter>,
  );
  return { onToggle, onAction, user: userEvent.setup() };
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

describe("RuleCard", () => {
  it("writes the reason in the text colour and keeps the warning colour for the icon", () => {
    setup(rule({ problems: [{ code: "name_required", path: "name", params: {} }] }));
    expectIconOnlyWarning(screen.getByText(/^Needs attention/), screen.getByText("warning"));
  });

  it("shows the sentence, the trigger and card type chips and that it never ran", () => {
    setup(rule());
    expect(screen.getByText("When X, then Y.")).toBeInTheDocument();
    expect(screen.getByText("When updated")).toBeInTheDocument();
    expect(screen.getByText("Application")).toBeInTheDocument();
    expect(screen.getByText("Never run")).toBeInTheDocument();
  });

  it("lists three action chips and counts the rest", () => {
    setup(rule({ actions: ["stop", "archive_card", "create_risk", "create_todo", "set_name"].map((kind) => ({ kind })) }));
    expect(screen.getByText("Stop")).toBeInTheDocument();
    expect(screen.getByText("Raise a risk")).toBeInTheDocument();
    expect(screen.queryByText("Create a to-do")).not.toBeInTheDocument();
    expect(screen.getByText("+2 more")).toBeInTheDocument();
  });

  it("names an action it has no label for with a generic one, never its kind", () => {
    setup(rule({ actions: [{ kind: "send_pigeon" }] }));
    expect(screen.getByText("Other action")).toBeInTheDocument();
    expect(screen.queryByText("send_pigeon")).not.toBeInTheDocument();
  });

  it("shows the last run with its outcome", () => {
    setup(rule({ last_run_at: "2026-01-02", last_outcome: "done" }));
    expect(screen.getByText("Last run at 2026-01-02 · Done")).toBeInTheDocument();
  });

  it("opens the rule through a real link, and still closes the menu when it is followed", async () => {
    const { user, onAction } = setup(rule());
    await user.click(screen.getByRole("button", { name: "More actions" }));
    const open = within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Open" });
    expect(open).toHaveAttribute("href", "/admin/automations/rules/r1");
    expect(onAction).not.toHaveBeenCalled();
    await user.click(open);
    await waitFor(() => expect(screen.queryByRole("menu")).not.toBeInTheDocument());
  });

  it("names an unknown outcome generically", () => {
    setup(rule({ last_run_at: "2026-01-02", last_outcome: "exploded" }));
    expect(screen.getByText("Last run at 2026-01-02 · Unknown result")).toBeInTheDocument();
  });

  it("shows the first problem, through its code", () => {
    setup(
      rule({
        problems: [
          { code: "too_many_actions", path: "actions", params: { max: 25 } },
          { code: "name_required", path: "name", params: {} },
        ],
      }),
    );
    expect(screen.getByText("Needs attention: A rule has at most 25 actions.")).toBeInTheDocument();
    expect(screen.queryByText(/Give the rule a name/)).not.toBeInTheDocument();
  });

  it("lets server params fill only the placeholders the sentence uses", () => {
    setup(
      rule({
        problems: [
          {
            code: "too_many_actions",
            path: "actions",
            params: { max: 25, ns: "common", defaultValue: "hijacked", lng: "de" },
          },
        ],
      }),
    );
    expect(screen.getByText("Needs attention: A rule has at most 25 actions.")).toBeInTheDocument();
  });

  it("words a problem code it does not know generically", () => {
    setup(rule({ problems: [{ code: "from_the_future", path: "", params: {} }] }));
    expect(screen.getByText("Needs attention: This rule has a problem.")).toBeInTheDocument();
  });

  it("says the last run failed when nothing else is wrong", () => {
    setup(rule({ last_run_at: "2026-01-02", last_outcome: "failed" }));
    expect(screen.getByText("The last run failed")).toBeInTheDocument();
  });

  it("shows no attention line for a healthy rule", () => {
    setup(rule({ last_run_at: "2026-01-02", last_outcome: "done" }));
    expect(screen.queryByText(/Needs attention|last run failed/)).not.toBeInTheDocument();
  });

  it("reports the toggle and the menu choice to its owner", async () => {
    const { onToggle, onAction, user } = setup(rule());
    await user.click(screen.getByRole("switch"));
    expect(onToggle).toHaveBeenCalledWith(expect.objectContaining({ id: "r1" }));
    await user.click(screen.getByRole("button", { name: "More actions" }));
    await user.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Duplicate" }));
    expect(onAction).toHaveBeenCalledWith("duplicate", expect.objectContaining({ id: "r1" }));
  });

  it("without manage: disabled switch and a menu with Open only", async () => {
    const { user } = setup(rule(), false);
    expect(screen.getByRole("switch")).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "More actions" }));
    expect(within(await screen.findByRole("menu")).getAllByRole("menuitem")).toHaveLength(1);
  });
});
