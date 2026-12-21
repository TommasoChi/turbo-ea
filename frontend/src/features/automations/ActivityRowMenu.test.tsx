import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test/render";
import ActivityRowMenu from "./ActivityRowMenu";
import { runFixture } from "./jobFixtures";

describe("ActivityRowMenu", () => {
  it("opens the row's actions and hands the run to Details", async () => {
    const run = runFixture();
    const onDetails = vi.fn();
    const { user } = renderWithProviders(<ActivityRowMenu run={run} onDetails={onDetails} />);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    await user.click(screen.getByRole("menuitem", { name: "Open details" }));
    expect(onDetails).toHaveBeenCalledWith(run);
  });

  it("links to the card and to the rule", async () => {
    const run = runFixture({ subject_id: "c1", rule_id: "r1" });
    const { user } = renderWithProviders(<ActivityRowMenu run={run} onDetails={() => {}} />);
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.getByRole("menuitem", { name: "Open card" })).toHaveAttribute("href", "/cards/c1");
    expect(screen.getByRole("menuitem", { name: "Open rule" })).toHaveAttribute("href", "/admin/automations/rules/r1");
  });

  it("offers no card link for a run with no card", async () => {
    const { user } = renderWithProviders(<ActivityRowMenu run={runFixture({ subject_id: null })} onDetails={() => {}} />);
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.queryByRole("menuitem", { name: "Open card" })).not.toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Open rule" })).toBeInTheDocument();
  });
});
