import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/components/CardPicker", () => ({
  default: (props: { label?: string; types?: string; onChange: (v: unknown) => void }) => (
    <button
      type="button"
      data-types={String(props.types)}
      onClick={() => props.onChange({ id: "c1", name: "Alpha", type: "Application" })}
    >
      {`pick ${props.label}`}
    </button>
  ),
}));
import { mockApi } from "@/test/apiMock";
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import type { AutomationAction } from "@/types";
import { defaultAction } from "./actionModel";
import { ActionForm, type FormEnv } from "./actionForms";
import { focusField } from "./focusField";
import { fixtureLabels, formEnv } from "./formEnvFixture";
import { vocabularyFixture } from "./vocabularyFixture";

function Harness({ initial, env = formEnv() }: { initial: AutomationAction; env?: FormEnv }) {
  const [action, setAction] = useState(initial);
  return (
    <>
      <ActionForm action={action} onChange={setAction} env={env} path="actions[0]" />
      <output data-testid="action">{JSON.stringify(action)}</output>
    </>
  );
}
const out = () => JSON.parse(screen.getByTestId("action").textContent ?? "") as AutomationAction;
const choose = async (user: ReturnType<typeof userEvent.setup>, combobox: string, option: string) => {
  await user.click(screen.getByRole("combobox", { name: combobox }));
  await user.click(screen.getByRole("option", { name: option }));
};

const withAttributes = (...fields: { path: string; type: string; key: string }[]) =>
  formEnv({
    vocabulary: {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, ...fields.map((f) => ({ ...f, group: "attributes", source: "attribute" as const }))],
    },
  });

