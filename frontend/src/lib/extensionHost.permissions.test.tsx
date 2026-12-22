import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { isCostItemType } from "@/lib/costItems";
import { isLicenseType } from "@/lib/licenses";
import { mockApi } from "@/test/apiMock";
import LicensingSection from "@/features/cards/sections/LicensingSection";
import type { CardLicensesResponse } from "@/types";
import { installResizeObserver } from "@/test/dom";
import { ExtensionFieldEditor, ExtensionFieldValue } from "./extensionHost";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useLicenseCatalogue", () => ({
  useLicenseCatalogue: () => ({
    metrics: [{ key: "users", label: "Users", types: [{ key: "seat", label: "Seat" }] }],
    loading: false,
    failed: false,
  }),
}));

const budget = { key: "budget", label: "Budget", type: "cost" };
const access = ["none", "view", "edit"] as const;

let restore: ReturnType<typeof installResizeObserver>;
beforeEach(() => {
  mockApi.reset();
  restore = installResizeObserver();
});
afterEach(() => restore());

const cases = ["Application", "ITComponent"].flatMap((type) =>
  access.flatMap((costs) => access.map((licenses) => ({ type, costs, licenses }))),
);

describe("UI SDK 1.48 and the card licence API", () => {
  it.each(cases)("$type with cost access $costs and licence access $licenses", async ({ type, costs, licenses }) => {
    const cardId = `test-${type}`;
    const path = `/cards/${cardId}/licenses`;
    const response: CardLicensesResponse = {
      can_edit: licenses === "edit",
      years: [{
        fiscal_year: 2026,
        is_current: true,
        is_forecast: false,
        confirmed: true,
        fallback_from: null,
        metrics: [],
        status: null,
      }],
    };
    if (licenses === "none") mockApi.fail("get", path, 403);
    else mockApi.on("get", path, response);
    expect(isCostItemType(type)).toBe(true);
    expect(isLicenseType(type)).toBe(true);
    const onChange = vi.fn();
    const canViewCosts = costs !== "none";
    render(
      <>
        <ExtensionFieldValue
          field={budget}
          value={45}
          currencyFmt={{ format: (v) => `EUR ${v}` }}
          canViewCosts={canViewCosts}
        />
        <ExtensionFieldEditor
          field={budget}
          value={45}
          onChange={onChange}
          canViewCosts={canViewCosts}
          canEditCosts={costs === "edit"}
        />
        <LicensingSection cardId={cardId} />
      </>,
    );
    const control = await screen.findByLabelText("Budget");
    expect(await screen.findByText(canViewCosts ? "EUR 45" : "—")).toBeInTheDocument();
    if (canViewCosts) expect(control).toHaveValue(45);
    else expect(screen.queryByDisplayValue("45")).not.toBeInTheDocument();
    if (costs === "edit") {
      expect(control).toBeEnabled();
      fireEvent.change(control, { target: { value: "62" } });
      expect(onChange).toHaveBeenCalledWith(62);
    } else {
      expect(control).toBeDisabled();
    }
    expect(mockApi.callsOf("get", path)).toHaveLength(1);
    if (licenses === "none") expect(screen.queryByText("Licensing")).not.toBeInTheDocument();
    else expect(await screen.findByText("Licensing")).toBeInTheDocument();
    expect(Boolean(screen.queryByRole("button", { name: /Add license/ }))).toBe(licenses === "edit");
    expect(mockApi.callsOf("put", /licenses/)).toHaveLength(0);
  });
});
