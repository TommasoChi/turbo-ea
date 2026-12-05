import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import CostHistorySection from "./CostHistorySection";
import { manualCostFields } from "./cardDetailUtils";
import type { FieldDef } from "@/types";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), put: vi.fn(), delete: vi.fn() },
  isAbortError: () => false,
  apiErrorMessage: (e: unknown, fb: string) => (e instanceof Error ? e.message : fb),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => `$${v}` } }),
}));
import { api } from "@/api/client";

const f = (key: string, extra: Partial<FieldDef> = {}) =>
  ({ key, label: key, type: "cost", ...extra }) as FieldDef;

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.get).mockResolvedValue({
    rows: [{ fiscal_year: 2024, field_key: "plan", value: 77 }],
  } as never);
});

describe("manualCostFields", () => {
  it("keeps only cost fields typed by hand", () => {
    const fields = [
      f("plan"),
      f("costBudget"),
      f("calc"),
      f("locked", { readonly: true }),
      f("ext", { ext_locked: true }),
      f("hidden"),
      f("note", { type: "text" }),
    ];
    const keys = manualCostFields(fields, ["costBudget", "calc"], new Set(["hidden"])).map((x) => x.key);
    expect(keys).toEqual(["plan"]);
  });
});

describe("CostHistorySection", () => {
  it("renders nothing without a field", () => {
    const { container } = render(<CostHistorySection cardId="c" fields={[]} canEdit />);
    expect(container).toBeEmptyDOMElement();
  });

  it("is collapsed and loads nothing until opened, then shows each field", async () => {
    const user = userEvent.setup();
    render(<CostHistorySection cardId="c" fields={[f("plan", { label: "Planned cost" })]} canEdit />);
    expect(api.get).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /history by fiscal year/i }));
    expect(await screen.findByText("$77")).toBeInTheDocument();
    expect(screen.getByText("Planned cost")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/cards/c/cost-history", expect.anything());
  });

  it("loads the history once for all its fields", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({
      rows: [
        { fiscal_year: 2024, field_key: "plan", value: 77 },
        { fiscal_year: 2023, field_key: "other", value: 5 },
      ],
    } as never);
    render(<CostHistorySection cardId="c" fields={[f("plan"), f("other"), f("third")]} canEdit />);
    await user.click(screen.getByRole("button", { name: /history by fiscal year/i }));
    expect(await screen.findByText("$77")).toBeInTheDocument();
    expect(screen.getByText("$5")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledTimes(1);
  });

  it("shows the error when the history cannot be loaded", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockRejectedValue(new Error("boom"));
    render(<CostHistorySection cardId="c" fields={[f("plan")]} canEdit />);
    await user.click(screen.getByRole("button", { name: /history by fiscal year/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not load the cost history/i);
  });

  it("re-fetches once when the live refresh key moves", async () => {
    const user = userEvent.setup();
    const fields = [f("plan"), f("other")];
    const { rerender } = render(<CostHistorySection cardId="c" fields={fields} canEdit refreshKey={0} />);
    await user.click(screen.getByRole("button", { name: /history by fiscal year/i }));
    await screen.findByText("$77");
    rerender(<CostHistorySection cardId="c" fields={fields} canEdit refreshKey={1} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
  });
});
