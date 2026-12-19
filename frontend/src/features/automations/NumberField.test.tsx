import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import NumberField from "./NumberField";

/** The parent keeps the number, as every form does; a field with no echo snaps back to the held value. */
function Held({ onChange, ...rest }: Omit<Parameters<typeof NumberField>[0], "value">) {
  const [v, setV] = useState<number | "">("");
  return (
    <NumberField
      {...rest}
      value={v}
      onChange={(n) => {
        setV(n);
        onChange(n);
      }}
    />
  );
}

describe("NumberField", () => {
  it("sends up the parsed number and keeps the text as typed", async () => {
    const onChange = vi.fn();
    render(<Held label="Days" onChange={onChange} />);
    await userEvent.type(screen.getByRole("textbox", { name: "Days" }), "1.");
    expect(onChange).toHaveBeenLastCalledWith(1);
    expect(screen.getByRole("textbox", { name: "Days" })).toHaveValue("1.");
  });

  it("sends an empty value, and marks the field, for text that is not in range or not an integer", async () => {
    const onChange = vi.fn();
    render(<Held label="Days" onChange={onChange} integer min={0} max={10} />);
    const box = screen.getByRole("textbox", { name: "Days" });
    for (const text of ["abc", "2.5", "11", "-1"]) {
      await userEvent.clear(box);
      await userEvent.type(box, text);
      expect(onChange).toHaveBeenLastCalledWith("");
      expect(box).toBeInvalid();
    }
  });

  it("replaces the text when the number is set from outside", async () => {
    function Harness() {
      const [v, setV] = useState<number | "">(5);
      return (
        <>
          <NumberField label="Days" value={v} onChange={setV} />
          <button type="button" onClick={() => setV(9)}>
            reset
          </button>
        </>
      );
    }
    render(<Harness />);
    expect(screen.getByRole("textbox", { name: "Days" })).toHaveValue("5");
    await userEvent.click(screen.getByRole("button", { name: "reset" }));
    expect(screen.getByRole("textbox", { name: "Days" })).toHaveValue("9");
  });

  it("puts the held number back on blur only when asked to", async () => {
    const { rerender } = render(<NumberField label="Days" value={7} onChange={() => {}} restoreOnBlur />);
    const box = screen.getByRole("textbox", { name: "Days" });
    await userEvent.clear(box);
    await userEvent.tab();
    expect(box).toHaveValue("7");
    rerender(<NumberField label="Days" value={7} onChange={() => {}} />);
    await userEvent.clear(box);
    await userEvent.tab();
    expect(box).toHaveValue("");
  });
});
