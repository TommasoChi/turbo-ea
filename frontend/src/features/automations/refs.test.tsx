import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/components/CardPicker", () => ({
  default: (props: { label?: string; types?: string; value: unknown; onChange: (v: unknown) => void }) => (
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
import { cardKinds, personKinds } from "./actionModel";
import { CardRefInput, PersonRefInput } from "./refs";

const PEOPLE = ["user", "role_holder", "actor", "parent_role_holder"];
const CARDS = ["card", "subject", "parent", "related", "trigger_card"];
const ROLES = [{ key: "owner", label: "Owner" }];
const RELATIONS = [{ key: "uses", label: "uses IT Component", otherType: "ITComponent" }];

describe("which kinds are on offer", () => {
  it("offers the person who triggered it only when something triggers the rule", () => {
    expect(personKinds(PEOPLE, "card.updated", true)).toContain("actor");
    expect(personKinds(PEOPLE, "schedule", true)).not.toContain("actor");
  });

  it("offers the holder of a role on the parent only for a type with a hierarchy", () => {
    expect(personKinds(PEOPLE, "card.updated", false)).not.toContain("parent_role_holder");
    expect(personKinds(PEOPLE, "card.updated", true)).toContain("parent_role_holder");
  });

  it("offers only what the vocabulary lists, and keeps the kind a stored action holds", () => {
    expect(personKinds(["user"], "card.updated", true)).toEqual(["user"]);
    expect(personKinds(["user"], "schedule", true, "actor")).toEqual(["user", "actor"]);
  });

  it("offers the other end of the triggering relation only for a relation trigger", () => {
    const kinds = (trigger: string) => cardKinds(CARDS, trigger, true, 1);
    expect(kinds("relation.created")).toContain("trigger_card");
    expect(kinds("relation.deleted")).toContain("trigger_card");
    expect(kinds("card.updated")).not.toContain("trigger_card");
    expect(kinds("schedule")).not.toContain("trigger_card");
  });

  it("offers a related card only when a relation reaches the type, and the parent only with a hierarchy", () => {
    expect(cardKinds(CARDS, "card.updated", true, 0)).not.toContain("related");
    expect(cardKinds(CARDS, "card.updated", true, 2)).toContain("related");
    expect(cardKinds(CARDS, "card.updated", false, 2)).not.toContain("parent");
  });
});

function PersonHarness({ initial, trigger = "card.updated" }: { initial?: unknown; trigger?: string }) {
  const [value, setValue] = useState<unknown>(initial);
  return (
    <>
      <PersonRefInput value={value} onChange={setValue} offered={PEOPLE} triggerKind={trigger} roles={ROLES} hasHierarchy />
      <output data-testid="value">{JSON.stringify(value)}</output>
    </>
  );
}
const out = () => screen.getByTestId("value").textContent;

describe("PersonRefInput", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
  });

  it("lists the kinds of person by trigger", async () => {
    const user = userEvent.setup();
    render(<PersonHarness trigger="schedule" />);
    await user.click(screen.getByRole("combobox", { name: "Who" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "A named person",
      "The holder of a role",
      "The holder of a role on the parent",
    ]);
  });

  it("picks the holder of a role", async () => {
    const user = userEvent.setup();
    render(<PersonHarness initial={{ kind: "role_holder", role: "" }} />);
    await user.click(screen.getByRole("combobox", { name: "Role" }));
    await user.click(screen.getByRole("option", { name: "Owner" }));
    expect(out()).toBe('{"kind":"role_holder","role":"owner"}');
  });

  it("switches to the person who triggered it, dropping the role", async () => {
    const user = userEvent.setup();
    render(<PersonHarness initial={{ kind: "role_holder", role: "owner" }} />);
    await user.click(screen.getByRole("combobox", { name: "Who" }));
    await user.click(screen.getByRole("option", { name: "The person who triggered it" }));
    expect(out()).toBe('{"kind":"actor"}');
  });

  it("picks a named person with the shared user picker", async () => {
    mockApi.on("get", "/users", [{ id: "u1", display_name: "Ada Lovelace", email: null }]);
    const user = userEvent.setup();
    render(<PersonHarness initial={{ kind: "user", user_id: "" }} />);
    await user.click(screen.getByRole("combobox", { name: "Person" }));
    await user.click(await screen.findByRole("option", { name: /Ada Lovelace/ }));
    expect(out()).toBe('{"kind":"user","user_id":"u1"}');
  });
});

