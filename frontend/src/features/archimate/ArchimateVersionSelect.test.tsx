import { fireEvent, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test/render";
import type { ArchimateVersion } from "@/types";
import { ArchimateVersionSelect, ArchimateCatalogPending } from "./ArchimateVersionSelect";

describe("ArchimateVersionSelect", () => {
  it("separates availability from selection", async () => {
    function Form() {
      const [version, setVersion] = useState<ArchimateVersion>("3.2");
      return (
        <ArchimateVersionSelect value={version} mode="admin" busy={false} onChange={setVersion} />
      );
    }
    const { user } = renderWithProviders(<Form />);
    expect(screen.getByText("ArchiMate version")).toBeInTheDocument();
    const option32 = screen.getByRole("button", { name: "3.2" });
    expect(option32).toHaveAttribute("aria-pressed", "true");
    await user.tab();
    expect(option32).toHaveFocus();
    await user.keyboard(" ");
    expect(option32).toHaveAttribute("aria-pressed", "true");
    await user.tab();
    await user.keyboard(" ");
    expect(screen.getByRole("button", { name: "4.0" })).toHaveAttribute("aria-pressed", "true");
    expect(option32).toHaveAttribute("aria-pressed", "false");
  });
  it("explains the disabled creation option and freezes version navigation when busy", async () => {
    const change = vi.fn();
    const { rerender } = renderWithProviders(
      <ArchimateVersionSelect value="3.2" mode="create" busy={false} onChange={change} />,
    );
    expect(screen.getByText("Creating 4.0 diagrams requires the 4.0 editor.")).toBeVisible();
    expect(screen.getByRole("button", { name: "4.0" })).toBeDisabled();
    rerender(<ArchimateVersionSelect value="4.0" mode="admin" busy onChange={change} />);
    expect(screen.getByRole("button", { name: "3.2" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "3.2" }));
    expect(change).not.toHaveBeenCalled();
  });
  it("provides a localized empty preview and return action", async () => {
    const back = vi.fn();
    const { user } = renderWithProviders(<ArchimateCatalogPending onReturn={back} />);
    expect(
      screen.getByText("The 4.0 catalog is coming soon. Your 3.2 settings are unchanged."),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Back to 3.2" }));
    expect(back).toHaveBeenCalledOnce();
  });
});
