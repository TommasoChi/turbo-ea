/**
 * The Layered Dependency View's notation picker.
 *
 * Mounted on its own, never through `LayeredDependencyView`: React Flow cannot
 * lay out under jsdom, so anything rendered inside that view is untestable —
 * the same reason `LdvLineStyleSelect` is its own component.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import LdvNotationSelect from "./LdvNotationSelect";

describe("LdvNotationSelect", () => {
  it("offers all three notations under one labelled group and marks the current one", () => {
    render(<LdvNotationSelect value="standard" onChange={vi.fn()} />);
    expect(screen.getByText("Notation")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Notation" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Standard" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "ArchiMate 3.2" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("writes the notation names as they are, not in MUI's upper-case button text", () => {
    render(<LdvNotationSelect value="standard" onChange={vi.fn()} />);
    for (const name of ["Standard", "ArchiMate 3.2", "ArchiMate 4.0"]) {
      expect(getComputedStyle(screen.getByRole("button", { name })).textTransform).toBe("none");
    }
  });

  it("reports the notation that was picked", async () => {
    const onChange = vi.fn();
    render(<LdvNotationSelect value="standard" onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "ArchiMate 3.2" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith("archimate-3.2");
  });

  it("goes back to the standard notation", async () => {
    const onChange = vi.fn();
    render(<LdvNotationSelect value="archimate-3.2" onChange={onChange} />);
    expect(screen.getByRole("button", { name: "ArchiMate 3.2" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await userEvent.click(screen.getByRole("button", { name: "Standard" }));
    expect(onChange).toHaveBeenCalledWith("standard");
  });

  it("keeps the current notation when the active button is clicked again", async () => {
    // The group is exclusive, so MUI hands back null — but the view is always
    // drawn in some notation.
    const onChange = vi.fn();
    render(<LdvNotationSelect value="archimate-3.2" onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "ArchiMate 3.2" }));
    expect(onChange).not.toHaveBeenCalled();
  });

  it("offers the three notations, in order, each reporting its own value, from a freshly loaded module", async () => {
    // Loaded inside the test, so the module's own list of notations is the one
    // evaluated here, not a copy imported before the test ran.
    vi.resetModules();
    const { default: Fresh } = await import("./LdvNotationSelect");
    const onChange = vi.fn();
    const { unmount } = render(<Fresh value="standard" onChange={onChange} />);
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Standard",
      "ArchiMate 3.2",
      "ArchiMate 4.0",
    ]);
    expect(screen.getByRole("button", { name: "Standard" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "ArchiMate 3.2" }));
    expect(onChange).toHaveBeenLastCalledWith("archimate-3.2");
    unmount();
    render(<Fresh value="archimate-3.2" onChange={onChange} />);
    expect(screen.getByRole("button", { name: "ArchiMate 3.2" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Standard" }));
    expect(onChange).toHaveBeenLastCalledWith("standard");
    expect(onChange).toHaveBeenCalledTimes(2);
  });

  it("explains that only mapped types change", () => {
    render(<LdvNotationSelect value="standard" onChange={vi.fn()} />);
    expect(
      screen.getByText(/has an ArchiMate mapping as that ArchiMate element or relationship/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Everything else stays as it is/i)).toBeInTheDocument();
  });
});

it("offers 4.0 independently of Studio", async () => {
  const change = vi.fn();
  render(<LdvNotationSelect value="standard" onChange={change} nativeEnabled={false} />);
  expect(screen.queryByRole("button", { name: "ArchiMate 3.2" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "ArchiMate 4.0" }));
  expect(change).toHaveBeenCalledWith("archimate-4.0");
});
