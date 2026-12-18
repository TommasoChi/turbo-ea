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
import { formEnv } from "./formEnvFixture";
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

  it("update_risk: names the risk by a reference and changes what is filled in", async () => {
    const user = userEvent.setup();
    render(<Harness initial={defaultAction("update_risk")} />);
    await user.type(screen.getByRole("textbox", { name: "Reference of the risk to update" }), "r-1");
    await user.type(screen.getByRole("textbox", { name: "Risk title" }), "Now late");
    expect(out()).toMatchObject({ kind: "update_risk", source_ref_template: "r-1", title_template: "Now late" });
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
