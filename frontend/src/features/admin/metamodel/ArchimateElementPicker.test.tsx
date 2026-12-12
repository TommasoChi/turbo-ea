import { screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders, wrapWithProviders } from "@/test/render";
import type { ArchimateElementOption } from "@/types";
import ArchimateElementPicker from "./ArchimateElementPicker";

const options: ArchimateElementOption[] = [
  { key: "Device", name: "Device", layer: "technology", eligible: true },
  { key: "DataObject", name: "Company data", layer: "application", eligible: true },
  { key: "Grouping", name: "Grouping", layer: "other", eligible: false },
];
function Harness({
  initial = null,
  onChange = vi.fn(),
}: {
  initial?: string | null;
  onChange?: (value: string | null) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <ArchimateElementPicker
      options={options}
      value={value}
      label="Element"
      onChange={(next) => {
        setValue(next);
        onChange(next);
      }}
    />
  );
}
describe("ArchimateElementPicker", () => {
  it("lists eligible native elements grouped in native layer order with their drawings", async () => {
    const { user } = renderWithProviders(<Harness />);
    await user.click(screen.getByRole("combobox", { name: "Element" }));
    const listbox = await screen.findByRole("listbox");
    expect(
      within(listbox)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Company data", "Device"]);
    expect(
      [...listbox.querySelectorAll(".MuiAutocomplete-groupLabel")].map(
        (group) => group.textContent,
      ),
    ).toEqual(["Application", "Technology"]);
    expect(listbox.querySelectorAll("img")).toHaveLength(2);
  });
  it("filters by registry name and chooses by keyboard", async () => {
    const onChange = vi.fn();
    const { user } = renderWithProviders(<Harness onChange={onChange} />);
    const field = screen.getByRole("combobox", { name: "Element" });
    await user.type(field, "company");
    expect(await screen.findAllByRole("option")).toHaveLength(1);
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenLastCalledWith("DataObject");
    expect(field).toHaveValue("Company data");
    expect(field.closest(".MuiInputBase-root")?.querySelector("img")).toHaveAttribute(
      "data-archimate-element",
      "DataObject",
    );
  });
  it("clears to null and removes the selected drawing", async () => {
    const onChange = vi.fn();
    const { user } = renderWithProviders(<Harness initial="Device" onChange={onChange} />);
    const field = screen.getByRole("combobox", { name: "Element" });
    await user.clear(field);
    expect(onChange).toHaveBeenLastCalledWith(null);
    expect(field.closest(".MuiInputBase-root")?.querySelector("img")).toBeNull();
  });
  it("disables interaction and keeps an unavailable value visible without making it selectable", async () => {
    const onChange = vi.fn();
    const { rerender, user } = renderWithProviders(
      <ArchimateElementPicker
        options={options}
        value="Grouping"
        label="Element"
        onChange={onChange}
        disabled
      />,
    );
    expect(screen.getByRole("combobox")).toBeDisabled();
    rerender(
      wrapWithProviders(
        <ArchimateElementPicker
          options={options}
          value="Grouping"
          label="Element"
          onChange={onChange}
        />,
      ),
    );
    expect(screen.getByRole("combobox")).toHaveValue("Grouping");
    await user.click(screen.getByRole("combobox"));
    expect(screen.queryByRole("option", { name: "Grouping" })).toBeNull();
    expect(onChange).not.toHaveBeenCalled();
  });
});
