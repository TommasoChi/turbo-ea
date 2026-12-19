import { useState } from "react";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import type { AutomationConditionGroup, AutomationVocabulary } from "@/types";
import ConditionBuilder from "./ConditionBuilder";
import { vocabularyFixture } from "./vocabularyFixture";

const NAMES = {
  fieldNames: { name: "the name", data_quality: "the data quality", tags: "the tags" },
  optionNames: {},
  tagNames: {},
  userNames: {},
  cardNames: {},
};

function Harness({
  initial = { mode: "all", members: [] },
  vocabulary = vocabularyFixture,
  trigger = "card.updated",
}: {
  initial?: AutomationConditionGroup;
  vocabulary?: AutomationVocabulary;
  trigger?: string;
}) {
  const [group, setGroup] = useState(initial);
  return (
    <>
      <ConditionBuilder
        group={group}
        vocabulary={vocabulary}
        names={NAMES}
        tagGroups={[]}
        triggerKind={trigger}
        onChange={setGroup}
      />
      <output data-testid="group">{JSON.stringify(group)}</output>
    </>
  );
}

const group = () => JSON.parse(screen.getByTestId("group").textContent ?? "") as AutomationConditionGroup;

describe("ConditionBuilder", () => {
  it("adds a row with nothing chosen yet", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Add condition" }));
    expect(group().members).toEqual([{ field: "", op: "", value: "" }]);
    expect(screen.getByRole("combobox", { name: "Field" })).toBeInTheDocument();
  });

  it("picks a field by its name, takes its first operator and keeps the typed value", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Add condition" }));
    await user.click(screen.getByRole("combobox", { name: "Field" }));
    await user.click(screen.getByRole("option", { name: "the name" }));
    await user.type(screen.getByRole("textbox", { name: "Value" }), "x");
    expect(group().members).toEqual([{ field: "name", op: "is", value: "x" }]);
  });

  it("still offers a cost field as a condition field", async () => {
    const user = userEvent.setup();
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
    render(
      <ConditionBuilder
        group={{ mode: "all", members: [{ field: "", op: "", value: "" }] }}
        vocabulary={vocabulary}
        names={{ ...NAMES, fieldNames: { ...NAMES.fieldNames, "attributes.costTotalAnnual": "Annual cost" } }}
        tagGroups={[]}
        triggerKind="card.updated"
        onChange={() => {}}
      />,
    );
    await user.click(screen.getByRole("combobox", { name: "Field" }));
    expect(screen.getByRole("option", { name: "Annual cost" })).toBeInTheDocument();
  });

  it("lists the operators of the field's type from the vocabulary", async () => {
    const user = userEvent.setup();
    render(
      <Harness initial={{ mode: "all", members: [{ field: "data_quality", op: "eq", value: 1 }] }} />,
    );
    await user.click(screen.getByRole("combobox", { name: "Comparison" }));
    expect(screen.getByRole("option", { name: "is between" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "contains" })).toBeNull();
  });

  it("clears the value when the operator changes the kind of value", async () => {
    const user = userEvent.setup();
    render(
      <Harness initial={{ mode: "all", members: [{ field: "data_quality", op: "eq", value: 5 }] }} />,
    );
    await user.click(screen.getByRole("combobox", { name: "Comparison" }));
    await user.click(screen.getByRole("option", { name: "is between" }));
    expect(group().members).toEqual([{ field: "data_quality", op: "between", value: "" }]);
  });

  it("switches the group between all and any", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Any" }));
    expect(group().mode).toBe("any");
  });

  it("adds one nested group, with no group button of its own", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Add group" }));
    expect(group().members).toEqual([{ mode: "all", members: [] }]);
    const nested = screen.getByRole("group", { name: "Nested conditions" });
    expect(within(nested).getByRole("button", { name: "Add condition" })).toBeInTheDocument();
    expect(within(nested).queryByRole("button", { name: "Add group" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Add group" })).toHaveLength(1);
  });

  it("restores a deleted row with Undo", async () => {
    const user = userEvent.setup();
    render(
      <Harness initial={{ mode: "all", members: [{ field: "name", op: "is", value: "keep me" }] }} />,
    );
    await user.click(screen.getByRole("button", { name: "Remove condition" }));
    expect(group().members).toEqual([]);
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(group().members).toEqual([{ field: "name", op: "is", value: "keep me" }]);
  });

  it("shows each row's own bounds after the first of two same-field rows is removed, and after Undo", async () => {
    const user = userEvent.setup();
    const between = (a: number, b: number) => ({ field: "data_quality", op: "between", value: [a, b] });
    render(<Harness initial={{ mode: "all", members: [between(1, 2), between(5, 9)] }} />);
    await user.click(screen.getAllByRole("button", { name: "Remove condition" })[0]);
    expect(screen.getByRole("textbox", { name: "From" })).toHaveValue("5");
    expect(screen.getByRole("textbox", { name: "To" })).toHaveValue("9");
    expect(group().members).toEqual([between(5, 9)]);
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(screen.getAllByRole("textbox", { name: "From" }).map((e) => (e as HTMLInputElement).value)).toEqual(["1", "5"]);
    expect(screen.getAllByRole("textbox", { name: "To" }).map((e) => (e as HTMLInputElement).value)).toEqual(["2", "9"]);
  });

  it("shows each row's own list after the first of two same-field rows is removed", async () => {
    const user = userEvent.setup();
    const list = (v: string[]) => ({ field: "name", op: "is_one_of", value: v });
    render(<Harness initial={{ mode: "all", members: [list(["a", "b"]), list(["c"])] }} />);
    await user.click(screen.getAllByRole("button", { name: "Remove condition" })[0]);
    expect(screen.getByRole("textbox", { name: "Values, separated by commas" })).toHaveValue("c");
  });

  it("puts back only the removed row, keeping edits made after the removal", async () => {
    const user = userEvent.setup();
    const row = (v: string) => ({ field: "name", op: "is", value: v });
    render(<Harness initial={{ mode: "all", members: [row("a"), row("b")] }} />);
    await user.click(screen.getAllByRole("button", { name: "Remove condition" })[0]);
    await user.type(screen.getByRole("textbox", { name: "Value" }), "!");
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(group().members).toEqual([row("a"), row("b!")]);
  });

  it("puts a removed nested row back into its own group", async () => {
    const user = userEvent.setup();
    const row = { field: "name", op: "is", value: "inner" };
    render(
      <Harness
        initial={{ mode: "all", members: [{ field: "name", op: "is", value: "outer" }, { mode: "any", members: [row] }] }}
      />,
    );
    const nested = screen.getByRole("group", { name: "Nested conditions" });
    await user.click(within(nested).getByRole("button", { name: "Remove condition" }));
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(group().members[1]).toEqual({ mode: "any", members: [row] });
  });

  it("moves focus to the next row's first control after a removal, and to Add condition when none is left", async () => {
    const user = userEvent.setup();
    const row = (v: string) => ({ field: "name", op: "is", value: v });
    render(<Harness initial={{ mode: "all", members: [row("a"), row("b")] }} />);
    await user.click(screen.getAllByRole("button", { name: "Remove condition" })[0]);
    expect(screen.getByRole("combobox", { name: "Field" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Remove condition" }));
    expect(screen.getByRole("button", { name: "Add condition" })).toHaveFocus();
  });

  it("puts a removed row back into its own group when an empty row is removed after it", async () => {
    const user = userEvent.setup();
    const x = { field: "name", op: "is", value: "x" };
    const y = { field: "name", op: "is", value: "y" };
    render(
      <Harness
        initial={{
          mode: "all",
          members: [
            { field: "name", op: "is", value: "a" },
            { field: "", op: "", value: "" },
            { mode: "all", members: [x] },
            { mode: "any", members: [y] },
          ],
        }}
      />,
    );
    await user.click(within(screen.getAllByRole("group", { name: "Nested conditions" })[0]).getByRole("button", { name: "Remove condition" }));
    await user.click(screen.getAllByRole("button", { name: "Remove condition" })[1]);
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(group().members.slice(1)).toEqual([
      { mode: "all", members: [x] },
      { mode: "any", members: [y] },
    ]);
  });

  it("keeps Undo on offer for at least ten seconds", () => {
    vi.useFakeTimers();
    try {
      render(<Harness initial={{ mode: "all", members: [{ field: "name", op: "is", value: "a" }] }} />);
      fireEvent.click(screen.getByRole("button", { name: "Remove condition" }));
      act(() => {
        vi.advanceTimersByTime(10000);
      });
      expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("deletes an untouched row without a snackbar", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ mode: "all", members: [{ field: "", op: "", value: "" }] }} />);
    await user.click(screen.getByRole("button", { name: "Remove condition" }));
    expect(group().members).toEqual([]);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("stops adding at the member limit the vocabulary gives", () => {
    const vocabulary = { ...vocabularyFixture, limits: { ...vocabularyFixture.limits, max_members: 2 } };
    const members = [
      { field: "name", op: "is", value: "a" },
      { field: "name", op: "is", value: "b" },
    ];
    render(<Harness vocabulary={vocabulary} initial={{ mode: "all", members }} />);
    expect(screen.getByRole("button", { name: "Add condition" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Add group" })).toBeDisabled();
    expect(screen.getByText("A group holds at most 2 conditions.")).toBeInTheDocument();
  });

  it("holds 50 conditions at most with the server's default limit", () => {
    const members = Array.from({ length: 50 }, () => ({ field: "", op: "", value: "" }));
    render(<Harness initial={{ mode: "all", members }} />);
    expect(screen.getByRole("button", { name: "Add condition" })).toBeDisabled();
  });

  it("offers a watched change only when the rule starts on an update", async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <Harness initial={{ mode: "all", members: [{ field: "", op: "", value: "" }] }} />,
    );
    await user.click(screen.getByRole("combobox", { name: "Field" }));
    expect(screen.getByRole("option", { name: "the change of the name" })).toBeInTheDocument();
    unmount();
    render(
      <Harness trigger="card.created" initial={{ mode: "all", members: [{ field: "", op: "", value: "" }] }} />,
    );
    await user.click(screen.getByRole("combobox", { name: "Field" }));
    expect(screen.queryByRole("option", { name: "the change of the name" })).toBeNull();
  });
});
