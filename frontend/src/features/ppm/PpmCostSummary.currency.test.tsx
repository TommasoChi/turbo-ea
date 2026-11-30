/**
 * The (i) example formats its amounts through the Financials formatter, so a
 * currency with a symbol override (SAR) reads the same there as in the tiles.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider, createTheme } from "@mui/material/styles";

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));

import { hookState } from "@/test/hooks";
import PpmCostSummary from "./PpmCostSummary";

beforeEach(() => {
  hookState.reset();
});

describe("PpmCostSummary (i) example currency", () => {
  it("uses the currency symbol override of the Financials formatter", async () => {
    hookState.currency = { currency: "SAR", symbol: "SAR", loading: false };
    const user = userEvent.setup();
    render(
      <ThemeProvider theme={createTheme()}>
        <PpmCostSummary
          totals={{
            budget: { capex: 800_000, opex: 400_000, total: 1_200_000, derived: false },
            actual: { capex: 600_000, opex: 380_000, total: 980_000, derived: false },
          }}
          invoiced={0}
          completion={{ completion: 62, wbs_count: 4 }}
          descendantCount={0}
        />
      </ThemeProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Estimate at completion (EAC)" }));
    const text = (await screen.findByRole("dialog")).textContent ?? "";
    expect(text).toContain("⃁");
    expect(text).not.toContain("SAR");
  });
});