describe("action forms", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
  });

  it("set_field: picks a field, then its value, which is reset with the field", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "set_field", field: "", value: "" }} />);
    await choose(user, "Field", "Business criticality");
    await choose(user, "Value", "Mission critical");
    expect(out()).toEqual({ kind: "set_field", field: "criticality", value: "high" });
    await choose(user, "Field", "Active");
    expect(out()).toEqual({ kind: "set_field", field: "active", value: "" });
    await choose(user, "Value", "Yes");
    expect(out().value).toBe(true);
  });

  it("set_field: sends a number as a number and a text as a text", async () => {
    const user = userEvent.setup();
    const env = withAttributes({ path: "attributes.cost", type: "number", key: "cost" }, { path: "attributes.notes", type: "text", key: "notes" });
    const { unmount } = render(<Harness env={env} initial={{ kind: "set_field", field: "cost", value: "" }} />);
    await user.type(screen.getByRole("textbox", { name: "Number" }), "12");
    expect(out().value).toBe(12);
    unmount();
    render(<Harness env={env} initial={{ kind: "set_field", field: "notes", value: "" }} />);
    await user.type(screen.getByRole("textbox", { name: "Text" }), "ok");
    expect(out().value).toBe("ok");
  });

  it("set_field: offers the fields of the card, not the built-in ones", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "set_field", field: "", value: "" }} />);
    await user.click(screen.getByRole("combobox", { name: "Field" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Business criticality", "Active", "Launch date"]);
  });

  it("clear_field: picks the field to empty", async () => {
    render(<Harness initial={{ kind: "clear_field", field: "" }} />);
    await choose(userEvent.setup(), "Field", "Launch date");
    expect(out()).toEqual({ kind: "clear_field", field: "launched" });
  });

  it("set_lifecycle_date: picks the phase and a date given as today, today plus days or a day", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("set_lifecycle_date")} />);
    await choose(user, "Phase", "Phase Out");
    expect(out()).toEqual({ kind: "set_lifecycle_date", phase: "phaseOut", date: { kind: "today_plus", days: 0 } });
    await user.type(screen.getByRole("textbox", { name: "Days from today" }), "14");
    expect(out().date).toEqual({ kind: "today_plus", days: 14 });
    await choose(user, "Date", "Today");
    expect(out().date).toEqual({ kind: "today" });
    await choose(user, "Date", "A fixed date");
    expect(out().date).toEqual({ kind: "fixed", date: "" });
    fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2027-01-31" } });
    expect(out().date).toEqual({ kind: "fixed", date: "2027-01-31" });
  });

  it("set_subtype: picks one of the card type's subtypes", async () => {
    render(<Harness initial={{ kind: "set_subtype", subtype: "" }} />);
    await choose(userEvent.setup(), "Subtype", "Business application");
    expect(out()).toEqual({ kind: "set_subtype", subtype: "businessApplication" });
  });

  it("set_parent: points at a named card of the same type", async () => {
    render(<Harness initial={defaultAction("set_parent")} />);
    const picker = screen.getByRole("button", { name: "pick Card" });
    expect(picker).toHaveAttribute("data-types", "Application");
    await userEvent.setup().click(picker);
    expect(out()).toEqual({ kind: "set_parent", target: { kind: "card", card_id: "c1" } });
  });

  it("set_name: writes the name from a text, replacing, before or after the current one", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("set_name")} />);
    expect(out()).toEqual({ kind: "set_name", template: "{{card.name}}", mode: "replace" });
    await choose(user, "How", "Put before the current name");
    await user.type(screen.getByRole("textbox", { name: "Text" }), "!");
    expect(out()).toEqual({ kind: "set_name", template: "{{card.name}}!", mode: "prefix" });
  });

  it("set_description: appends to the description by default", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("set_description")} />);
    expect(out().mode).toBe("append");
    await choose(user, "How", "Replace it");
    await user.type(screen.getByRole("textbox", { name: "Text" }), "Reviewed");
    expect(out()).toEqual({ kind: "set_description", template: "Reviewed", mode: "replace" });
  });

  it("set_tags: adds, removes or replaces tags", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("set_tags")} />);
    await choose(user, "How", "Remove the tags");
    await choose(user, "Tags", "Finance");
    expect(out()).toEqual({ kind: "set_tags", mode: "remove", tag_ids: ["t1"] });
  });

  it("create_related_card: the relation decides the new card's type; a subtype and a name follow", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("create_related_card")} />);
    await choose(user, "Relation", "uses IT Component");
    expect(screen.getByText("New card type: IT Component")).toBeInTheDocument();
    await choose(user, "Subtype", "SaaS");
    await user.type(screen.getByRole("textbox", { name: "Name of the new card" }), "!");
    expect(out()).toEqual({
      kind: "create_related_card",
      relation_type: "uses",
      card_type: "ITComponent",
      subtype: "saas",
      name_template: "{{card.name}}!",
    });
  });

  it("link_relation: a relation, then a card of the type at its other end", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("link_relation")} />);
    await choose(user, "Relation", "uses IT Component");
    const picker = screen.getByRole("button", { name: "pick Card" });
    expect(picker).toHaveAttribute("data-types", "ITComponent");
    await user.click(picker);
    expect(out()).toEqual({ kind: "link_relation", relation_type: "uses", target: { kind: "card", card_id: "c1" } });
  });

  it("archive_card: archives only once it is confirmed, with or without the children", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("archive_card")} />);
    expect(out()).toEqual({ kind: "archive_card", confirm: false, cascade_children: false });
    await user.click(screen.getByRole("checkbox", { name: "I confirm that this rule may archive cards" }));
    await user.click(screen.getByRole("checkbox", { name: "Archive the child cards too" }));
    expect(out()).toEqual({ kind: "archive_card", confirm: true, cascade_children: true });
  });

  it.each(["assign_stakeholder", "remove_stakeholder"])("%s: a role and who holds it", async (kind) => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction(kind)} />);
    await choose(user, "Stakeholder role", "Owner");
    await choose(user, "Who", "The person who triggered it");
    expect(out()).toEqual({ kind, role: "owner", assignee: { kind: "actor" } });
  });

  it("create_todo: a text, a person and an optional due date", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "create_todo", description_template: "", assignee: { kind: "role_holder", role: "" } }} />);
    await user.type(screen.getByRole("textbox", { name: "To-do text" }), "Check");
    await choose(user, "Role", "Owner");
    expect(screen.getByRole("combobox", { name: "Due date" })).toHaveTextContent("None");
    await choose(user, "Due date", "Today plus a number of days");
    expect(out()).toEqual({
      kind: "create_todo",
      description_template: "Check",
      assignee: { kind: "role_holder", role: "owner" },
      due: { kind: "today_plus", days: 30 },
    });
    await choose(user, "Due date", "None");
    expect(out().due).toBeNull();
  });

  it("create_risk: title, category, probability, impact and an optional owner and target date", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("create_risk")} />);
    await user.type(screen.getByRole("textbox", { name: "Risk title" }), "Late");
    await choose(user, "Category", "Security");
    await choose(user, "Probability", "Very high");
    await choose(user, "Impact", "Critical");
    await user.click(screen.getByRole("switch", { name: "Set an owner" }));
    await choose(user, "Role", "Owner");
    expect(out()).toMatchObject({
      kind: "create_risk",
      title_template: "Late",
      category: "security",
      probability: "very_high",
      impact: "critical",
      owner: { kind: "role_holder", role: "owner" },
    });
    await user.click(screen.getByRole("switch", { name: "Set an owner" }));
    expect(out().owner).toBeNull();
  });

  it("update_risk: asks for no reference, says which risk it updates, and keeps a stored one as it is", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<Harness initial={defaultAction("update_risk")} />);
    expect(defaultAction("update_risk")).not.toHaveProperty("source_ref_template");
    expect(screen.queryByRole("textbox", { name: /Reference of the risk/ })).toBeNull();
    expect(screen.getByText("Updates the risk this rule raised for the same card.")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Risk title" }), "Now late");
    expect(out()).toMatchObject({ kind: "update_risk", title_template: "Now late" });
    expect(out()).not.toHaveProperty("source_ref_template");
    unmount();
    render(<Harness initial={{ ...defaultAction("update_risk"), source_ref_template: "old" }} />);
    await user.type(screen.getByRole("textbox", { name: "Risk title" }), "x");
    expect(out().source_ref_template).toBe("old");
  });

  it("marks what the vocabulary requires, and paints nothing red before a problem is reported", () => {
    render(<Harness initial={defaultAction("create_decision")} />);
    const title = screen.getByRole("textbox", { name: "Decision title" });
    expect(title).toBeRequired();
    expect(title).not.toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("textbox", { name: "Context" })).not.toBeRequired();
  });

  it("marks a required select, a person and a card as required too", () => {
    const { unmount } = render(<Harness initial={defaultAction("set_subtype")} />);
    expect(screen.getByRole("combobox", { name: "Subtype" })).toHaveAttribute("aria-required", "true");
    expect(screen.getByRole("combobox", { name: "Subtype" })).not.toHaveAttribute("aria-invalid", "true");
    unmount();
    const todo = render(<Harness initial={defaultAction("create_todo")} />);
    expect(screen.getByRole("combobox", { name: "Who" })).toHaveAttribute("aria-required", "true");
    todo.unmount();
    render(<Harness initial={defaultAction("set_parent")} />);
    expect(screen.getByRole("combobox", { name: "Which card" })).toHaveAttribute("aria-required", "true");
  });

  it("marks the value, the tags and the archive confirmation as required", () => {
    const env = withAttributes({ path: "attributes.cost", type: "number", key: "cost" });
    const num = render(<Harness env={env} initial={{ kind: "set_field", field: "cost", value: "" }} />);
    expect(screen.getByRole("textbox", { name: "Number" })).toBeRequired();
    num.unmount();
    const bool = render(<Harness initial={{ kind: "set_field", field: "active", value: "" }} />);
    expect(screen.getByRole("combobox", { name: "Value" })).toHaveAttribute("aria-required", "true");
    bool.unmount();
    const tags = render(<Harness initial={defaultAction("set_tags")} />);
    expect(screen.getByRole("combobox", { name: "Tags" })).toBeRequired();
    tags.unmount();
    render(<Harness initial={defaultAction("archive_card")} />);
    expect(screen.getByRole("checkbox", { name: /I confirm that this rule may archive cards/ })).toBeRequired();
  });

  it("paints the value, the person and the card red only from a problem under their own path", () => {
    const at = (path: string) => [{ code: "action_param_required", path: `actions[0].${path}`, params: {} }];
    const env = withAttributes({ path: "attributes.cost", type: "number", key: "cost" });
    const num = render(<Harness env={{ ...env, problems: at("value") }} initial={{ kind: "set_field", field: "cost", value: "" }} />);
    expect(screen.getByRole("textbox", { name: "Number" })).toHaveAttribute("aria-invalid", "true");
    num.unmount();
    const todo = render(<Harness env={formEnv({ problems: at("assignee") })} initial={defaultAction("create_todo")} />);
    expect(screen.getByRole("combobox", { name: "Who" })).toHaveAttribute("aria-invalid", "true");
    todo.unmount();
    const parent = render(<Harness env={formEnv({ problems: at("target") })} initial={defaultAction("set_parent")} />);
    expect(screen.getByRole("combobox", { name: "Which card" })).toHaveAttribute("aria-invalid", "true");
    parent.unmount();
    render(<Harness initial={defaultAction("set_parent")} />);
    expect(screen.getByRole("combobox", { name: "Which card" })).not.toHaveAttribute("aria-invalid", "true");
  });

  it("paints a field red only when a problem sits under its own path", () => {
    const problems = [{ code: "action_param_required", path: "actions[0].title_template", params: {} }];
    render(<Harness initial={defaultAction("create_decision")} env={formEnv({ problems })} />);
    expect(screen.getByRole("textbox", { name: "Decision title" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("textbox", { name: "Context" })).not.toHaveAttribute("aria-invalid", "true");
  });

  it("set_field on a date attribute: today, today plus days or a fixed day, as a date spec", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "set_field", field: "", value: "" }} />);
    await choose(user, "Field", "Launch date");
    await choose(user, "Value", "Today plus a number of days");
    expect(out()).toEqual({ kind: "set_field", field: "launched", value: { kind: "today_plus", days: 30 } });
    await choose(user, "Value", "A fixed date");
    expect(out().value).toEqual({ kind: "fixed", date: "" });
  });

  it("link_relation: changing the relation empties a named card, and a rule's own card is not on offer", async () => {
    const user = userEvent.setup();
    const relations = [
      { key: "uses", label: "uses IT Component", otherType: "ITComponent" },
      { key: "runs", label: "runs Process", otherType: "Process" },
    ];
    render(<Harness initial={defaultAction("link_relation")} env={formEnv({ relations })} />);
    await choose(user, "Relation", "uses IT Component");
    await user.click(screen.getByRole("button", { name: "pick Card" }));
    expect(out().target).toEqual({ kind: "card", card_id: "c1" });
    await choose(user, "Relation", "runs Process");
    expect(out()).toEqual({ kind: "link_relation", relation_type: "runs", target: { kind: "card", card_id: "" } });
    await user.click(screen.getByRole("combobox", { name: "Which card" }));
    expect(screen.queryByRole("option", { name: "This card" })).toBeNull();
  });

  it("a held key the list no longer has reads as no longer available, not as dots", () => {
    render(<Harness initial={{ kind: "set_subtype", subtype: "gone" }} />);
    expect(screen.getByRole("combobox", { name: "Subtype" })).toHaveTextContent("No longer available");
  });

  it("anchors the person's and the card's own inputs, for a problem to focus", () => {
    const { container, unmount } = render(
      <Harness initial={{ kind: "assign_stakeholder", role: "owner", assignee: { kind: "user", user_id: "" } }} />,
    );
    const assigneeField = container.querySelector(
      '[data-problem-path="actions[0].assignee.user_id"]',
    ) as HTMLElement;
    expect(assigneeField.querySelector("input")).not.toBeNull();
    focusField("actions[0].assignee.user_id");
    expect(assigneeField.contains(document.activeElement)).toBe(true);
    unmount();
    const rel = render(<Harness initial={{ kind: "set_parent", target: { kind: "related", relation_type: "" } }} />);
    focusField("actions[0].target.relation_type");
    expect(screen.getByRole("combobox", { name: "Relation" })).toHaveFocus();
    rel.unmount();
    render(<Harness initial={defaultAction("set_parent")} />);
    focusField("actions[0].target.card_id");
    expect(screen.getByRole("button", { name: "pick Card" })).toHaveFocus();
  });

  it("create_decision: a title and a context", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("create_decision")} />);
    await user.type(screen.getByRole("textbox", { name: "Decision title" }), "Retire it");
    await user.type(screen.getByRole("textbox", { name: "Context" }), "Why");
    expect(out()).toMatchObject({ kind: "create_decision", title_template: "Retire it", context_template: "Why" });
  });

  it("stop: has nothing to fill in and says what it does", () => {
    render(<Harness initial={{ kind: "stop" }} />);
    expect(screen.getByText("Nothing after this action runs.")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(out()).toEqual({ kind: "stop" });
  });

  it("a text field offers the values it can use as chips and inserts one where the caret is", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "create_decision", title_template: "", context_template: "" }} />);
    await user.type(screen.getByRole("textbox", { name: "Decision title" }), "Hi ");
    await user.click(screen.getAllByRole("button", { name: "Card name" })[0]);
    expect(out().title_template).toBe("Hi {{card.name}}");
  });

  it("does not offer a cost field among the values a text can use", () => {
    const vocabulary = {
      ...vocabularyFixture,
      fields: [
        ...vocabularyFixture.fields,
        { path: "attributes.notes", type: "text", group: "attributes", source: "attribute" as const, key: "notes" },
        {
          path: "attributes.costTotalAnnual",
          type: "number",
          group: "attributes",
          source: "attribute" as const,
          key: "costTotalAnnual",
          cost: true,
        },
      ],
    };
    const labels = fixtureLabels();
    const env = formEnv({
      vocabulary,
      labels: {
        ...labels,
        fieldNames: { ...labels.fieldNames, "attributes.notes": "Notes", "attributes.costTotalAnnual": "Annual cost" },
      },
    });
    render(<Harness initial={{ kind: "create_decision", title_template: "", context_template: "" }} env={env} />);
    expect(screen.getAllByRole("button", { name: "Notes" }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Annual cost" })).toBeNull();
  });

  it("still offers a cost field to set", async () => {
    const vocabulary = {
      ...vocabularyFixture,
      fields: [
        ...vocabularyFixture.fields,
        {
          path: "attributes.costTotalAnnual",
          type: "number",
          group: "attributes",
          source: "attribute" as const,
          key: "costTotalAnnual",
          cost: true,
        },
      ],
    };
    const labels = fixtureLabels();
    const env = formEnv({
      vocabulary,
      labels: { ...labels, fieldNames: { ...labels.fieldNames, "attributes.costTotalAnnual": "Annual cost" } },
    });
    render(<Harness initial={{ kind: "set_field", field: "", value: "" }} env={env} />);
    await userEvent.setup().click(screen.getByRole("combobox", { name: "Field" }));
    expect(screen.getByRole("option", { name: "Annual cost" })).toBeInTheDocument();
  });

  it("offers the changed values only when the rule starts on an update, and the relation ones on a relation", () => {
    const initial = { kind: "create_decision", title_template: "", context_template: "" };
    const { unmount } = render(<Harness initial={initial} env={formEnv({ triggerKind: "card.created" })} />);
    expect(screen.queryByRole("button", { name: "Old value" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Person who triggered it" }).length).toBeGreaterThan(0);
    unmount();
    const rel = render(<Harness initial={initial} env={formEnv({ triggerKind: "relation.created" })} />);
    expect(screen.getAllByRole("button", { name: "Source card of the relation" }).length).toBeGreaterThan(0);
    rel.unmount();
    render(<Harness initial={initial} env={formEnv({ triggerKind: "schedule" })} />);
    expect(screen.queryByRole("button", { name: "Person who triggered it" })).toBeNull();
  });

  it("is read-only when the rule cannot be changed", () => {
    render(<Harness initial={{ kind: "set_subtype", subtype: "" }} env={formEnv({ disabled: true })} />);
    expect(screen.getByRole("combobox", { name: "Subtype" })).toHaveAttribute("aria-disabled", "true");
  });

  it("starts every released kind with the parameters it needs and no client-only key", () => {
    for (const { kind, required } of vocabularyFixture.actions) {
      const action = defaultAction(kind);
      expect(Object.keys(action)).toEqual(expect.arrayContaining(["kind", ...required]));
      expect(Object.keys(action).filter((k) => /^_|^id$|^key$/.test(k))).toEqual([]);
    }
  });
});

describe("notify form", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
    mockApi.on("get", "/users", [{ id: "u1", display_name: "Anna Rossi", email: "anna@test.local" }]);
  });

  it("holds a list of people, one person control each, added and removed", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("notify")} />);
    expect(screen.getAllByRole("combobox", { name: "Who" })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Remove person 1" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add a person" }));
    expect(screen.getAllByRole("combobox", { name: "Who" })).toHaveLength(2);
    await user.click(screen.getAllByRole("combobox", { name: "Who" })[1]);
    await user.click(screen.getByRole("option", { name: "The person who triggered it" }));
    await user.click(screen.getByRole("button", { name: "Remove person 1" }));
    expect(out().recipients).toEqual([{ kind: "actor" }]);
  });

  it("stops adding at twenty people", () => {
    const recipients = Array.from({ length: 20 }, () => ({ kind: "role_holder", role: "owner" }));
    render(<Harness initial={{ ...defaultAction("notify"), recipients }} />);
    expect(screen.getByRole("button", { name: "Add a person" })).toBeDisabled();
  });

  it("says one summary is sent for several cards, and limits the values of its title", async () => {
    render(<Harness env={formEnv({ triggerKind: "relation.created" })} initial={defaultAction("notify")} />);
    expect(screen.getByText("When several cards match, one summary is sent.")).toBeInTheDocument();
    const [title, message, summary] = screen.getAllByRole("group", { name: "Insert a value" });
    for (const menu of [title, message]) {
      expect(menu).toHaveTextContent("Card name");
      expect(menu).not.toHaveTextContent("Source card of the relation");
      expect(menu).not.toHaveTextContent("Target card of the relation");
    }
    expect([...summary.children].map((c) => c.textContent)).toEqual(["Rule name", "Number of cards", "Card names"]);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Summary title" }), "x");
    expect(out().summary_title_template).toBe("x");
  });
});
