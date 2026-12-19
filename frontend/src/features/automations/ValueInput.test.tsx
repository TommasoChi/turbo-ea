import { useState, type ComponentProps } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/components/CardPicker", () => ({
  default: (props: {
    multiple?: boolean;
    label?: string;
    value: unknown;
    onChange: (v: unknown) => void;
  }) => {
    const card = { id: "c1", name: "Alpha", type: "Application" };
    return (
      <button
        type="button"
        data-value={JSON.stringify(props.value)}
        onClick={() => props.onChange(props.multiple ? [card] : card)}
      >
        {`pick ${props.label}`}
      </button>
    );
  },
}));
import { mockApi } from "@/test/apiMock";
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import type { TagGroup } from "@/types";
import ValueInput from "./ValueInput";

type Props = ComponentProps<typeof ValueInput>;

function Harness({ initial = "", ...rest }: Partial<Props> & { initial?: unknown; kind: Props["kind"] }) {
  const [value, setValue] = useState<unknown>(initial);
  return (
    <>
      <ValueInput cardNames={{}} tagGroups={[]} {...rest} value={value} onChange={setValue} />
      <output data-testid="value">{JSON.stringify(value)}</output>
    </>
  );
}

const out = () => screen.getByTestId("value").textContent;

const GROUPS = [
  {
    id: "g1",
    name: "Domain",
    mode: "multi",
    mandatory: false,
    tags: [
      { id: "t1", name: "Finance" },
      { id: "t2", name: "Sales" },
    ],
  },
] as unknown as TagGroup[];

