import { Dialog } from "@mui/material";
import { createTheme, ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import i18n from "@/i18n";
import { makeCard } from "@/test/fixtures/metamodel";
import MassApproval from "./MassApproval";

vi.mock("@/api/client", () => ({ api: { post: vi.fn().mockResolvedValue({}) } }));
vi.mock("@/features/cards/approvalReasons", () => ({ useApprovalReasons: () => () => [] }));

beforeEach(() => {
  vi.clearAllMocks();
});

const cards = [
  makeCard({
    id: "included",
    type: "Application",
    name: "A long application name",
    approval_actions: ["reset"],
  }),
  makeCard({
    id: "excluded",
    type: "Application",
    name: "Another application",
    approval_actions: ["reset"],
  }),
  makeCard({
    id: "hidden",
    type: "Application",
    name: "Sensitive hidden name",
    approval_actions: ["reset"],
  }),
];

it.each(["ltr", "rtl"] as const)(
  "keeps the scrollable review keyboard accessible and its selections intact in %s",
  async (direction) => {
    const user = userEvent.setup();
    render(
      <ThemeProvider theme={createTheme({ direction })}>
        <Dialog open>
          <MassApproval
            cards={cards}
            actions={["reset"]}
            unavailable={new Set(["hidden"])}
            onUnavailable={vi.fn()}
            loading={false}
            onLoading={vi.fn()}
            onClose={vi.fn()}
            onComplete={vi.fn()}
          />
        </Dialog>
      </ThemeProvider>,
    );
    await user.click(screen.getByRole("combobox", { name: i18n.t("inventory:massEdit.value") }));
    await user.click(await screen.findByRole("option", { name: i18n.t("common:status.draft") }));
    const review = await screen.findByRole("region", {
      name: i18n.t("inventory:massApproval.review"),
    });
    expect(within(review).getByRole("table")).toHaveAccessibleName(
      i18n.t("inventory:massApproval.review"),
    );
    await waitFor(() => expect(screen.getByRole("combobox", { name: i18n.t("inventory:massEdit.value") })).toHaveFocus());
    await user.tab();
    expect(review).toHaveFocus();
    await user.tab();
    expect(within(review).getByRole("checkbox", { name: cards[0].name })).toHaveFocus();
    const excluded = within(review).getByRole("checkbox", { name: cards[1].name });
    await user.click(excluded);
    expect(excluded).not.toBeChecked();
    expect(screen.queryByText(cards[2].name)).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", {
        name: i18n.t("inventory:massEdit.applyToCount", { count: 1 }),
      }),
    );
    expect(
      await screen.findByRole("button", { name: i18n.t("common:actions.close") }),
    ).toBeVisible();
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("/cards/included/approval-status?action=reset");
    expect(
      screen.getByRole("region", {
        name: i18n.t("inventory:massApproval.review"),
      }),
    ).toBe(review);
    expect(screen.queryByText(cards[2].name)).not.toBeInTheDocument();
  },
);
