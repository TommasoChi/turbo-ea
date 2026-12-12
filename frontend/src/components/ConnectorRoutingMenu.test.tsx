import { fireEvent, screen } from "@testing-library/react";
import { renderWithProviders } from "@/test/render";
import ConnectorRoutingMenu from "./ConnectorRoutingMenu";
import userEvent from "@testing-library/user-event";

it("keeps routing keyboard-operable when unnamed relationship actions are disabled", async () => {
  const onSelect = vi.fn(), onOrientation = vi.fn();
  const user = userEvent.setup();
  renderWithProviders(<ConnectorRoutingMenu anchor={{ left: 20, top: 20 }} routing="straight" onSelect={onSelect} onClose={vi.fn()} nameActions={{ orientation: "horizontal", disabled: true, onOrientation, onRecenter: vi.fn() }} />, { theme: true });
  const straight = screen.getByRole("menuitemradio", { name: "Straight" });
  straight.focus();
  await user.keyboard("{ArrowDown}{Enter}");
  expect(onSelect).toHaveBeenCalledWith("orthogonal");
  expect(onOrientation).not.toHaveBeenCalled();
  expect(screen.getByRole("menuitemradio", { name: "Vertical" })).toHaveAttribute("aria-disabled", "true");
});

it("keeps BO routing unchanged and adds optional independent name actions", () => {
  const onSelect = vi.fn(),
    onClose = vi.fn(),
    onOrientation = vi.fn(),
    onRecenter = vi.fn();
  const { rerender } = renderWithProviders(
    <ConnectorRoutingMenu
      anchor={{ left: 20, top: 20 }}
      routing="orthogonal"
      onSelect={onSelect}
      onClose={onClose}
    />,
    { theme: true },
  );
  expect(screen.getAllByRole("menuitemradio")).toHaveLength(2);
  expect(screen.queryByText("Relationship name")).toBeNull();
  rerender(
    <ConnectorRoutingMenu
      anchor={{ left: 20, top: 20 }}
      routing="orthogonal"
      onSelect={onSelect}
      onClose={onClose}
      nameActions={{ orientation: "vertical", onOrientation, onRecenter }}
    />,
  );
  expect(screen.getByRole("menuitemradio", { name: "Vertical" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  fireEvent.click(screen.getByRole("menuitemradio", { name: "Horizontal" }));
  expect(onOrientation).toHaveBeenCalledWith("horizontal");
  expect(onSelect).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("menuitem", { name: "Recenter name" }));
  expect(onRecenter).toHaveBeenCalledOnce();
});