describe("ValueInput", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
  });

  it("sends text as a string", async () => {
    render(<Harness kind="text" />);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Value" }), "abc");
    expect(out()).toBe('"abc"');
  });

  it("sends a number as a number, never a string", async () => {
    render(<Harness kind="number" />);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Number" }), "12.5");
    expect(out()).toBe("12.5");
  });

  it("sends a day count as a whole number", async () => {
    render(<Harness kind="int" unit="days" />);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Days" }), "7");
    expect(out()).toBe("7");
  });

  it("labels a relation count as a number of cards", async () => {
    render(<Harness kind="int" unit="count" />);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Number of cards" }), "3");
    expect(out()).toBe("3");
  });

  it("sends between as two numbers and nothing until both are set", async () => {
    const user = userEvent.setup();
    render(<Harness kind="between" />);
    await user.type(screen.getByRole("textbox", { name: "From" }), "3");
    expect(out()).toBe('""');
    await user.type(screen.getByRole("textbox", { name: "To" }), "9");
    expect(out()).toBe("[3,9]");
  });

  it("sends a boolean as a boolean", async () => {
    const user = userEvent.setup();
    render(<Harness kind="boolean" />);
    await user.click(screen.getByRole("combobox", { name: "Value" }));
    await user.click(screen.getByRole("option", { name: "Yes" }));
    expect(out()).toBe("true");
  });

  it("sends a date as YYYY-MM-DD once the field is left, through the app's DateField", () => {
    render(<Harness kind="date" />);
    const field = screen.getByLabelText("Date");
    fireEvent.focus(field);
    fireEvent.change(field, { target: { value: "2026-05-01" } });
    expect(out()).toBe('""');
    fireEvent.blur(field);
    expect(out()).toBe('"2026-05-01"');
  });

  it("clears a date the same way", () => {
    render(<Harness kind="date" initial="2026-05-01" />);
    const field = screen.getByLabelText("Date");
    expect(field).toHaveValue("2026-05-01");
    fireEvent.focus(field);
    fireEvent.change(field, { target: { value: "" } });
    fireEvent.blur(field);
    expect(out()).toBe('""');
  });

  it("picks one option by its name and sends its key", async () => {
    const user = userEvent.setup();
    render(<Harness kind="option" options={["high", "low"]} optionNames={{ high: "High", low: "Low" }} />);
    await user.click(screen.getByRole("combobox", { name: "Value" }));
    await user.click(screen.getByRole("option", { name: "Low" }));
    expect(out()).toBe('"low"');
  });

  it("picks several options and sends their keys as a list", async () => {
    const user = userEvent.setup();
    render(<Harness kind="options" initial={[]} options={["high", "low"]} optionNames={{ high: "High", low: "Low" }} />);
    await user.click(screen.getByRole("combobox", { name: "Values" }));
    await user.click(screen.getByRole("option", { name: "High" }));
    await user.click(screen.getByRole("option", { name: "Low" }));
    expect(out()).toBe('["high","low"]');
  });

  it("picks a lifecycle phase by its name", async () => {
    const user = userEvent.setup();
    render(<Harness kind="phase" />);
    await user.click(screen.getByRole("combobox", { name: "Phase" }));
    await user.click(screen.getByRole("option", { name: "Phase Out" }));
    expect(out()).toBe('"phaseOut"');
  });

  it("picks several phases as a list", async () => {
    const user = userEvent.setup();
    render(<Harness kind="phases" initial={[]} />);
    await user.click(screen.getByRole("combobox", { name: "Phases" }));
    await user.click(screen.getByRole("option", { name: "Active" }));
    expect(out()).toBe('["active"]');
  });

  it("picks a card with the card picker and sends its id", async () => {
    render(<Harness kind="card" />);
    await userEvent.setup().click(screen.getByRole("button", { name: "pick Card" }));
    expect(out()).toBe('"c1"');
  });

  it("picks several cards and sends their ids", async () => {
    render(<Harness kind="cards" initial={[]} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "pick Cards" }));
    expect(out()).toBe('["c1"]');
  });

  it("shows a hidden card as a neutral chip, never to the picker, and keeps its token", async () => {
    const user = userEvent.setup();
    render(<Harness kind="cards" initial={["hidden:tok1", "c0"]} />);
    expect(screen.getByText("A card you cannot see")).toBeInTheDocument();
    const picker = screen.getByRole("button", { name: "pick Cards" });
    expect(JSON.parse(picker.dataset.value ?? "")).toEqual([expect.objectContaining({ id: "c0" })]);
    await user.click(picker);
    expect(out()).toBe('["hidden:tok1","c1"]');
  });

  it("removes a hidden card from several, leaving the others", async () => {
    const user = userEvent.setup();
    render(<Harness kind="cards" initial={["hidden:tok1", "c0"]} />);
    await user.click(screen.getByTestId("CancelIcon"));
    expect(out()).toBe('["c0"]');
    expect(screen.queryByText("A card you cannot see")).toBeNull();
  });

  it("shows one hidden card instead of the picker until it is removed", async () => {
    const user = userEvent.setup();
    render(<Harness kind="card" initial="hidden:tok1" />);
    expect(screen.getByText("A card you cannot see")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "pick Card" })).toBeNull();
    await user.click(screen.getByTestId("CancelIcon"));
    expect(out()).toBe('""');
    expect(screen.getByRole("button", { name: "pick Card" })).toBeInTheDocument();
  });

  it("cannot remove a hidden card when read-only", () => {
    render(<Harness kind="card" initial="hidden:tok1" disabled />);
    expect(screen.getByText("A card you cannot see")).toBeInTheDocument();
    expect(screen.queryByTestId("CancelIcon")).toBeNull();
  });

  it("picks tags and sends their ids", async () => {
    const user = userEvent.setup();
    render(<Harness kind="tags" initial={[]} tagGroups={GROUPS} />);
    await user.click(screen.getByRole("combobox", { name: "Tags" }));
    await user.click(screen.getByRole("option", { name: "Sales" }));
    expect(out()).toBe('["t2"]');
  });

  it("picks one user and sends the id", async () => {
    mockApi.on("get", "/users", [{ id: "u1", display_name: "Ada Lovelace", email: null }]);
    const user = userEvent.setup();
    render(<Harness kind="user" />);
    await user.click(screen.getByRole("combobox", { name: "Person" }));
    await user.click(await screen.findByRole("option", { name: /Ada Lovelace/ }));
    expect(out()).toBe('"u1"');
  });

  it("splits a plain list on commas", async () => {
    render(<Harness kind="list" initial={[]} />);
    await userEvent.setup().type(screen.getByRole("textbox", { name: "Values, separated by commas" }), "a, b");
    expect(out()).toBe('["a","b"]');
  });

  it("shows nothing for an operator that takes no value", () => {
    render(<Harness kind="none" />);
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});
