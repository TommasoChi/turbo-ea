import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "@/test/render";
import { DiagramEditorHeader } from "./DiagramEditorToolbar";

describe("DiagramEditorHeader", () => {
  it("keeps the title and accessory together ahead of the flexible space", () => {
    renderWithProviders(
      <DiagramEditorHeader title="Order management" titleAccessory={<span>ArchiMate 3.2</span>}>
        <button>Sync</button>
      </DiagramEditorHeader>,
      { theme: true },
    );
    const title = screen.getByRole("heading", { name: "Order management" });
    const badge = screen.getByText("ArchiMate 3.2");
    expect(title.parentElement).toBe(badge.parentElement);
    expect(title.parentElement).not.toBe(screen.getByRole("banner"));
    expect(within(title.parentElement!).queryByRole("button")).not.toBeInTheDocument();
    expect(getComputedStyle(title).flexGrow).toBe("0");
    expect(getComputedStyle(title.parentElement!).flexWrap).toBe("wrap");
    expect(getComputedStyle(title.parentElement!).minWidth).toBe("0");
  });

  it("preserves callers without a title accessory", () => {
    renderWithProviders(
      <DiagramEditorHeader title="Existing editor">
        <button>Save</button>
      </DiagramEditorHeader>,
      { theme: true },
    );
    const header = screen.getByRole("banner");
    expect(screen.getByRole("heading", { name: "Existing editor" }).parentElement).toBe(header);
    expect(within(header).getByRole("button", { name: "Save" })).toBeVisible();
  });
});
