/**
 * A past-year cost write runs through the own-write tracker: the live ping
 * the backend sends back to the same user is then read as the user's own.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/api/client", () => ({
  api: { put: vi.fn(), delete: vi.fn() },
  apiErrorMessage: (e: unknown, fb: string) => (e instanceof Error ? e.message : fb),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => `$${v}` } }),
}));

import { api } from "@/api/client";
import { OwnCardWriteContext, type TrackOwnCardWrite } from "@/features/cards/ownCardWrite";
import CostHistoryEditor from "./CostHistoryEditor";

const props = {
  cardId: "erp",
  fieldKey: "costTotalAnnual",
  fieldLabel: "Total Annual Cost",
  canEdit: true,
  rows: [{ fiscal_year: 2024, field_key: "costTotalAnnual", value: 321 }],
};

function setup() {
  const order: string[] = [];
  const track: TrackOwnCardWrite = async (run) => {
    order.push("track");
    const result = await run();
    order.push("tracked");
    return result;
  };
  vi.mocked(api.put).mockImplementation(async () => {
    order.push("write");
    return undefined as never;
  });
  vi.mocked(api.delete).mockImplementation(async () => {
    order.push("write");
    return undefined as never;
  });
  const onChanged = vi.fn(() => order.push("refresh"));
  render(
    <OwnCardWriteContext.Provider value={track}>
      <CostHistoryEditor {...props} onChanged={onChanged} />
    </OwnCardWriteContext.Provider>,
  );
  return order;
}

describe("CostHistoryEditor — own writes", () => {
  it("runs the add through the tracker, then refreshes", async () => {
    const order = setup();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/fiscal year/i), "2025");
    await user.type(screen.getByLabelText(/value/i), "500");
    await user.click(screen.getByRole("button", { name: /add/i }));
    await waitFor(() => expect(order).toEqual(["track", "write", "tracked", "refresh"]));
  });

  it("runs the delete through the tracker, then refreshes", async () => {
    const order = setup();
    await userEvent.setup().click(screen.getByRole("button", { name: /delete 2024/i }));
    await waitFor(() => expect(order).toEqual(["track", "write", "tracked", "refresh"]));
  });
});
