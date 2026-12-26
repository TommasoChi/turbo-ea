import { useState } from "react";
import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
const shape = vi.hoisted(() => ({ hierarchy: true }));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      { key: "Application", label: "Application", has_hierarchy: shape.hierarchy, stakeholder_roles: [{ key: "owner", label: "Owner" }], subtypes: [{ key: "businessApplication", label: "Business application" }], fields_schema: [] },
      { key: "ITComponent", label: "IT Component", has_hierarchy: false, stakeholder_roles: [], subtypes: [], fields_schema: [] },
    ],
    relationTypes: [{ key: "uses", label: "uses", source_type_key: "Application", target_type_key: "ITComponent" }],
    loading: false,
  }),
}));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import type { AutomationAction, AutomationProblem, AutomationVocabulary } from "@/types";
import ActionsEditor from "./ActionsEditor";
import { fixtureLabels, TAG_GROUPS } from "./formEnvFixture";
import { surveyVocabularyFixture, vocabularyFixture } from "./vocabularyFixture";

const touchedLog = vi.fn();

function Harness({
  initial,
  vocabulary = vocabularyFixture,
  problems = [],
  disabled,
  triggerKind = "card.updated",
  subjectType = "Application",
}: {
  initial: AutomationAction[];
  vocabulary?: AutomationVocabulary;
  problems?: AutomationProblem[];
  disabled?: boolean;
  triggerKind?: string;
  subjectType?: string;
}) {
  const [actions, setActions] = useState(initial);
  return (
    <>
      <ActionsEditor
        actions={actions}
        onChange={(next, touched) => {
          touchedLog(touched);
          setActions(next);
        }}
        vocabulary={vocabulary}
        labels={fixtureLabels()}
        subjectType={subjectType}
        triggerKind={triggerKind}
        tagGroups={TAG_GROUPS}
        problems={problems}
        disabled={disabled}
      />
      <output data-testid="actions">{JSON.stringify(actions)}</output>
    </>
  );
}

const kinds = () => (JSON.parse(screen.getByTestId("actions").textContent ?? "") as AutomationAction[]).map((a) => a.kind);
const card = (n: number, name: string) => screen.getByRole("listitem", { name: `Action ${n}: ${name}` });

function show(ui: React.ReactElement, ...permissions: string[]) {
  return renderWithProviders(ui, { user: userWith(...(permissions.length ? permissions : ["automations.manage"])) });
}

