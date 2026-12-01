import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));

import { mockApi } from "@/test/apiMock";
import InitiativeFinancialSummary from "./InitiativeFinancialSummary";

const PATH = "/ppm/initiatives/i1/financials";
const side = (total: string, derived: boolean) => ({ capex: "0", opex: "0", total, derived });

beforeEach(() => mockApi.reset());

describe("InitiativeFinancialSummary", () => {
  it("draws one Total bar from card_comparison with its percentage and derived flags", async () => {
    mockApi.on("get", PATH, {
      initiative_id: "i1",
      card_comparison: {
        budget: side("100", false),
        actual: side("70", true),
        erp: side("0", false),
      },
    });
    render(<InitiativeFinancialSummary initiativeId="i1" revision={0} />);
    expect(await screen.findByText("Total")).toBeInTheDocument();
    const bar = screen.getAllByRole("progressbar")[0];
    expect(bar).toHaveAttribute("aria-valuenow", "70");
    expect(bar).toHaveAttribute("data-derived-actual", "true");
    expect(bar).not.toHaveAttribute("data-derived-budget");
    expect(screen.getByText(/\(70%\)/)).toBeInTheDocument();
  });

  it("draws the ERP bar against the budget from comparison.erp", async () => {
    mockApi.on("get", PATH, {
      initiative_id: "i1",
      card_comparison: {
        budget: side("200", false),
        actual: side("70", false),
        erp: side("50", false),
      },
    });
    render(<InitiativeFinancialSummary initiativeId="i1" revision={0} />);
    expect(await screen.findByText("ERP")).toBeInTheDocument();
    const bars = screen.getAllByRole("progressbar");
    expect(bars).toHaveLength(2);
    expect(bars[1]).toHaveAttribute("aria-valuenow", "25");
    expect(bars[1]).not.toHaveAttribute("data-derived-actual");
    expect(screen.getByText(/\(25%\)/)).toBeInTheDocument();
  });

  it("marks the ERP bar derived when the ERP comes from child initiatives", async () => {
    mockApi.on("get", PATH, {
      initiative_id: "i1",
      card_comparison: {
        budget: side("200", false),
        actual: side("70", false),
        erp: side("40", true),
      },
    });
    render(<InitiativeFinancialSummary initiativeId="i1" revision={0} />);
    expect(await screen.findByText("ERP")).toBeInTheDocument();
    const bars = screen.getAllByRole("progressbar");
    expect(bars[1]).toHaveAttribute("aria-valuenow", "20");
    expect(bars[1]).toHaveAttribute("data-derived-actual", "true");
  });

  it("draws nothing when the reader has no comparison", async () => {
    mockApi.on("get", PATH, { initiative_id: "i1", card_comparison: null });
    const { container } = render(<InitiativeFinancialSummary initiativeId="i1" revision={0} />);
    await waitFor(() => expect(mockApi.callsOf("get", PATH)).toHaveLength(1));
    expect(container).toBeEmptyDOMElement();
  });

  it("draws nothing when the request fails", async () => {
    mockApi.fail("get", PATH, 500);
    const { container } = render(<InitiativeFinancialSummary initiativeId="i1" revision={0} />);
    await waitFor(() => expect(mockApi.callsOf("get", PATH)).toHaveLength(1));
    expect(container).toBeEmptyDOMElement();
  });
});
