import { describe, test, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/api/client";
import NewArchitectureObjectDialog from "./NewArchitectureObjectDialog";

vi.mock("@/api/enterpriseObjects", () => ({
  createEnterpriseObject: vi.fn(),
}));

import { createEnterpriseObject } from "@/api/enterpriseObjects";

describe("NewArchitectureObjectDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(createEnterpriseObject).mockResolvedValue({
      key: "AIModel",
      name: "AI Model",
      description: "",
      icon: "category",
      color: "#1976d2",
      layer: "strategy",
      is_standard: false,
      is_locked: false,
      is_hidden: false,
      sort_order: 0,
      card_mappings: [],
    });
  });

  test("creating a custom object posts the form and closes on success", async () => {
    const onCreated = vi.fn();
    const onClose = vi.fn();
    render(<NewArchitectureObjectDialog open onClose={onClose} onCreated={onCreated} />);

    await userEvent.type(screen.getByLabelText("Key"), "AIModel");
    await userEvent.type(screen.getByLabelText("Name"), "AI Model");
    await userEvent.click(screen.getByRole("button", { name: "Create" }));

    expect(createEnterpriseObject).toHaveBeenCalledWith(
      expect.objectContaining({ key: "AIModel", name: "AI Model" }),
    );
    expect(onCreated).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });

  test("locks a pending draft against repeated create, edits and dismissal, then retains failure for retry", async () => {
    const user = userEvent.setup();
    let reject!: (reason: unknown) => void;
    vi.mocked(createEnterpriseObject).mockImplementationOnce(() => new Promise((_resolve, fail) => { reject = fail; }));
    const props = { open: true, onClose: vi.fn(), onCreated: vi.fn() };
    const view = render(<NewArchitectureObjectDialog {...props} />);
    await user.type(screen.getByLabelText("Key"), "AIModel");
    await user.type(screen.getByLabelText("Name"), "AI Model");
    const create = screen.getByRole("button", { name: "Create" });
    act(() => { create.click(); create.click(); });
    expect(createEnterpriseObject).toHaveBeenCalledTimes(1);
    expect(create).toBeDisabled();
    expect(screen.getByLabelText("Name")).toBeDisabled();
    expect(screen.getByLabelText("Key")).toBeDisabled();
    expect(screen.getByRole("combobox")).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await user.keyboard("{Escape}");
    const backdrop = document.querySelector(".MuiDialog-container");
    expect(backdrop).not.toBeNull();
    fireEvent.mouseDown(backdrop!);
    fireEvent.click(backdrop!);
    expect(props.onClose).not.toHaveBeenCalled();
    view.rerender(<NewArchitectureObjectDialog {...props} open={false} />);
    view.rerender(<NewArchitectureObjectDialog {...props} />);
    expect(screen.getByLabelText("Name")).toHaveValue("AI Model");
    expect(screen.getByRole("button", { name: "Create" })).toBeDisabled();
    await act(async () => reject(new ApiError("Conflict", 409, "duplicate")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
    expect(screen.getByLabelText("Name")).toHaveValue("AI Model");
    expect(props.onClose).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Create" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(props.onCreated).toHaveBeenCalledOnce());
    expect(createEnterpriseObject).toHaveBeenCalledTimes(2);
    expect(props.onClose).toHaveBeenCalledOnce();
  });

  test("create button is disabled until key and name are valid", () => {
    render(<NewArchitectureObjectDialog open onClose={vi.fn()} onCreated={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Create" })).toBeDisabled();
  });

  test("create button stays disabled with an invalid key even once name is filled", async () => {
    render(<NewArchitectureObjectDialog open onClose={vi.fn()} onCreated={vi.fn()} />);

    await userEvent.type(screen.getByLabelText("Name"), "Bad Key Object");
    // KeyInput auto-strips invalid characters, so type a key starting with a
    // digit directly via the underlying input to exercise `isValidKey`'s
    // rejection path rather than the coercion path.
    const keyInput = screen.getByLabelText("Key") as HTMLInputElement;
    await userEvent.type(keyInput, "1bad");

    expect(screen.getByRole("button", { name: "Create" })).toBeDisabled();
  });

  test("defaults the layer select to a standard layer, never Other", () => {
    render(<NewArchitectureObjectDialog open onClose={vi.fn()} onCreated={vi.fn()} />);
    expect(screen.queryByText("Other")).not.toBeInTheDocument();
  });

  test("cancel closes without creating", async () => {
    const onClose = vi.fn();
    render(<NewArchitectureObjectDialog open onClose={onClose} onCreated={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(onClose).toHaveBeenCalled();
    expect(createEnterpriseObject).not.toHaveBeenCalled();
  });
  test("blocks a retained creation draft after permission loss", async () => {
    const props = { open: true, onClose: vi.fn(), onCreated: vi.fn() };
    const view = render(<NewArchitectureObjectDialog {...props} />);
    await userEvent.type(screen.getByLabelText("Key"), "Custom");
    await userEvent.type(screen.getByLabelText("Name"), "Custom draft");
    view.rerender(<NewArchitectureObjectDialog {...props} canEdit={false} />);
    expect(screen.getByRole("button", { name: "Create" })).toBeDisabled();
    expect(screen.getByLabelText("Name")).toHaveValue("Custom draft");
    expect(screen.getByLabelText("Name")).toBeDisabled();
    expect(createEnterpriseObject).not.toHaveBeenCalled();
  });

});
