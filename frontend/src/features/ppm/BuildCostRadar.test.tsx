/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */

import { act, screen, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { makeCardType, makeField, makeOption, makeSection } from "@/test/fixtures/metamodel";
import { hookState, withMetamodel } from "@/test/hooks";
import { renderWithProviders, wrapWithProviders } from "@/test/render";
import type {
  BuildCostInitiative,
  BuildCostResponse,
  BuildCostRow,
  RadarCatalogue,
  RadarField,
} from "@/types";
import BuildCostRadar from "./BuildCostRadar";
import { inScope, UNSPECIFIED } from "./buildCostModel";
import { DEFAULT_RADAR_STATE, type RadarState } from "./radarState";

interface ChartProps {
  option: any;
  labelledBy?: string;
  onLegendSelectChanged?: (p: { selected: Record<string, boolean> }) => void;
}
const mocks = vi.hoisted(() => ({ charts: [] as any[] }));

vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/hooks/useIsRtl", () => import("@/test/hooks").then((m) => m.useIsRtlModule()));
vi.mock("@/components/charts/EChart", () => ({
  default: (props: ChartProps) => {
    mocks.charts.push(props);
    return <div role="img" aria-labelledby={props.labelledBy} />;
  },
}));

const TITLE1 = "Where does the money go";
const TITLE2 = "How it is distributed";
const CURRENT = 2026;

const chartTitled = (title: string): ChartProps => {
  const found = [...mocks.charts]
    .reverse()
    .find((c) => c.labelledBy && document.getElementById(c.labelledBy)?.textContent === title);
  if (!found) throw new Error(`no chart titled ${title}`);
  return found;
};
const panel = (title: string) => screen.getByRole("region", { name: title });

const NAMES: Record<string, string> = { a: "ALPHA", b: "BETA", c: "GAMMA" };
const opts = (...ids: string[]) =>
  ids.map((id) => ({ id, label: NAMES[id] ?? id.toUpperCase(), active: true }));
const select = (key: string, source: RadarField["source"], options = opts()): RadarField => ({
  key,
  label: key,
  source,
  options,
});

const STATUS = select("initiative:status", "initiative", opts("a", "b", "c"));
const CATALOGUE: RadarCatalogue = {
  spoke_fields: [
    { ...STATUS, label: "Status" },
    select("initiative:pair", "initiative", opts("x", "y")),
    select("organization", "organization"),
  ],
  series_fields: [
    { ...select("category", "category", opts("capex", "opex")), label: "Server category" },
    { ...select("budget:tier", "budget", opts("gold")), label: "Tier" },
    { ...select("cost_item:kind", "cost_item", opts("run")), label: "Kind" },
  ],
};

const init = (id: string, status: string): BuildCostInitiative => ({
  id,
  name: id,
  group_id: null,
  group_name: null,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: 0,
  completion: null,
  organization_id: null,
  organization_name: null,
  fields: { "initiative:status": status, "initiative:pair": "x" },
});
let seq = 0;
const row = (
  kind: BuildCostRow["kind"],
  initiative: string,
  amount: number,
  category = "capex",
): BuildCostRow => ({
  id: `r${seq++}`,
  kind,
  initiative_id: initiative,
  category,
  amount,
  fiscal_year: CURRENT,
  date: null,
  parent_provider_id: null,
  parent_provider_name: null,
  provider_id: null,
  provider_name: null,
  fields: {},
});

const ROWS = [
  row("cost", "i1", 100),
  row("cost", "i1", 40, "opex"),
  row("cost", "i2", 60),
  row("cost", "i3", 20, "opex"),
];

const response = (over: Partial<BuildCostResponse> = {}): BuildCostResponse => ({
  fiscal_year: CURRENT,
  current_fiscal_year: CURRENT,
  fiscal_year_start: 1,
  years: [CURRENT],
  narrowed_by_child_provider: false,
  initiatives: [init("i1", "a"), init("i2", "b"), init("i3", "c")],
  rows: ROWS,
  total: ROWS.length,
  page: 1,
  page_size: 10000,
  radar: CATALOGUE,
  ...over,
});

const COST_STATE: RadarState = {
  ...DEFAULT_RADAR_STATE,
  spokeField: "initiative:status",
  measure1: "cost",
  scale1: "subtotal",
  scale2: "subtotal",
};

function Harness({
  data,
  initial = COST_STATE,
  spy,
}: {
  data: BuildCostResponse;
  initial?: RadarState;
  spy?: (s: RadarState) => void;
}) {
  const [state, setState] = useState(initial);
  return (
    <BuildCostRadar
      data={data}
      scoped={inScope(data, null)}
      state={state}
      onStateChange={(s) => {
        spy?.(s);
        setState(s);
      }}
    />
  );
}

const toggle = (selected: Record<string, boolean>) =>
  act(() => chartTitled(TITLE1).onLegendSelectChanged?.({ selected }));

describe("BuildCostRadar", () => {
  beforeEach(() => {
    mocks.charts.length = 0;
    hookState.currency = { currency: "USD", symbol: "$", loading: false };
    withMetamodel([makeCardType({ key: "Initiative", label: "Initiative" })]);
  });

  it("renders two radars with their selectors", () => {
    renderWithProviders(<Harness data={response()} />);

    expect(chartTitled(TITLE1).option.series[0].type).toBe("radar");
    expect(chartTitled(TITLE2).option.series[0].type).toBe("radar");
    const one = within(panel(TITLE1));
    for (const name of ["Radial axes", "Measure", "Series", "Scale"])
      expect(one.getByRole("combobox", { name })).toBeInTheDocument();
    const two = within(panel(TITLE2));
    for (const name of ["Radial axes", "Measure", "Scale"])
      expect(two.getByRole("combobox", { name })).toBeInTheDocument();
    expect(two.queryByRole("combobox", { name: "Series" })).not.toBeInTheDocument();
  });

  it("stacks the visible series per spoke on Radar 1 and draws independent polygons on Radar 2", () => {
    renderWithProviders(<Harness data={response()} />);

    const polygons = () => chartTitled(TITLE1).option.series[0].data;
    expect(polygons()[0].value).toEqual([100, 60, 0]);
    expect(polygons()[1].value).toEqual([140, 60, 20]);
    toggle({ capex: false, opex: true });
    expect(polygons()[1].value).toEqual([40, 0, 20]);
    const drawn = chartTitled(TITLE2).option.series[0].data;
    expect(drawn.map((s: any) => s.name)).toEqual(["cost", "budget"]);
    expect(drawn[0].value).toEqual([140, 60, 20]);
  });

  it("marks an inactive option that still holds data on its spoke", () => {
    const status = select("initiative:status", "initiative", [
      { id: "a", label: "ALPHA", active: true },
      { id: "b", label: "BETA", active: true },
      { id: "old", label: "Legacy", active: false },
    ]);
    const data = response({
      radar: { ...CATALOGUE, spoke_fields: [status] },
      initiatives: [init("i1", "a"), init("i2", "b"), init("i3", "old")],
    });
    renderWithProviders(<Harness data={data} />);

    expect(chartTitled(TITLE1).option.radar.indicator.map((i: any) => i.name)).toEqual([
      "ALPHA",
      "BETA",
      "Legacy (inactive)",
    ]);
  });

  it("draws one caption instead of two blank panels when no field can be a radial axis", () => {
    renderWithProviders(
      <Harness data={response({ radar: { ...CATALOGUE, spoke_fields: [] } })} />,
    );

    expect(screen.getByText("No field to draw the radial axes from")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: TITLE1 })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: TITLE2 })).not.toBeInTheDocument();
  });

  it("changing the series field or measure resets the legend selection, a fiscal-year change keeps it", async () => {
    const { user, rerender } = renderWithProviders(<Harness data={response()} />);
    toggle({ capex: false, opex: true });
    expect(chartTitled(TITLE1).option.legend.selected).toEqual({ capex: false, opex: true });

    rerender(wrapWithProviders(<Harness data={response({ fiscal_year: CURRENT - 1 })} />));
    expect(chartTitled(TITLE1).option.legend.selected).toEqual({ capex: false, opex: true });

    const one = within(panel(TITLE1));
    await user.click(one.getByRole("combobox", { name: "Series" }));
    await user.click(await screen.findByRole("option", { name: "Tier" }));
    expect(Object.values(chartTitled(TITLE1).option.legend.selected)).not.toContain(false);

    toggle({ [UNSPECIFIED]: false });
    await user.click(one.getByRole("combobox", { name: "Measure" }));
    await user.click(await screen.findByRole("option", { name: "Number of initiatives" }));
    expect(Object.values(chartTitled(TITLE1).option.legend.selected)).not.toContain(false);
  });

  it("a hidden legend entry updates Min / Max and the scale", () => {
    renderWithProviders(<Harness data={response()} />);
    const one = within(panel(TITLE1));
    expect(one.getByText(/Min: GAMMA \$20/)).toBeInTheDocument();
    expect(one.getByText(/Max: ALPHA \$140/)).toBeInTheDocument();
    expect(one.getByText("Spread: 7×")).toBeInTheDocument();
    expect(chartTitled(TITLE1).option.radar.indicator[0].max).toBe(140);

    toggle({ capex: false, opex: true });

    expect(one.getByText(/Min: GAMMA \$20/)).toBeInTheDocument();
    expect(one.getByText(/Max: ALPHA \$40/)).toBeInTheDocument();
    expect(chartTitled(TITLE1).option.radar.indicator[0].max).toBe(40);
    expect(one.getByText(/At zero or below: BETA/)).toBeInTheDocument();
  });

  it("names the Category series field by the translated label, not the server's", () => {
    renderWithProviders(<Harness data={response()} />);

    expect(
      within(panel(TITLE1)).getByRole("combobox", { name: "Series" }),
    ).toHaveTextContent("Category");
  });

  it("a legend click on Radar 1 leaves Radar 2's option untouched", () => {
    renderWithProviders(<Harness data={response()} />);
    const before = chartTitled(TITLE2).option;

    toggle({ capex: false, opex: true });

    expect(chartTitled(TITLE2).option).toBe(before);
  });

  it("with every series hidden, says so instead of the zero messages", () => {
    renderWithProviders(<Harness data={response()} />);

    toggle({ capex: false, opex: false });

    const one = within(panel(TITLE1));
    expect(one.getByText(/Every series is hidden/)).toBeInTheDocument();
    expect(one.queryByText(/nothing to compare/)).not.toBeInTheDocument();
    expect(one.queryByText(/At zero or below/)).not.toBeInTheDocument();
    expect(one.queryByText(/Spread/)).not.toBeInTheDocument();
  });

  it("the Total scale is the measure over every spoke", () => {
    renderWithProviders(<Harness data={response()} initial={{ ...COST_STATE, scale1: "total" }} />);

    expect(chartTitled(TITLE1).option.radar.indicator[0].max).toBe(220);
  });

  it("fewer than 3 spokes shows the message and grouped bars", () => {
    renderWithProviders(
      <Harness data={response()} initial={{ ...COST_STATE, spokeField: "initiative:pair" }} />,
    );

    const one = within(panel(TITLE1));
    expect(one.getByText(/fewer than 3 spokes/i)).toBeInTheDocument();
    const { series, radar } = chartTitled(TITLE1).option;
    expect(radar).toBeUndefined();
    expect(series.map((s: any) => s.type)).toEqual(["bar", "bar"]);
    expect(series.every((s: any) => s.stack === undefined)).toBe(true);
    expect(one.getByText(/Max: X \$220/)).toBeInTheDocument();
  });

  it("all spokes at zero show buildCost.radar.allZero and no spread", () => {
    const zero = ROWS.map((r) => ({ ...r, amount: 0 }));
    renderWithProviders(<Harness data={response({ rows: zero })} />);

    const one = within(panel(TITLE1));
    expect(one.getByText(/nothing to compare/)).toBeInTheDocument();
    expect(one.getByText("Spread: n/a")).toBeInTheDocument();
    expect(one.queryByText(/Forecast year/)).not.toBeInTheDocument();
    expect(one.getByText(/At zero or below: ALPHA, BETA, GAMMA/)).toBeInTheDocument();
  });

  it("all spokes at zero in the forecast year show the forecast note instead", () => {
    const zero = ROWS.map((r) => ({ ...r, amount: 0 }));
    renderWithProviders(<Harness data={response({ rows: zero, fiscal_year: CURRENT + 1 })} />);

    const one = within(panel(TITLE1));
    expect(one.getByText("Forecast year: cost and invoices show zero")).toBeInTheDocument();
    expect(one.queryByText(/nothing to compare/)).not.toBeInTheDocument();
  });

  it("radar 2 legend is not selectable", () => {
    renderWithProviders(<Harness data={response()} />);

    expect(chartTitled(TITLE2).option.legend.selectedMode).toBe(false);
    expect(chartTitled(TITLE2).onLegendSelectChanged).toBeUndefined();
    expect(chartTitled(TITLE1).option.legend.selectedMode).not.toBe(false);
  });

  it("legend entries are named by distinct keys and shown by label", () => {
    renderWithProviders(<Harness data={response()} />);

    const { legend } = chartTitled(TITLE1).option;
    expect(legend.data).toEqual(["capex", "opex"]);
    expect(legend.formatter("capex")).toBe("CapEx");
    expect(chartTitled(TITLE2).option.legend.formatter("budget")).toBe("Budget");
  });

  it("labels resolve through the metamodel label hooks", () => {
    withMetamodel([
      makeCardType({
        key: "Initiative",
        label: "Initiative",
        fields_schema: [
          makeSection({
            fields: [
              makeField({
                key: "status",
                label: "Strategic area",
                type: "single_select",
                options: [
                  makeOption({ key: "a", label: "Alpha-model" }),
                  makeOption({ key: "b", label: "Beta-model" }),
                ],
              }),
            ],
          }),
        ],
      }),
      makeCardType({ key: "Organization", label: "Org unit" }),
    ]);
    renderWithProviders(<Harness data={response()} />);

    expect(within(panel(TITLE1)).getByRole("combobox", { name: "Radial axes" })).toHaveTextContent(
      "Strategic area",
    );
    expect(chartTitled(TITLE1).option.radar.indicator.map((i: any) => i.name)).toEqual([
      "Alpha-model",
      "Beta-model",
      "GAMMA",
    ]);
  });

  it("names an Organization spoke field by the metamodel type label", async () => {
    withMetamodel([
      makeCardType({ key: "Initiative", label: "Initiative" }),
      makeCardType({ key: "Organization", label: "Org unit" }),
    ]);
    renderWithProviders(
      <Harness data={response()} initial={{ ...COST_STATE, spokeField: "organization" }} />,
    );

    expect(within(panel(TITLE1)).getByRole("combobox", { name: "Radial axes" })).toHaveTextContent(
      "Org unit",
    );
  });

  it("translates the Unspecified and Other markers", () => {
    const withBlank = response({
      initiatives: [
        init("i1", "a"),
        init("i2", "b"),
        init("i3", "c"),
        { ...init("i4", "a"), fields: {} },
      ],
      rows: [...ROWS, row("cost", "i4", 5)],
    });
    renderWithProviders(<Harness data={withBlank} />);

    expect(chartTitled(TITLE1).option.radar.indicator.map((i: any) => i.name)).toContain(
      "Unspecified",
    );
  });

  it("the (i) says an initiative with lines in two series counts in both", () => {
    renderWithProviders(<Harness data={response()} />);

    const info = within(panel(TITLE1)).getByRole("button", { name: /counts in both/ });
    expect(info).not.toHaveAccessibleName(/no value/);
  });

  it("the (i) adds the cost-item note for a cost-item series field", () => {
    renderWithProviders(
      <Harness data={response()} initial={{ ...COST_STATE, seriesField: "cost_item:kind" }} />,
    );

    expect(
      within(panel(TITLE1)).getByRole("button", { name: /Budget lines carry no value/ }),
    ).toBeInTheDocument();
  });

  it("a series field not offered for Budget falls back to Category on a measure change", async () => {
    const { user } = renderWithProviders(
      <Harness data={response()} initial={{ ...COST_STATE, seriesField: "cost_item:kind" }} />,
    );
    const one = within(panel(TITLE1));
    expect(one.getByRole("combobox", { name: "Series" })).toHaveTextContent("Kind");

    await user.click(one.getByRole("combobox", { name: "Measure" }));
    await user.click(await screen.findByRole("option", { name: "Budget" }));

    expect(one.getByRole("combobox", { name: "Series" })).toHaveTextContent("Category");
  });

  it("saves a change as the six selectors through onStateChange", async () => {
    const spy = vi.fn();
    const { user } = renderWithProviders(<Harness data={response()} spy={spy} />);

    await user.click(within(panel(TITLE2)).getByRole("combobox", { name: "Measure" }));
    await user.click(await screen.findByRole("option", { name: "Invoiced" }));

    expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, measure2: "invoiced" });
  });
});
