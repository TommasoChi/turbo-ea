import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test/render";
import AppearanceControls from "./AppearanceControls";
import type { ItemInfo } from "./engine/ArchimateEngine";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";

const object: ItemInfo = {
  id: "n",
  kind: "element",
  type: "ApplicationComponent",
  name: "Example",
  documentation: "",
  cardId: "card",
  properties: [],
};

it("shows effective note alignment and native default colours instead of black", () => {
  renderWithProviders(<AppearanceControls info={{ ...object, kind: "note", type: "Note" }} ids={["n"]} onPatch={vi.fn()} />, { theme: true });
  expect(screen.getByRole("button", { name: "Left" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByLabelText("Border colour")).toHaveValue(ARCHIMATE_LAYER_COLORS.other.stroke);
  expect(screen.getByLabelText("Text colour")).toHaveValue(ARCHIMATE_TEXT_COLOR);
});

it("represents mixed line colours explicitly instead of showing the first selected colour", () => {
  const items: ItemInfo[] = [
    { ...object, id: "a", kind: "relationship", type: "Serving", lineColor: { r: 12, g: 34, b: 56 } },
    { ...object, id: "b", kind: "relationship", type: "Serving", lineColor: { r: 65, g: 43, b: 21 } },
  ];
  renderWithProviders(<AppearanceControls info={null} items={items} ids={["a", "b"]} onPatch={vi.fn()} />, { theme: true });
  expect(screen.getByLabelText("Line colour")).toHaveAttribute("data-mixed", "true");
  expect(screen.getByLabelText("Line colour")).toBeVisible();
  expect(screen.getByText("Mixed")).toBeVisible();
});

it("leaves different selected font sizes intact when their untouched field loses focus", async () => {
  const onPatch = vi.fn();
  const user = userEvent.setup();
  const items = [{ ...object, id: "a", appearance: { size: 14 } }, { ...object, id: "b", appearance: { size: 28 } }];
  renderWithProviders(<AppearanceControls info={null} items={items} ids={["a", "b"]} onPatch={onPatch} />, { theme: true });
  await user.click(screen.getByRole("spinbutton"));
  await user.tab();
  expect(onPatch).not.toHaveBeenCalled();
});

it("shows mixed orientation for multiple relationships and applies only the chosen field", async () => {
  const onPatch = vi.fn();
  const user = userEvent.setup();
  const items: ItemInfo[] = [
    {
      ...object,
      id: "a",
      kind: "relationship",
      type: "Serving",
      appearance: { orientation: "horizontal", dx: 30 },
    },
    {
      ...object,
      id: "b",
      kind: "relationship",
      type: "Serving",
      appearance: { orientation: "vertical", dy: -20 },
    },
  ];
  renderWithProviders(
    <AppearanceControls info={null} items={items} ids={["a", "b"]} onPatch={onPatch} />,
    { theme: true },
  );
  expect(screen.getByRole("button", { name: "Horizontal" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  expect(screen.getByRole("button", { name: "Vertical" })).toHaveAttribute("aria-pressed", "false");
  await user.click(screen.getByRole("button", { name: "Vertical" }));
  expect(onPatch).toHaveBeenLastCalledWith(["a", "b"], { orientation: "vertical" });
});

it("patches one text control at a time, validates integer size and clears an individual colour", async () => {
  const onPatch = vi.fn(),
    onReset = vi.fn();
  const user = userEvent.setup();
  renderWithProviders(
    <AppearanceControls info={{ ...object, appearance: { size: 14 } }} ids={["n", "other"]} onPatch={onPatch} onReset={onReset} />,
    { theme: true },
  );
  await user.click(screen.getByRole("combobox", { name: "Font" }));
  await user.click(screen.getByRole("option", { name: "Georgia" }));
  expect(onPatch).toHaveBeenLastCalledWith(["n", "other"], { font: "Georgia" });
  fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "28" } });
  fireEvent.blur(screen.getByRole("spinbutton"));
  expect(onPatch).toHaveBeenLastCalledWith(["n", "other"], { size: 28 });
  onPatch.mockClear();
  fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "28.5" } });
  fireEvent.blur(screen.getByRole("spinbutton"));
  expect(onPatch).not.toHaveBeenCalled();
  fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
  fireEvent.blur(screen.getByRole("spinbutton"));
  expect(onPatch).toHaveBeenLastCalledWith(["n", "other"], { size: null });
  await user.click(screen.getByRole("button", { name: "Reset Text colour" }));
  expect(onPatch).toHaveBeenLastCalledWith(["n", "other"], { color: null });
  await user.click(screen.getByRole("button", { name: "Bottom" }));
  expect(onPatch).toHaveBeenLastCalledWith(["n", "other"], { vertical: "bottom" });
  await user.click(screen.getByRole("button", { name: "Reset style" }));
  expect(onReset).toHaveBeenCalledWith(["n", "other"]);
});

it("disables unnamed relation actions, disables formatting and omits text controls on junctions", () => {
  const onPatch = vi.fn();
  const { rerender } = renderWithProviders(
    <AppearanceControls
      info={{ ...object, kind: "relationship", type: "Serving", name: "" }}
      ids={["n"]}
      onPatch={onPatch}
    />,
    { theme: true },
  );
  expect(screen.getByRole("button", { name: "Vertical" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Recenter name" })).toBeDisabled();
  rerender(<AppearanceControls info={object} ids={["n"]} onPatch={onPatch} disabled />);
  expect(screen.getByRole("spinbutton")).toBeDisabled();
  expect(screen.getByRole("button", { name: "Right" })).toBeDisabled();
  rerender(
    <AppearanceControls info={{ ...object, type: "AndJunction" }} ids={["n"]} onPatch={onPatch} />,
  );
  expect(screen.queryByRole("spinbutton")).toBeNull();
});
