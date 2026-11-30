import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchCardsByIds } from "@/api/cardsByIds";
import {
  makeCard,
  makeCardType,
  makeField,
  makeOption,
  makeSection,
} from "@/test/fixtures/metamodel";
import { hookState, withMetamodel } from "@/test/hooks";
import { renderWithProviders, userWith } from "@/test/render";
import type { BuildCostInitiative } from "@/types";
import BuildCostInitiativeTable from "./BuildCostInitiativeTable";

vi.mock("@/api/cardsByIds", () => ({ fetchCardsByIds: vi.fn() }));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/hooks/useDateFormat", () => import("@/test/hooks").then((m) => m.useDateFormatModule()));

const fetchCards = vi.mocked(fetchCardsByIds);

const FIRST = [
  makeField({ key: "projectID", label: "Project ID", type: "text" }),
  makeField({
    key: "phase",
    label: "Phase",
    type: "single_select",
    options: [makeOption({ key: "run", label: "Running" })],
  }),
];
const SECOND = [
  makeField({ key: "startDate", label: "Start Date", type: "date" }),
  makeField({ key: "costBudget", label: "Budget amount", type: "cost" }),
  makeField({ key: "score", label: "Score", type: "number" }),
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
const INITIATIVES = [ini("i2", "Beta"), ini("i1", "Alpha")];

const cards = [
  makeCard({
    id: "i1",
    name: "Alpha",
    type: "Initiative",
    attributes: {
      projectID: "PRJ-1",
      phase: "run",
      startDate: "2026-01-15",
      costBudget: 1200,
      score: 7,
    },
  }),
  makeCard({ id: "i2", name: "Beta", type: "Initiative", attributes: {} }),
];

const renderTable = (user = userWith("costs.view")) =>
  renderWithProviders(<BuildCostInitiativeTable initiatives={INITIATIVES} />, { user });
const headers = async () =>
  within(await screen.findByRole("table"))
    .getAllByRole("columnheader")
    .map((h) => h.textContent);

beforeEach(() => {
  hookState.currency = { currency: "USD", symbol: "$", loading: false };
  hookState.dateFormat = "DD/MM/YYYY";
  fetchCards.mockReset();
  fetchCards.mockResolvedValue(cards);
  withMetamodel([
    makeCardType({
      key: "Initiative",
      label: "Initiative",
      fields_schema: [makeSection({ fields: FIRST }), makeSection({ fields: SECOND })],
    }),
  ]);
});

describe("BuildCostInitiativeTable", () => {
  it("has Name, ID and every Initiative field in metamodel section and field order", async () => {
    renderTable();
    expect(await headers()).toEqual([
      "Name",
      "ID",
      "Phase",
      "Start Date",
      "Budget amount",
      "Score",
    ]);
  });

  it("fills a row from the card: ID, option label, formatted date, cost and number", async () => {
    renderTable();
    const alpha = (await screen.findByText("PRJ-1")).closest("tr") as HTMLElement;
    const text = within(alpha)
      .getAllByRole("cell")
      .map((c) => c.textContent);
    expect(text).toEqual(["Alpha", "PRJ-1", "Running", "15/01/2026", "$1200", "7"]);
    expect(within(alpha).getByRole("link", { name: "Alpha" })).toHaveAttribute("href", "/cards/i1");
  });

  it("lists the initiatives by name and shows a dash for what a card does not carry", async () => {
    renderTable();
    const beta = (await screen.findByRole("link", { name: "Beta" })).closest("tr") as HTMLElement;
    await waitFor(() => expect(fetchCards).toHaveBeenCalled());
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual([
      "Alpha",
      "Beta",
    ]);
    expect(within(beta).getAllByText("—").length).toBeGreaterThanOrEqual(5);
  });

  it("keeps the cost column and shows it empty when the server left the value out", async () => {
    fetchCards.mockResolvedValue([
      makeCard({
        id: "i1",
        name: "Alpha",
        type: "Initiative",
        attributes: { projectID: "PRJ-1", score: 7 },
      }),
    ]);
    renderTable(userWith("ppm.view"));
    expect(await headers()).toEqual(["Name", "ID", "Phase", "Start Date", "Budget amount", "Score"]);
    const alpha = (await screen.findByText("PRJ-1")).closest("tr") as HTMLElement;
    const text = within(alpha)
      .getAllByRole("cell")
      .map((c) => c.textContent);
    expect(text[4]).toBe("—");
  });

  it("shows a cost value the server sent, whatever the global cost permission", async () => {
    renderTable(userWith("ppm.view"));
    expect(await screen.findByText("$1200")).toBeInTheDocument();
  });

  it("leaves out a field whose section the card layout hides", async () => {
    withMetamodel([
      makeCardType({
        key: "Initiative",
        label: "Initiative",
        fields_schema: [
          makeSection({ section: "Main", fields: FIRST }),
          makeSection({ section: "Money", fields: SECOND }),
        ],
        section_config: { "custom:1": { hidden: true } },
      }),
    ]);
    renderTable();
    expect(await headers()).toEqual(["Name", "ID", "Phase"]);
  });

  it("empties a field its subtype hides on that row only, and keeps the column", async () => {
    withMetamodel([
      makeCardType({
        key: "Initiative",
        label: "Initiative",
        fields_schema: [makeSection({ fields: FIRST }), makeSection({ fields: SECOND })],
        subtypes: [
          { key: "small", label: "Small", hidden_fields: ["score"] },
          { key: "big", label: "Big" },
        ],
      }),
    ]);
    fetchCards.mockResolvedValue([
      makeCard({ id: "i1", name: "Alpha", type: "Initiative", subtype: "small", attributes: { score: 7 } }),
      makeCard({ id: "i2", name: "Beta", type: "Initiative", subtype: "big", attributes: { score: 9 } }),
    ]);
    renderTable();
    expect(await headers()).toContain("Score");
    const beta = (await screen.findByText("9")).closest("tr") as HTMLElement;
    expect(screen.queryByText("7")).not.toBeInTheDocument();
    expect(within(beta).getAllByRole("cell").at(-1)?.textContent).toBe("9");
    const alpha = screen.getByRole("link", { name: "Alpha" }).closest("tr") as HTMLElement;
    expect(within(alpha).getAllByRole("cell").at(-1)?.textContent).toBe("—");
  });

  it("drops the column when every listed initiative's subtype hides the field", async () => {
    withMetamodel([
      makeCardType({
        key: "Initiative",
        label: "Initiative",
        fields_schema: [makeSection({ fields: FIRST }), makeSection({ fields: SECOND })],
        subtypes: [{ key: "small", label: "Small", hidden_fields: ["score"] }],
      }),
    ]);
    fetchCards.mockResolvedValue([
      makeCard({ id: "i1", name: "Alpha", type: "Initiative", subtype: "small", attributes: {} }),
      makeCard({ id: "i2", name: "Beta", type: "Initiative", subtype: "small", attributes: {} }),
    ]);
    renderTable();
    await waitFor(() => expect(fetchCards).toHaveBeenCalled());
    await waitFor(async () => expect(await headers()).not.toContain("Score"));
  });

  it("requests the cards through fetchCardsByIds, once", async () => {
    renderTable();
    await screen.findByRole("table");
    await waitFor(() => expect(fetchCards).toHaveBeenCalledTimes(1));
    expect([...(fetchCards.mock.calls[0][0] as Iterable<string>)].sort()).toEqual(["i1", "i2"]);
  });

  it("keeps the names and says so when the card details cannot be loaded", async () => {
    fetchCards.mockRejectedValue(new Error("boom"));
    renderTable();
    expect(
      await screen.findByText("The initiative details could not be loaded."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Alpha" })).toBeInTheDocument();
  });

  it("says so when the scope holds no initiative", async () => {
    renderWithProviders(<BuildCostInitiativeTable initiatives={[]} />);
    expect(await screen.findByText("No initiative in this scope and year.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
