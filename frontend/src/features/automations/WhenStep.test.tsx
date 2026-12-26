import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AutomationRuleDraft } from "@/types";
import { emptyDraft } from "./ruleModel";
import { vocabularyFixture } from "./vocabularyFixture";
import WhenStep from "./WhenStep";

const TYPES = [
  { key: "Application", label: "Application" },
  { key: "ITComponent", label: "IT Component" },
];
const RELATIONS = [{ key: "uses", label: "uses" }];

const filled = (over: Partial<AutomationRuleDraft> = {}): AutomationRuleDraft => ({
  ...emptyDraft("Application"),
  name: "Keep this name",
  description: "and this note",
  ...over,
});

function setup(draft: AutomationRuleDraft, disabled = false, canManageSurveys = false) {
  const onChange = vi.fn();
  render(
    <WhenStep
      draft={draft}
      vocabulary={vocabularyFixture}
      types={TYPES}
      relations={RELATIONS}
      onChange={onChange}
      disabled={disabled}
      canManageSurveys={canManageSurveys}
    />,
  );
  return { onChange, user: userEvent.setup() };
}

const pickType = async (user: ReturnType<typeof userEvent.setup>, name: string) => {
  await user.click(screen.getByRole("combobox", { name: "About" }));
  await user.click(screen.getByRole("option", { name }));
};

