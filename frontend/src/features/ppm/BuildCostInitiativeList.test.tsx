import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchCardsByIds } from "@/api/cardsByIds";
import { makeCard, makeCardType, makeField, makeSection } from "@/test/fixtures/metamodel";
import { hookState, withMetamodel } from "@/test/hooks";
import { renderWithProviders } from "@/test/render";
import type { BuildCostInitiative, BuildCostRow } from "@/types";
import BuildCostInitiativeList from "./BuildCostInitiativeList";

vi.mock("@/api/cardsByIds", () => ({ fetchCardsByIds: vi.fn() }));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));

const fetchCards = vi.mocked(fetchCardsByIds);

const FIELDS = [
  makeField({ key: "projectID", label: "Project ID", type: "text" }),
  makeField({ key: "startDate", label: "Start Date", type: "date" }),
  makeField({ key: "endDate", label: "End Date", type: "date" }),
  makeField({ key: "actualStart", label: "Actual Start", type: "date" }),
  makeField({ key: "actualEnd", label: "Actual End", type: "date" }),
];

const ini = (id: string, name: string): BuildCostInitiative => ({
  id,
  name,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: 0,
  undated_erp: 0,
  completion: null,
  organization_id: null,
  organization_name: null,
  fields: {},
});
let seq = 0;
const row = (kind: BuildCostRow["kind"], initiative_id: string, amount: number): BuildCostRow => ({
  id: `r${seq++}`,
  kind,
  initiative_id,
  category: "capex",
  amount,
  fiscal_year: 2026,
  date: null,
  parent_provider_id: null,
  parent_provider_name: null,
  provider_id: null,
  provider_name: null,
  fields: {},
});

const INITIATIVES = [ini("i2", "Beta"), ini("i1", "Alpha")];
const ROWS = [
  row("budget", "i1", 1000),
  row("cost", "i1", 400),
  row("erp", "i1", 350),
  row("cost", "i2", 50),
];

const cards = [
  makeCard({
    id: "i1",
    name: "Alpha",
    type: "Initiative",
    attributes: {
      projectID: "PRJ-1",
      startDate: "2026-01-15",
      endDate: "2026-12-31",
      actualStart: "2026-02-01",
      actualEnd: "2026-11-30",
    },
  }),
  makeCard({ id: "i2", name: "Beta", type: "Initiative", attributes: {} }),
];

function renderList(props: Partial<React.ComponentProps<typeof BuildCostInitiativeList>> = {}) {
  return renderWithProviders(
    <BuildCostInitiativeList
      initiatives={INITIATIVES}
      rows={ROWS}
      selection={null}
      onClear={() => {}}
      {...props}
    />,
  );
}

beforeEach(() => {
  hookState.currency = { currency: "USD", symbol: "$", loading: false };
  fetchCards.mockReset();
  fetchCards.mockResolvedValue(cards);
  withMetamodel([
    makeCardType({
      key: "Initiative",
      label: "Initiative",
      fields_schema: [makeSection({ fields: FIELDS })],
    }),
  ]);
});

describe("BuildCostInitiativeList", () => {
  it("lists one row per initiative with the metamodel's column labels and the report's figures", async () => {
    renderList();
    const table = await screen.findByRole("table");
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((h) => h.textContent);
    expect(headers).toEqual([
      "Name",
      "Project ID",
      "Start Date",
      "End Date",
      "Actual Start",
      "Actual End",
      "Budget",
      "Cost",
      "ERP",
    ]);
    const alpha = (await within(table).findByText("PRJ-1")).closest("tr") as HTMLElement;
    const cells = within(alpha)
      .getAllByRole("cell")
      .map((c) => c.textContent);
    expect(cells[0]).toBe("Alpha");
    expect(cells.slice(6)).toEqual(["$1000", "$400", "$350"]);
    expect(within(alpha).getByRole("link", { name: "Alpha" })).toHaveAttribute("href", "/cards/i1");
    const rowsShown = within(table).getAllByRole("row").slice(1);
    expect(rowsShown.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual([
      "Alpha",
      "Beta",
    ]);
  });

  it("shows an em dash for a date or code the card does not carry", async () => {
    renderList();
    const beta = (await screen.findByRole("link", { name: "Beta" })).closest("tr") as HTMLElement;
    await waitFor(() => expect(fetchCards).toHaveBeenCalled());
    expect(within(beta).getAllByText("—").length).toBeGreaterThanOrEqual(5);
  });

  it("requests the initiatives by id through fetchCardsByIds, once", async () => {
    renderList();
    await screen.findByRole("table");
    await waitFor(() => expect(fetchCards).toHaveBeenCalledTimes(1));
    expect([...(fetchCards.mock.calls[0][0] as Iterable<string>)].sort()).toEqual(["i1", "i2"]);
  });

  it("leaves out a column whose field the metamodel does not define", async () => {
    withMetamodel([
      makeCardType({
        key: "Initiative",
        label: "Initiative",
        fields_schema: [makeSection({ fields: FIELDS.slice(0, 2) })],
      }),
    ]);
    renderList();
    const table = await screen.findByRole("table");
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((h) => h.textContent);
    expect(headers).toEqual(["Name", "Project ID", "Start Date", "Budget", "Cost", "ERP"]);
  });

  it("with a selection shows only its initiatives and a chip that clears it", async () => {
    const onClear = vi.fn();
    const { user } = renderList({
      selection: { key: "k", label: "Provider Acme", ids: new Set(["i2"]) },
      onClear,
    });
    const table = await screen.findByRole("table");
    expect(within(table).queryByText("Alpha")).not.toBeInTheDocument();
    expect(within(table).getByText("Beta")).toBeInTheDocument();
    expect(screen.getByText("Filtered by: Provider Acme")).toBeInTheDocument();
    await user.click(screen.getByTestId("CancelIcon"));
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it("says so when the selection matches no initiative of the list", async () => {
    renderList({ selection: { key: "k", label: "Gone", ids: new Set(["x"]) } });
    expect(await screen.findByText("No initiative matches the selection.")).toBeInTheDocument();
  });

  it("keeps the figures and says so when the card details cannot be loaded", async () => {
    fetchCards.mockRejectedValue(new Error("boom"));
    renderList();
    expect(
      await screen.findByText("The initiative details could not be loaded."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Alpha" })).toBeInTheDocument();
    expect(screen.getByText("$1000")).toBeInTheDocument();
  });
});