function CardHarness({ initial, trigger = "card.updated", allowed }: { initial?: unknown; trigger?: string; allowed?: string[] }) {
  const [value, setValue] = useState<unknown>(initial);
  const [changes, setChanges] = useState(0);
  return (
    <>
      <CardRefInput
        value={value}
        onChange={(v) => {
          setChanges((n) => n + 1);
          setValue(v);
        }}
        offered={CARDS}
        allowed={allowed}
        triggerKind={trigger}
        relations={RELATIONS}
        hasHierarchy
        cardType="Application"
        cardNames={{}}
      />
      <output data-testid="value">{JSON.stringify(value)}</output>
      <output data-testid="changes">{changes}</output>
    </>
  );
}

describe("CardRefInput", () => {
  beforeEach(() => mockApi.reset());

  it("lists the kinds of card by trigger", async () => {
    const user = userEvent.setup();
    render(<CardHarness trigger="relation.created" />);
    await user.click(screen.getByRole("combobox", { name: "Which card" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "A named card",
      "This card",
      "Its parent",
      "A related card",
      "The other end of the triggering relation",
    ]);
  });

  it("narrows the kinds to the ones the action allows", async () => {
    const user = userEvent.setup();
    render(<CardHarness allowed={["card", "parent"]} />);
    await user.click(screen.getByRole("combobox", { name: "Which card" }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["A named card", "Its parent"]);
  });

  it("picks a named card with the card picker and sends its id", async () => {
    const user = userEvent.setup();
    render(<CardHarness initial={{ kind: "card", card_id: "" }} />);
    const picker = screen.getByRole("button", { name: "pick Card" });
    expect(picker).toHaveAttribute("data-types", "Application");
    await user.click(picker);
    expect(out()).toBe('{"kind":"card","card_id":"c1"}');
  });

  it("picks a related card by relation type", async () => {
    const user = userEvent.setup();
    render(<CardHarness initial={{ kind: "related", relation_type: "" }} />);
    await user.click(screen.getByRole("combobox", { name: "Relation" }));
    await user.click(screen.getByRole("option", { name: "uses IT Component" }));
    expect(out()).toBe('{"kind":"related","relation_type":"uses"}');
  });

  it("shows a hidden card as a neutral phrase, never to the picker, and sends nothing until it is touched", () => {
    render(<CardHarness initial={{ kind: "card", hidden: "tok1" }} />);
    expect(screen.getByText("A card you cannot see")).toBeInTheDocument();
    expect(screen.queryByText(/tok1/, { ignore: "output" })).toBeNull();
    expect(screen.queryByRole("button", { name: "pick Card" })).toBeNull();
    expect(screen.getByTestId("changes")).toHaveTextContent("0");
    expect(out()).toBe('{"kind":"card","hidden":"tok1"}');
    expect(mockApi.calls).toHaveLength(0);
  });

  it("removes a hidden card so another can be picked", async () => {
    const user = userEvent.setup();
    render(<CardHarness initial={{ kind: "card", hidden: "tok1" }} />);
    await user.click(screen.getByTestId("CancelIcon"));
    expect(out()).toBe('{"kind":"card","card_id":""}');
    expect(screen.getByRole("button", { name: "pick Card" })).toBeInTheDocument();
  });

  it("replaces a hidden card by another kind of reference", async () => {
    const user = userEvent.setup();
    render(<CardHarness initial={{ kind: "card", hidden: "tok1" }} />);
    await user.click(screen.getByRole("combobox", { name: "Which card" }));
    await user.click(screen.getByRole("option", { name: "Its parent" }));
    expect(out()).toBe('{"kind":"parent"}');
  });
});