describe("WhenStep", () => {
  it("asks before clearing conditions and actions when the card type changes", async () => {
    const { onChange, user } = setup(
      filled({ conditions: { mode: "all", members: [{ field: "name", op: "is", value: "x" }] } }),
    );
    await pickType(user, "IT Component");
    expect(await screen.findByText("Change the card type?")).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Keep the type" }));
    await waitFor(() => expect(screen.queryByText("Change the card type?")).toBeNull());
    expect(onChange).not.toHaveBeenCalled();

    await pickType(user, "IT Component");
    await user.click(await screen.findByRole("button", { name: "Change the type" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    const next = onChange.mock.calls[0][0] as AutomationRuleDraft;
    expect(next).toMatchObject({
      subject_type: "ITComponent",
      name: "Keep this name",
      description: "and this note",
      conditions: { mode: "all", members: [] },
      actions: [],
    });
  });

  it("keeps the trigger, the options and the on state when the type change is confirmed", async () => {
    const options = { once_per_subject: false, reconcile: false };
    const { onChange, user } = setup(
      filled({
        enabled: true,
        options,
        trigger: { kind: "schedule", cron: "0 7 * * 1" },
        actions: [{ kind: "stop" }],
      }),
    );
    await pickType(user, "IT Component");
    await user.click(await screen.findByRole("button", { name: "Change the type" }));
    const next = onChange.mock.calls[0][0] as AutomationRuleDraft;
    expect(next.trigger).toEqual({ kind: "schedule", cron: "0 7 * * 1" });
    expect(next.enabled).toBe(true);
    expect(next.options).toEqual(options);
    expect(next.actions).toEqual([]);
  });

  it("drops only the relation type of a relation trigger when the type change is confirmed", async () => {
    const { onChange, user } = setup(
      filled({ trigger: { kind: "relation.created", relation_type: "uses" }, actions: [{ kind: "stop" }] }),
    );
    await pickType(user, "IT Component");
    await user.click(await screen.findByRole("button", { name: "Change the type" }));
    expect((onChange.mock.calls[0][0] as AutomationRuleDraft).trigger).toEqual({ kind: "relation.created" });
  });

  it("keeps a trigger the vocabulary does not list, under a neutral name", async () => {
    setup(filled({ trigger: { kind: "thing.happened" } }));
    expect(screen.getByRole("combobox", { name: "It starts" })).toHaveTextContent("When something happens");
  });

  it("asks when only actions would be lost", async () => {
    const { onChange, user } = setup(filled({ actions: [{ kind: "stop" }] }));
    await pickType(user, "IT Component");
    expect(await screen.findByText("Change the card type?")).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("changes the type at once when there is nothing to lose", async () => {
    const { onChange, user } = setup(filled({ trigger: { kind: "relation.created", relation_type: "uses" } }));
    await pickType(user, "IT Component");
    expect(screen.queryByText("Change the card type?")).toBeNull();
    const next = onChange.mock.calls[0][0] as AutomationRuleDraft;
    expect(next.subject_type).toBe("ITComponent");
    expect(next.trigger.relation_type).toBeUndefined();
  });

  it("offers the trigger kinds the vocabulary lists, named in plain words", async () => {
    const { user } = setup(filled());
    await user.click(screen.getByRole("combobox", { name: "It starts" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "When created",
      "When updated",
      "When a relation is added",
      "On a schedule",
    ]);
  });

  it("starts a schedule on a default the picker can show", async () => {
    const { onChange, user } = setup(filled());
    await user.click(screen.getByRole("combobox", { name: "It starts" }));
    await user.click(screen.getByRole("option", { name: "On a schedule" }));
    expect(onChange.mock.calls[0][0].trigger).toEqual({ kind: "schedule", cron: "0 6 * * *" });
  });

  it("shows the schedule picker for a schedule", () => {
    setup(filled({ trigger: { kind: "schedule", cron: "0 6 * * *" } }));
    expect(screen.getByRole("combobox", { name: "Every" })).toBeInTheDocument();
  });

  it("chooses the relation of a relation trigger, or any relation", async () => {
    const { onChange, user } = setup(filled({ trigger: { kind: "relation.created" } }));
    await user.click(screen.getByRole("combobox", { name: "Relation" }));
    expect(screen.getByRole("option", { name: "Any relation" })).toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "uses" }));
    expect(onChange.mock.calls[0][0].trigger).toEqual({ kind: "relation.created", relation_type: "uses" });
  });

  it("shows no relation or schedule field for a plain trigger", () => {
    setup(filled());
    expect(screen.queryByRole("combobox", { name: "Relation" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Every" })).toBeNull();
  });

  it("is read-only when disabled", () => {
    setup(filled(), true);
    expect(screen.getByRole("combobox", { name: "About" })).toHaveAttribute("aria-disabled", "true");
  });
});

describe("WhenStep: surveys", () => {
  const work = () => filled({ conditions: { mode: "all", members: [{ field: "name", op: "is", value: "x" }] } });
  const open = (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole("combobox", { name: "About" }));

  it("leaves Surveys out without surveys.manage, but keeps it for a rule already about surveys", async () => {
    const { user } = setup(filled());
    await open(user);
    expect(screen.queryByRole("option", { name: "Surveys" })).toBeNull();
  });

  it("shows a rule about surveys its own choice", () => {
    setup(filled({ subject_type: "__surveys__" }));
    expect(screen.getByRole("combobox", { name: "About" })).toHaveTextContent("Surveys");
  });

  it("asks before clearing, then sets the schedule and drops the two options", async () => {
    const { onChange, user } = setup(work(), false, true);
    await open(user);
    await user.click(screen.getByRole("option", { name: "Surveys" }));
    expect(onChange).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: "Change the type" }));
    expect(onChange.mock.calls[0][0]).toMatchObject({
      subject_type: "__surveys__",
      trigger: { kind: "schedule", cron: expect.any(String) },
      conditions: { members: [] },
      options: { once_per_subject: false, reconcile: false },
    });
  });

  it.each([
    ["a rule that sends a survey offers no hourly schedule", [{ kind: "send_survey" }], "0 6 * * *", false],
    ["any other rule offers the hourly schedule", [{ kind: "stop" }], "0 6 * * *", true],
    ["a survey rule already hourly keeps showing its choice", [{ kind: "send_survey" }], "0 * * * *", true],
  ])("%s", async (_, actions, cron, offered) => {
    const { user } = setup(filled({ trigger: { kind: "schedule", cron }, actions }));
    await user.click(screen.getByRole("combobox", { name: "Every" }));
    expect(screen.getByRole("option", { name: "day" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "hour" }) !== null).toBe(offered);
  });
});
