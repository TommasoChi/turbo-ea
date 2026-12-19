import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import TurnOnDialog from "./TurnOnDialog";

function setup(open = true) {
  const handlers = { onClose: vi.fn(), onTest: vi.fn(), onTurnOn: vi.fn() };
  render(<TurnOnDialog open={open} {...handlers} />);
  return { ...handlers, user: userEvent.setup() };
}

describe("TurnOnDialog", () => {
  it("renders nothing while closed", () => {
    setup(false);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("calls onTest from Test it first and nothing else", async () => {
    const { user, onTest, onTurnOn, onClose } = setup();
    await user.click(screen.getByRole("button", { name: "Test it first" }));
    expect([onTest.mock.calls.length, onTurnOn.mock.calls.length, onClose.mock.calls.length]).toEqual([1, 0, 0]);
  });

  it("calls onTurnOn from Turn on now and nothing else", async () => {
    const { user, onTest, onTurnOn, onClose } = setup();
    await user.click(screen.getByRole("button", { name: "Turn on now" }));
    expect([onTest.mock.calls.length, onTurnOn.mock.calls.length, onClose.mock.calls.length]).toEqual([0, 1, 0]);
  });

  it("calls onClose from Cancel and nothing else", async () => {
    const { user, onTest, onTurnOn, onClose } = setup();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect([onTest.mock.calls.length, onTurnOn.mock.calls.length, onClose.mock.calls.length]).toEqual([0, 0, 1]);
  });
});
