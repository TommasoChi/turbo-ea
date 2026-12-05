import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import CostHistoryEditor from "./CostHistoryEditor";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), put: vi.fn(), delete: vi.fn() },
  isAbortError: () => false,
  apiErrorMessage: (e: unknown, fb: string) => (e instanceof Error ? e.message : fb),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => `$${v}` } }),
}));
import { api } from "@/api/client";

const rows = [
  { fiscal_year: 2024, field_key: "costTotalAnnual", value: 321 },
  { fiscal_year: 2024, field_key: "otherCost", value: 9 },
];
const onChanged = vi.fn();
const props = {
  cardId: "erp",
  fieldKey: "costTotalAnnual",
  fieldLabel: "Total Annual Cost",
  canEdit: true,
  rows,
  onChanged,
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.put).mockResolvedValue({ fiscal_year: 2025, field_key: "costTotalAnnual", value: 500 } as never);
});

describe("CostHistoryEditor", () => {
  it("lists only the saved years of its own field", async () => {
    render(<CostHistoryEditor {...props} />);
    expect(await screen.findByText("2024")).toBeInTheDocument();
    expect(screen.getByText("$321")).toBeInTheDocument();
    expect(screen.queryByText("$9")).not.toBeInTheDocument();
  });

  it("adds a year via the API and asks the section to reload", async () => {
    const user = userEvent.setup();
    render(<CostHistoryEditor {...props} />);
    await screen.findByText("2024");
    await user.type(screen.getByLabelText(/fiscal year/i), "2025");
    await user.type(screen.getByLabelText(/value/i), "500");
    await user.click(screen.getByRole("button", { name: /add/i }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("/cards/erp/cost-history", {
        fiscal_year: 2025,
        field_key: "costTotalAnnual",
        value: 500,
      }),
    );
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
  });

  it("deletes a year via the API and asks the section to reload", async () => {
    const user = userEvent.setup();
    render(<CostHistoryEditor {...props} />);
    await screen.findByText("2024");
    await user.click(screen.getByRole("button", { name: /delete 2024/i }));
    await waitFor(() =>
      expect(api.delete).toHaveBeenCalledWith("/cards/erp/cost-history/2024/costTotalAnnual"),
    );
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
  });

  it("is read-only without edit permission", async () => {
    render(<CostHistoryEditor {...props} canEdit={false} />);
    await screen.findByText("2024");
    expect(screen.queryByRole("button", { name: /add/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /delete 2024/i })).not.toBeInTheDocument();
  });

  it("shows the server's error when a write fails", async () => {
    vi.mocked(api.put).mockRejectedValue(new Error("fiscal_year must be between 2021 and 2027"));
    const user = userEvent.setup();
    render(<CostHistoryEditor {...props} />);
    await screen.findByText("2024");
    await user.type(screen.getByLabelText(/fiscal year/i), "1999");
    await user.type(screen.getByLabelText(/value/i), "5");
    await user.click(screen.getByRole("button", { name: /add/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("fiscal_year must be between");
    expect(onChanged).not.toHaveBeenCalled();
  });
});