describe("ActionsEditor", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/users", []);
    touchedLog.mockClear();
    shape.hierarchy = true;
  });

  it.each([
    ["without", ["automations.manage"], 0],
    ["with", ["automations.manage", "surveys.manage"], 1],
  ])("offers to send a survey %s surveys.manage accordingly", async (_label, permissions, offers) => {
    const { user } = show(<Harness initial={[]} triggerKind="schedule" />, ...permissions);
    await user.click(screen.getByRole("button", { name: "Add action" }));
    expect(screen.queryAllByRole("menuitem", { name: "Send a survey" })).toHaveLength(offers);
  });

  it("keeps a stored survey action editable without surveys.manage", () => {
    show(<Harness initial={[{ kind: "send_survey", roles: [], fields: [] }]} triggerKind="schedule" />);
    expect(card(1, "Send a survey")).toBeInTheDocument();
    expect(within(card(1, "Send a survey")).getAllByRole("textbox").length).toBeGreaterThan(0);
  });

  it("says there is no action yet, and offers to add one", () => {
    show(<Harness initial={[]} />);
    expect(screen.getByText("No action yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add action" })).toBeEnabled();
  });

  it("adds an action from a menu grouped as Card, People, Governance, Other systems and Flow", async () => {
    const { user } = show(<Harness initial={[]} />, "automations.manage", "automations.grant_roles");
    await user.click(screen.getByRole("button", { name: "Add action" }));
    const menu = screen.getByRole("menu");
    const text = menu.textContent ?? "";
    const order = ["Card", "People", "Governance", "Other systems", "Flow"].map((h) => text.indexOf(h));
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(order.every((i) => i >= 0)).toBe(true);
    await user.click(within(menu).getByRole("menuitem", { name: "Raise a risk" }));
    expect(kinds()).toEqual(["create_risk"]);
    expect(card(1, "Raise a risk")).toBeInTheDocument();
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it.each([
    ["a card type", "Application", vocabularyFixture],
    ["Surveys", "__surveys__", surveyVocabularyFixture],
  ])("offers a webhook to %s, under Other systems", async (_label, subjectType, vocabulary) => {
    const { user } = show(<Harness initial={[]} subjectType={subjectType} vocabulary={vocabulary} triggerKind="schedule" />);
    await user.click(screen.getByRole("button", { name: "Add action" }));
    const menu = screen.getByRole("menu");
    expect(within(menu).getByText("Other systems")).toBeInTheDocument();
    await user.click(within(menu).getByRole("menuitem", { name: "Call another system (webhook)" }));
    expect(kinds()).toEqual(["webhook"]);
  });

  it("offers every released kind to someone who may grant roles", async () => {
    const { user } = show(<Harness initial={[]} />, "automations.manage", "automations.grant_roles");
    await user.click(screen.getByRole("button", { name: "Add action" }));
    expect(screen.getAllByRole("menuitem")).toHaveLength(19);
    expect(screen.getByRole("menuitem", { name: "Assign a person" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Remove a person" })).toBeInTheDocument();
  });

  it("leaves the two stakeholder actions out of the menu without the permission to grant roles", async () => {
    const { user } = show(<Harness initial={[]} />);
    await user.click(screen.getByRole("button", { name: "Add action" }));
    expect(screen.getAllByRole("menuitem")).toHaveLength(17);
    expect(screen.queryByRole("menuitem", { name: "Assign a person" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Remove a person" })).toBeNull();
  });

  it("leaves out what the server did not list for this caller", async () => {
    const vocabulary = { ...vocabularyFixture, actions: vocabularyFixture.actions.filter((a) => a.kind === "stop") };
    const { user } = show(<Harness initial={[]} vocabulary={vocabulary} />);
    await user.click(screen.getByRole("button", { name: "Add action" }));
    expect(screen.getAllByRole("menuitem")).toHaveLength(1);
    expect(screen.getByRole("menuitem", { name: "Stop" })).toBeInTheDocument();
  });

  it("leaves set_parent out of the menu for a card type without a hierarchy, and keeps a stored one editable", async () => {
    shape.hierarchy = false;
    const { user } = show(<Harness initial={[{ kind: "set_parent", target: { kind: "card", card_id: "" } }]} />);
    expect(within(card(1, "Set the parent")).getByRole("combobox", { name: "Which card" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add action" }));
    expect(screen.getAllByRole("menuitem")).toHaveLength(16);
    expect(screen.queryByRole("menuitem", { name: "Set the parent" })).toBeNull();
  });

  it("moves an action up and down, keeping each one's form", async () => {
    const { user } = show(<Harness initial={[{ kind: "set_subtype", subtype: "businessApplication" }, { kind: "stop" }]} />);
    expect(screen.getByRole("button", { name: "Move action 1 up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move action 2 down" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Move action 2 up" }));
    expect(kinds()).toEqual(["stop", "set_subtype"]);
    expect(within(card(2, "Set the subtype")).getByRole("combobox", { name: "Subtype" })).toHaveTextContent("Business application");
    await user.click(screen.getByRole("button", { name: "Move action 1 down" }));
    expect(kinds()).toEqual(["set_subtype", "stop"]);
  });

  it("removes an action and puts it back where it was with Undo", async () => {
    const { user } = show(<Harness initial={[{ kind: "stop" }, { kind: "set_subtype", subtype: "businessApplication" }, { kind: "archive_card", confirm: true }]} />);
    await user.click(screen.getByRole("button", { name: "Remove action 2" }));
    expect(kinds()).toEqual(["stop", "archive_card"]);
    expect(await screen.findByText("Action removed")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(kinds()).toEqual(["stop", "set_subtype", "archive_card"]);
    expect(within(card(2, "Set the subtype")).getByRole("combobox", { name: "Subtype" })).toHaveTextContent("Business application");
  });

  it("stops offering to add at the limit, and says why", () => {
    const vocabulary = { ...vocabularyFixture, limits: { ...vocabularyFixture.limits, max_actions: 2 } };
    show(<Harness initial={[{ kind: "stop" }, { kind: "stop" }]} vocabulary={vocabulary} />);
    expect(screen.getByRole("button", { name: "Add action" })).toBeDisabled();
    expect(screen.getByText("A rule has at most 2 actions.")).toBeInTheDocument();
  });

  it("shows every problem an action has on its own card, and none on the others", () => {
    const problems = [
      { code: "action_field_unknown", path: "actions[0].field", params: {} },
      { code: "action_param_required", path: "actions[0].value", params: { param: "value" } },
      { code: "action_param_required", path: "actions[1].subtype", params: { param: "subtype" } },
    ];
    show(<Harness initial={[{ kind: "set_field", field: "", value: "" }, { kind: "set_subtype", subtype: "" }]} problems={problems} />);
    const first = within(card(1, "Set a field"));
    expect(first.getByText("An action sets a field that this card type does not have.")).toBeInTheDocument();
    expect(first.getByText("An action is missing a value it needs.")).toBeInTheDocument();
    const second = within(card(2, "Set the subtype"));
    expect(second.getAllByText("An action is missing a value it needs.")).toHaveLength(1);
    expect(second.queryByText("An action sets a field that this card type does not have.")).toBeNull();
  });

  it("tells which part of the rule an edit touched", async () => {
    const { user } = show(<Harness initial={[{ kind: "stop" }, { kind: "set_subtype", subtype: "" }]} />);
    await user.click(within(card(2, "Set the subtype")).getByRole("combobox", { name: "Subtype" }));
    await user.click(screen.getByRole("option", { name: "Business application" }));
    expect(touchedLog).toHaveBeenLastCalledWith(["actions[1]"]);
    await user.click(screen.getByRole("button", { name: "Move action 2 up" }));
    expect(touchedLog).toHaveBeenLastCalledWith(["actions"]);
    await user.click(screen.getByRole("button", { name: "Remove action 1" }));
    expect(touchedLog).toHaveBeenLastCalledWith(["actions"]);
    await user.click(screen.getByRole("button", { name: "Add action" }));
    await user.click(screen.getByRole("menuitem", { name: "Stop" }));
    expect(touchedLog).toHaveBeenLastCalledWith([]);
  });

  it("shows a stored stakeholder action read-only, with the reason, without the permission to grant roles", () => {
    show(<Harness initial={[{ kind: "assign_stakeholder", role: "owner", assignee: { kind: "user", user_id: "u1" } }]} />);
    const locked = within(card(1, "Assign a person"));
    expect(locked.getByText(/needs the permission to grant roles/)).toBeInTheDocument();
    expect(locked.getByText("make «Ada Lovelace» the Owner")).toBeInTheDocument();
    expect(locked.queryByRole("combobox")).toBeNull();
    expect(locked.queryByRole("button", { name: /Move action/ })).toBeNull();
  });

  it("lets a locked action be removed, and put back with Undo", async () => {
    const stored = { kind: "assign_stakeholder", role: "owner", assignee: { kind: "user", user_id: "u1" } };
    const { user } = show(<Harness initial={[stored, { kind: "stop" }]} />);
    await user.click(within(card(1, "Assign a person")).getByRole("button", { name: "Remove action 1" }));
    expect(kinds()).toEqual(["stop"]);
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(kinds()).toEqual(["assign_stakeholder", "stop"]);
  });

  it("lets someone who may grant roles edit the same action", () => {
    show(
      <Harness initial={[{ kind: "assign_stakeholder", role: "owner", assignee: { kind: "actor" } }]} />,
      "automations.manage",
      "automations.grant_roles",
    );
    expect(within(card(1, "Assign a person")).getByRole("combobox", { name: "Stakeholder role" })).toBeInTheDocument();
  });

  it("shows an action of a kind this version does not offer read-only", () => {
    show(<Harness initial={[{ kind: "inherit_lifecycle" }]} />);
    const locked = within(card(1, "Other action"));
    expect(locked.getByText(/not available in this version/)).toBeInTheDocument();
    expect(locked.queryByRole("textbox")).toBeNull();
  });

  it("cannot be changed without the right to manage rules", () => {
    show(<Harness initial={[{ kind: "set_subtype", subtype: "" }]} disabled />);
    expect(screen.queryByRole("button", { name: "Add action" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Move action/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Remove action/ })).toBeNull();
    expect(screen.getByRole("combobox", { name: "Subtype" })).toHaveAttribute("aria-disabled", "true");
  });
});

describe("ActionsEditor: surveys", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/users", []);
  });
  const menuHas = async (user: ReturnType<typeof show>["user"]) => {
    await user.click(screen.getByRole("button", { name: "Add action" }));
    return !!screen.queryByRole("menuitem", { name: "Send a survey" });
  };

  it("offers Send a survey to a schedule", async () => {
    const { user } = show(<Harness initial={[]} triggerKind="schedule" />, "automations.manage", "surveys.manage");
    expect(await menuHas(user)).toBe(true);
  });

  it("does not offer it to an event", async () => {
    const { user } = show(<Harness initial={[]} />, "automations.manage", "surveys.manage");
    expect(await menuHas(user)).toBe(false);
  });

  it("does not offer a second one, and keeps the one there editable", async () => {
    const { user } = show(<Harness initial={[{ kind: "send_survey", roles: [], fields: [] }]} triggerKind="schedule" />, "automations.manage", "surveys.manage");
    expect(screen.getByRole("button", { name: "Add field" })).toBeInTheDocument();
    expect(await menuHas(user)).toBe(false);
  });
});
