import { createTheme } from "@mui/material/styles";
/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */

import { act, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/i18n";
import { CHART_CATEGORICAL, CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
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
import { type ChartSelection, inScope, OTHER, UNSPECIFIED } from "./buildCostModel";
import { DEFAULT_RADAR_STATE, type RadarState } from "./radarState";

interface ChartProps {
  option: any;
  labelledBy?: string;
  style?: unknown;
  onLegendSelectChanged?: (p: { selected: Record<string, boolean> }) => void;
  onClick?: (p: Record<string, unknown>) => void;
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

const init = (id: string, status: string, pair = "x"): BuildCostInitiative => ({
  id,
  name: id,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: 0,
  undated_erp: 0,
  completion: null,
  organization_id: null,
  organization_name: null,
  fields: { "initiative:status": status, "initiative:pair": pair },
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

/** i1 and i3 are pair x, i2 is pair y: Radar 2's series (initiative:pair) split the spokes. */
const mixed = () =>
  response({ initiatives: [init("i1", "a"), init("i2", "b", "y"), init("i3", "c")] });

const COST_STATE: RadarState = {
  ...DEFAULT_RADAR_STATE,
  spokeField: "initiative:status",
  measure: "cost",
  scale1: "subtotal",
  radar2Series: "initiative:pair",
  radar2Scale: "subtotal",
};

function Harness({
  data,
  initial = COST_STATE,
  spy,
  onSelect = () => {},
}: {
  data: BuildCostResponse;
  initial?: RadarState;
  spy?: (s: RadarState) => void;
  onSelect?: (s: ChartSelection) => void;
}) {
  const [state, setState] = useState(initial);
  return (
    <BuildCostRadar
      data={data}
      scoped={inScope(data, null)}
      state={state}
      onSelect={onSelect}
      onStateChange={(s) => {
        spy?.(s);
        setState(s);
      }}
    />
  );
}

const toggle = (selected: Record<string, boolean>) =>
  act(() => chartTitled(TITLE1).onLegendSelectChanged?.({ selected }));

const CAT = CHART_CATEGORICAL.light;
const one = () => chartTitled(TITLE1).option;
const two = () => chartTitled(TITLE2).option;
const amounts = (...cost: number[]) =>
  response({ rows: cost.map((amount, i) => row("cost", `i${i + 1}`, amount)) });

describe("BuildCostRadar", () => {
  afterEach(async () => {
    await act(() => i18n.changeLanguage("en"));
  });

  beforeEach(() => {
    mocks.charts.length = 0;
    hookState.isRtl = false;
    hookState.currency = { currency: "USD", symbol: "$", loading: false };
    withMetamodel([makeCardType({ key: "Initiative", label: "Initiative" })]);
  });

  it("renders two radars with four selectors each", () => {
    renderWithProviders(<Harness data={response()} />);

    expect(chartTitled(TITLE1).option.series[0].type).toBe("radar");
    expect(chartTitled(TITLE2).option.series[0].type).toBe("radar");
    const one = within(panel(TITLE1));
    for (const name of ["Radial axes", "Measure", "Series", "Scale"])
      expect(one.getByRole("combobox", { name })).toBeInTheDocument();
    const two = within(panel(TITLE2));
    for (const name of ["Radial axes", "Measure", "Series", "Scale"])
      expect(two.getByRole("combobox", { name })).toBeInTheDocument();
  });

  it("stacks the visible series per spoke on Radar 1 and, by Radar 2's own series, on Radar 2", () => {
    renderWithProviders(<Harness data={mixed()} />);

    const polygons = () => chartTitled(TITLE1).option.series[0].data;
    expect(polygons()[0].value).toEqual([100, 60, 0]);
    expect(polygons()[1].value).toEqual([140, 60, 20]);
    toggle({ capex: false, opex: true });
    expect(polygons()[1].value).toEqual([40, 0, 20]);
    const drawn = two().series[0].data;
    expect(drawn.map((s: any) => s.name)).toEqual(["x", "y"]);
    expect(drawn[0].value).toEqual([140, 0, 20]);
    expect(drawn[1].value).toEqual([140, 60, 20]);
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
    expect(one.getByText("Forecast year: cost and ERP show zero")).toBeInTheDocument();
    expect(one.queryByText(/nothing to compare/)).not.toBeInTheDocument();
  });

  it("Radar 2's legend toggles its own series and leaves Radar 1 as it was", () => {
    renderWithProviders(<Harness data={mixed()} />);
    const before = one();

    act(() => chartTitled(TITLE2).onLegendSelectChanged?.({ selected: { x: false, y: true } }));

    expect(two().legend.selected).toEqual({ x: false, y: true });
    expect(two().series[0].data[1].value).toEqual([0, 60, 0]);
    expect(one()).toBe(before);
    expect(within(panel(TITLE2)).getByText(/Max: BETA \$60/)).toBeInTheDocument();
  });

  it("legend entries are named by distinct keys and shown by label", () => {
    renderWithProviders(<Harness data={response()} />);

    const { legend } = chartTitled(TITLE1).option;
    expect(legend.data).toEqual(["capex", "opex"]);
    expect(legend.formatter("capex")).toBe("CapEx");
    expect(chartTitled(TITLE2).option.legend.data).toEqual(["x"]);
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

  it("saves a change as the selectors of both radars through onStateChange", async () => {
    const spy = vi.fn();
    const { user } = renderWithProviders(<Harness data={response()} spy={spy} />);

    await user.click(within(panel(TITLE2)).getByRole("combobox", { name: "Measure" }));
    await user.click(await screen.findByRole("option", { name: "ERP" }));

    expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, measure: "erp" });
  });

  describe("catalogue labels", () => {
    const provider = { ...CATALOGUE, spoke_fields: [select("provider", "provider")] };
    const asProvider = (types: Parameters<typeof withMetamodel>[0]) => {
      withMetamodel(types);
      renderWithProviders(
        <Harness
          data={response({ radar: provider })}
          initial={{ ...COST_STATE, spokeField: "provider" }}
        />,
      );
    };
    const axes = () => within(panel(TITLE1)).getByRole("combobox", { name: "Radial axes" });

    it("names a Provider spoke field by the metamodel type label", () => {
      asProvider([
        makeCardType({ key: "Initiative", label: "Initiative" }),
        makeCardType({ key: "Provider", label: "Vendor" }),
      ]);

      expect(axes()).toHaveTextContent("Vendor");
    });

    it("keeps the server's name for a Provider field when the metamodel has no Provider type", () => {
      asProvider([makeCardType({ key: "Initiative", label: "Initiative" })]);

      expect(axes()).toHaveTextContent("provider");
    });

    it("renders with no Initiative type and takes no field from another type", () => {
      withMetamodel([
        makeCardType({
          key: "Organization",
          label: "Org",
          fields_schema: [
            makeSection({
              fields: [makeField({ key: "status", label: "Wrong", type: "single_select" })],
            }),
          ],
        }),
      ]);
      renderWithProviders(<Harness data={response()} />);

      expect(axes()).toHaveTextContent("Status");
    });

    it("tolerates an Initiative field with no options", () => {
      withMetamodel([
        makeCardType({
          key: "Initiative",
          label: "Initiative",
          fields_schema: [
            makeSection({
              fields: [makeField({ key: "status", label: "Strategic area", type: "single_select" })],
            }),
          ],
        }),
      ]);
      renderWithProviders(<Harness data={response()} />);

      expect(axes()).toHaveTextContent("Strategic area");
      expect(one().radar.indicator.map((i: any) => i.name)).toEqual(["ALPHA", "BETA", "GAMMA"]);
    });

    it("follows a metamodel change", () => {
      const typeWith = (label: string) =>
        makeCardType({
          key: "Initiative",
          label: "Initiative",
          fields_schema: [
            makeSection({ fields: [makeField({ key: "status", label, type: "single_select" })] }),
          ],
        });
      withMetamodel([typeWith("First name")]);
      const { rerender } = renderWithProviders(<Harness data={response()} />);
      expect(axes()).toHaveTextContent("First name");

      withMetamodel([typeWith("Second name")]);
      rerender(wrapWithProviders(<Harness data={response()} />));

      expect(axes()).toHaveTextContent("Second name");
    });

    it("names the OpEx option by its translation", () => {
      renderWithProviders(<Harness data={response()} />);

      expect(one().legend.formatter("opex")).toBe("OpEx");
    });
  });

  describe("what is drawn", () => {
    it("gives the chart its height", () => {
      renderWithProviders(<Harness data={response()} />);

      expect(chartTitled(TITLE1).style).toEqual({ height: 320 });
      expect(chartTitled(TITLE2).style).toEqual({ height: 320 });
    });

    it("draws nothing when the radar catalogue is absent", () => {
      const { container } = renderWithProviders(<Harness data={response({ radar: undefined })} />);

      expect(container).toBeEmptyDOMElement();
    });

    it("draws no chart and no notes when there is no spoke", () => {
      const data = response({
        initiatives: [],
        rows: [],
        radar: { ...CATALOGUE, spoke_fields: [select("initiative:status", "initiative")] },
      });
      renderWithProviders(<Harness data={data} />);

      for (const title of [TITLE1, TITLE2]) {
        const p = within(panel(title));
        expect(p.queryByRole("img")).not.toBeInTheDocument();
        expect(p.queryByText(/Fewer than 3 spokes/)).not.toBeInTheDocument();
        expect(p.queryByText(/nothing to compare/)).not.toBeInTheDocument();
      }
    });

    it("draws no chart for a measure with no series, and says the spokes are at zero", () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, measure: "budget" }} />,
      );

      const p = within(panel(TITLE1));
      expect(p.queryByRole("img")).not.toBeInTheDocument();
      expect(p.getByText(/nothing to compare/)).toBeInTheDocument();
      expect(p.queryByText(/Every series is hidden/)).not.toBeInTheDocument();
    });

    it("shows only the notes that apply on a plain render", () => {
      renderWithProviders(<Harness data={response()} />);

      for (const title of [TITLE1, TITLE2]) {
        const p = within(panel(title));
        expect(p.queryByText(/Every series is hidden/)).not.toBeInTheDocument();
        expect(p.queryByText(/At zero or below/)).not.toBeInTheDocument();
      }
    });

    it("draws each polygon in its series colour, area and line", () => {
      renderWithProviders(<Harness data={response()} />);

      const [capex, opex] = one().series[0].data;
      for (const [poly, color] of [
        [capex, CAT[0]],
        [opex, CAT[1]],
      ] as const) {
        expect(poly.itemStyle).toEqual({ color });
        expect(poly.lineStyle).toEqual({ color, width: 2 });
        expect(poly.areaStyle).toEqual({ color, opacity: 0.22 });
      }
    });

    it("stacks the next series on the visible ones only", () => {
      renderWithProviders(<Harness data={response()} />);

      toggle({ capex: false, opex: true });

      const [capex, opex] = one().series[0].data;
      expect(capex.value).toEqual([0, 0, 0]);
      expect(opex.value).toEqual([40, 0, 20]);
    });

    it("draws Radar 2's polygons from the same palette as Radar 1", () => {
      renderWithProviders(<Harness data={mixed()} />);

      const [x, y] = two().series[0].data;
      expect(x.lineStyle).toEqual({ color: CAT[0], width: 2 });
      expect(y.areaStyle).toEqual({ color: CAT[1], opacity: 0.22 });
    });

    it("colours Other with its neutral and the rest from the palette", () => {
      const cats = ["c1", "c2", "c3", "c4", "c5", "c6", "c7"];
      const many = response({
        radar: { ...CATALOGUE, series_fields: [select("category", "category", opts(...cats))] },
        rows: cats.map((c, n) => row("cost", "i1", (8 - n) * 10, c)),
      });
      renderWithProviders(<Harness data={many} />);

      const { series, legend } = one();
      const polys = series[0].data;
      expect(polys.map((p: any) => p.name)).toEqual(["c1", "c2", "c3", "c4", "c5", "c6", OTHER]);
      polys.slice(0, 6).forEach((p: any, i: number) => {
        expect(p.itemStyle.color).toBe(CAT[i]);
      });
      expect(polys[6].itemStyle.color).toBe(CHART_OTHER.light);
      expect(legend.formatter(OTHER)).toBe("Other");
      expect(legend.formatter("c1")).toBe("C1");
    });

    it("colours an Unspecified series with its own neutral", () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, seriesField: "budget:tier" }} />,
      );

      const [poly] = one().series[0].data;
      expect(poly.name).toBe(UNSPECIFIED);
      expect(poly.itemStyle.color).toBe(COST_UNSPECIFIED.light);
      expect(one().legend.formatter(UNSPECIFIED)).toBe("Unspecified");
    });

    it("lays the radar out with the theme's chrome", () => {
      renderWithProviders(<Harness data={response()} />);

      const { radar, textStyle, tooltip } = one();
      const { palette } = createTheme();
      expect(textStyle.color).toBe(palette.text.secondary);
      expect(tooltip.borderColor).toBe(palette.divider);
      expect(radar.center).toEqual(["50%", "46%"]);
      expect(radar.radius).toBe("60%");
      expect(radar.axisName).toEqual({ color: textStyle.color, fontFamily: textStyle.fontFamily });
      expect(radar.axisLine).toEqual({ lineStyle: { color: tooltip.borderColor } });
      expect(radar.splitLine).toEqual({ lineStyle: { color: tooltip.borderColor } });
      expect(radar.splitArea).toEqual({ show: false });
      expect(radar.indicator).toEqual([
        { name: "ALPHA", max: 140 },
        { name: "BETA", max: 140 },
        { name: "GAMMA", max: 140 },
      ]);
    });

    it("gives every spoke a scale of 1 when all are at zero", () => {
      renderWithProviders(
        <Harness data={response({ rows: ROWS.map((r) => ({ ...r, amount: 0 })) })} />,
      );

      expect(one().radar.indicator.map((i: any) => i.max)).toEqual([1, 1, 1]);
    });

    it("gives the legend's tooltip the series name, escaped", () => {
      const data = response({
        radar: {
          ...CATALOGUE,
          series_fields: [
            select("category", "category", [{ id: "x&y", label: "P&Q", active: true }]),
          ],
        },
        rows: [row("cost", "i1", 100, "x&y")],
      });
      renderWithProviders(<Harness data={data} />);

      const { legend } = one();
      expect(legend.tooltip.show).toBe(true);
      expect(legend.tooltip.formatter({ name: "x&y" })).toBe("P&amp;Q");
      expect(legend.formatter("x&y")).toBe("P&Q");
    });
  });

  describe("tooltips", () => {
    it("lists every spoke of the hovered polygon, with its marker", () => {
      renderWithProviders(<Harness data={response()} />);
      const { tooltip } = one();

      expect(tooltip.trigger).toBe("item");
      expect(tooltip.formatter({ name: "capex", marker: "M" })).toBe(
        "M CapEx<br/>ALPHA: $100<br/>BETA: $60<br/>GAMMA: $0",
      );
      expect(tooltip.formatter({ name: "opex" })).toBe(
        " OpEx<br/>ALPHA: $40<br/>BETA: $0<br/>GAMMA: $20",
      );
      expect(tooltip.formatter({ name: "nope", marker: "M" })).toBe("");
    });

    it("escapes the series and spoke names", () => {
      const status = select("initiative:status", "initiative", [
        { id: "a", label: "A<B", active: true },
        { id: "b", label: "BETA", active: true },
        { id: "c", label: "GAMMA", active: true },
      ]);
      const data = response({
        radar: {
          spoke_fields: [status],
          series_fields: [
            select("category", "category", [{ id: "x&y", label: "P&Q", active: true }]),
          ],
        },
        rows: [row("cost", "i1", 100, "x&y")],
      });
      renderWithProviders(<Harness data={data} />);

      expect(one().tooltip.formatter({ name: "x&y", marker: "M" })).toBe(
        "M P&amp;Q<br/>A&lt;B: $100<br/>BETA: $0<br/>GAMMA: $0",
      );
    });

    it("reads the bar tooltip as marker, series, spoke and figure", () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, spokeField: "initiative:pair" }} />,
      );
      const { tooltip } = one();

      expect(tooltip.trigger).toBe("item");
      expect(tooltip.formatter({ marker: "M", seriesName: "capex", name: "X", value: 220 })).toBe(
        "M CapEx · X: $220",
      );
      expect(tooltip.formatter({ value: 5 })).toBe("  · : $5");
    });

    it("counts initiatives without the currency", () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, measure: "initiatives" }} />,
      );

      expect(one().tooltip.formatter({ name: "capex" })).toBe(
        " CapEx<br/>ALPHA: 1<br/>BETA: 1<br/>GAMMA: 0",
      );
      const p = within(panel(TITLE1));
      expect(p.getByText("Min: BETA 1")).toBeInTheDocument();
      expect(p.getByText("Max: ALPHA 2")).toBeInTheDocument();
    });
  });

  describe("grouped bars", () => {
    const bars = (rtl = false) => {
      hookState.isRtl = rtl;
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, spokeField: "initiative:pair" }} />,
      );
      return one();
    };

    it("draws the spokes on a category axis and the figures on a short-form value axis", () => {
      const o = bars();

      expect(o.xAxis.type).toBe("category");
      expect(o.xAxis.inverse).toBe(false);
      expect(o.xAxis.data).toEqual(["X", "Y"]);
      expect(o.yAxis.type).toBe("value");
      expect(o.yAxis.position).toBe("left");
      expect(o.yAxis.axisLabel.formatter(1234)).toBe("$1234");
      expect(o.series.map((s: any) => s.itemStyle.color)).toEqual([CAT[0], CAT[1]]);
    });

    it("mirrors the axes in a right-to-left language", () => {
      const o = bars(true);

      expect(o.xAxis.inverse).toBe(true);
      expect(o.yAxis.position).toBe("right");
    });
  });

  describe("selectors", () => {
    it("moves both radars to another radial axis and saves it", async () => {
      const spy = vi.fn();
      const { user } = renderWithProviders(<Harness data={response()} spy={spy} />);

      await user.click(within(panel(TITLE1)).getByRole("combobox", { name: "Radial axes" }));
      await user.click(await screen.findByRole("option", { name: "initiative:pair" }));

      expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, spokeField: "initiative:pair" });
      expect(one().xAxis.data).toEqual(["X", "Y"]);
      expect(two().xAxis.data).toEqual(["X", "Y"]);
    });

    it("the Scale selector offers Total and Subtotal and moves Radar 1's scale", async () => {
      const spy = vi.fn();
      const { user } = renderWithProviders(<Harness data={response()} spy={spy} />);
      expect(one().radar.indicator[0].max).toBe(140);

      await user.click(within(panel(TITLE1)).getByRole("combobox", { name: "Scale" }));
      expect(await screen.findByRole("option", { name: "Subtotal" })).toBeInTheDocument();
      await user.click(screen.getByRole("option", { name: "Total" }));

      expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, scale1: "total" });
      expect(one().radar.indicator[0].max).toBe(220);
    });

    it("moves Radar 2's scale and not Radar 1's", async () => {
      const spy = vi.fn();
      const { user } = renderWithProviders(<Harness data={response()} spy={spy} />);
      expect(two().radar.indicator[0].max).toBe(140);

      await user.click(within(panel(TITLE2)).getByRole("combobox", { name: "Scale" }));
      expect(await screen.findByRole("option", { name: "Subtotal" })).toBeInTheDocument();
      await user.click(screen.getByRole("option", { name: "Total" }));

      expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, radar2Scale: "total" });
      expect(two().radar.indicator[0].max).toBe(220);
      expect(one().radar.indicator[0].max).toBe(140);
    });

    const pick = async (
      user: ReturnType<typeof renderWithProviders>["user"],
      title: string,
      name: string,
      option: string,
    ) => {
      await user.click(within(panel(title)).getByRole("combobox", { name }));
      await user.click(await screen.findByRole("option", { name: option }));
    };
    const shown = (title: string, name: string) =>
      within(panel(title)).getByRole("combobox", { name });

    it("the radial axes of one radar move the other, and back", async () => {
      const { user } = renderWithProviders(<Harness data={response()} />);

      await pick(user, TITLE2, "Radial axes", "organization");
      expect(shown(TITLE1, "Radial axes")).toHaveTextContent("organization");
      expect(shown(TITLE2, "Radial axes")).toHaveTextContent("organization");

      await pick(user, TITLE1, "Radial axes", "Status");
      expect(shown(TITLE1, "Radial axes")).toHaveTextContent("Status");
      expect(shown(TITLE2, "Radial axes")).toHaveTextContent("Status");
    });

    it("the measure of one radar moves the other, and back", async () => {
      const { user } = renderWithProviders(<Harness data={response()} />);

      await pick(user, TITLE1, "Measure", "ERP");
      expect(shown(TITLE2, "Measure")).toHaveTextContent("ERP");

      await pick(user, TITLE2, "Measure", "Budget");
      expect(shown(TITLE1, "Measure")).toHaveTextContent("Budget");
      expect(shown(TITLE2, "Measure")).toHaveTextContent("Budget");
    });

    it("Radar 2's series is its own: Radar 1 keeps its series field", async () => {
      const spy = vi.fn();
      const { user } = renderWithProviders(<Harness data={mixed()} spy={spy} />);

      await pick(user, TITLE2, "Series", "organization");

      expect(spy).toHaveBeenLastCalledWith({ ...COST_STATE, radar2Series: "organization" });
      expect(shown(TITLE2, "Series")).toHaveTextContent("organization");
      expect(shown(TITLE1, "Series")).toHaveTextContent("Category");
      expect(two().legend.data).toEqual([UNSPECIFIED]);
      expect(one().legend.data).toEqual(["capex", "opex"]);
    });

    it("Radar 2 offers the spoke fields as series, Radar 1 its series fields", async () => {
      const { user } = renderWithProviders(<Harness data={response()} />);
      const optionsOf = async (title: string, name: string) => {
        await user.click(within(panel(title)).getByRole("combobox", { name }));
        const names = (await screen.findAllByRole("option")).map((o) => o.textContent);
        await user.keyboard("{Escape}");
        return names;
      };

      const axes = await optionsOf(TITLE1, "Radial axes");
      expect(axes).toEqual(["Status", "initiative:pair", "organization"]);
      expect(await optionsOf(TITLE2, "Series")).toEqual(axes);
      expect(await optionsOf(TITLE1, "Series")).toEqual(["Category", "Tier", "Kind"]);
    });

    it("a measure change starts both legends again and keeps Radar 2's series", async () => {
      const { user } = renderWithProviders(<Harness data={mixed()} />);
      act(() => chartTitled(TITLE2).onLegendSelectChanged?.({ selected: { x: false, y: true } }));
      toggle({ capex: false, opex: true });

      await pick(user, TITLE1, "Measure", "Number of initiatives");

      expect(shown(TITLE2, "Series")).toHaveTextContent("initiative:pair");
      expect(Object.values(two().legend.selected)).not.toContain(false);
      expect(Object.values(one().legend.selected)).not.toContain(false);
    });

    it("keeps the legend selection when only a scale or the radial axis changes", async () => {
      const { user } = renderWithProviders(<Harness data={response()} />);
      toggle({ capex: false, opex: true });

      await user.click(within(panel(TITLE1)).getByRole("combobox", { name: "Scale" }));
      await user.click(await screen.findByRole("option", { name: "Total" }));
      expect(one().legend.selected).toEqual({ capex: false, opex: true });

      await user.click(within(panel(TITLE1)).getByRole("combobox", { name: "Radial axes" }));
      await user.click(await screen.findByRole("option", { name: "organization" }));
      expect(one().legend.selected).toEqual({ capex: false, opex: true });
    });
  });

  describe("notes", () => {
    it("rounds the spread to one decimal", () => {
      renderWithProviders(<Harness data={amounts(140, 60, 60)} />);

      expect(within(panel(TITLE1)).getByText("Spread: 2.3×")).toBeInTheDocument();
    });

    it("formats the spread in the interface language", async () => {
      renderWithProviders(<Harness data={amounts(140, 60, 60)} />);

      await act(() => i18n.changeLanguage("en-u-nu-arab"));

      expect(within(panel(TITLE1)).getByText("Spread: ٢٫٣×")).toBeInTheDocument();
    });

    it("formats a count in the interface language", async () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, measure: "initiatives" }} />,
      );

      await act(() => i18n.changeLanguage("en-u-nu-arab"));

      expect(within(panel(TITLE1)).getByText("Min: BETA ١")).toBeInTheDocument();
    });

    it("adds the cost-item caveat after the stacking note, separated by a space", () => {
      renderWithProviders(
        <Harness data={response()} initial={{ ...COST_STATE, seriesField: "cost_item:kind" }} />,
      );

      expect(within(panel(TITLE1)).getByRole("button")).toHaveAccessibleName(
        "Each spoke adds up the visible series. An initiative with lines in two series counts in both. Budget lines carry no value for a cost item field and fall into Unspecified, also for the number of initiatives.",
      );
    });

    it("gives the stacking note alone for any other series field", () => {
      renderWithProviders(<Harness data={response()} />);

      expect(within(panel(TITLE1)).getByRole("button")).toHaveAccessibleName(
        "Each spoke adds up the visible series. An initiative with lines in two series counts in both.",
      );
    });
  });

  describe("ERP", () => {
    it("both radars offer ERP as the shared measure and sum the ERP rows", () => {
      renderWithProviders(
        <Harness
          data={response({ rows: [...ROWS, row("erp", "i1", 30)] })}
          initial={{ ...COST_STATE, measure: "erp" }}
        />,
      );
      expect(chartTitled(TITLE1).option.series[0].data[0].value).toEqual([30, 0, 0]);
      expect(two().series[0].data[0].value).toEqual([30, 0, 0]);
    });
  });

  describe("selection by click", () => {
    const click = (title: string, params: Record<string, unknown>) =>
      act(() => chartTitled(title).onClick?.(params));
    const ids = (s: ChartSelection) => [...s.ids].sort();

    it("the radar draws its axis names as clickable", () => {
      renderWithProviders(<Harness data={response()} />);
      expect(one().radar.triggerEvent).toBe(true);
      expect(two().radar.triggerEvent).toBe(true);
    });

    it("a spoke name selects the initiatives of that spoke", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={response()} onSelect={onSelect} />);
      click(TITLE1, { componentType: "radar", name: "BETA" });
      const picked = onSelect.mock.calls[0][0] as ChartSelection;
      expect(picked.label).toBe("BETA");
      expect(ids(picked)).toEqual(["i2"]);
    });

    it("a stacked series area selects the initiatives of that series", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={response()} onSelect={onSelect} />);
      click(TITLE1, { componentType: "series", seriesType: "radar", name: "opex" });
      const picked = onSelect.mock.calls[0][0] as ChartSelection;
      expect(picked.label).toBe("OpEx");
      expect(ids(picked)).toEqual(["i1", "i3"]);
    });

    it("a spoke click leaves out the initiatives of a series hidden in the legend", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={response()} onSelect={onSelect} />);
      toggle({ capex: true, opex: false });
      click(TITLE1, { componentType: "radar", name: "GAMMA" });
      click(TITLE1, { componentType: "radar", name: "ALPHA" });
      const [gamma, alpha] = onSelect.mock.calls.map((c) => c[0] as ChartSelection);
      expect(ids(gamma)).toEqual([]);
      expect(ids(alpha)).toEqual(["i1"]);
    });

    it("the same spoke on the two radars has two keys", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={response()} onSelect={onSelect} />);
      click(TITLE1, { componentType: "radar", name: "ALPHA" });
      click(TITLE2, { componentType: "radar", name: "ALPHA" });
      const [a, b] = onSelect.mock.calls.map((c) => (c[0] as ChartSelection).key);
      expect(a).not.toBe(b);
      expect(ids(onSelect.mock.calls[1][0])).toEqual(["i1"]);
    });

    it("Radar 2: a spoke and a stacked series select their initiatives", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={mixed()} onSelect={onSelect} />);
      click(TITLE2, { componentType: "series", seriesType: "radar", name: "x" });
      click(TITLE2, { componentType: "radar", name: "BETA" });
      const [series, spoke] = onSelect.mock.calls.map((c) => c[0] as ChartSelection);
      expect(series.key).toBe("radar2:series:x");
      expect(ids(series)).toEqual(["i1", "i3"]);
      expect(spoke.key).toBe("radar2:spoke:b");
      expect(ids(spoke)).toEqual(["i2"]);
    });

    it("Radar 2: a bar of the few-spokes chart selects its series within its spoke", () => {
      const onSelect = vi.fn();
      renderWithProviders(
        <Harness
          data={mixed()}
          initial={{ ...COST_STATE, spokeField: "initiative:pair", radar2Series: "initiative:status" }}
          onSelect={onSelect}
        />,
      );
      expect(two().series[0].type).toBe("bar");
      click(TITLE2, { componentType: "series", seriesType: "bar", seriesName: "a", dataIndex: 0 });
      const picked = onSelect.mock.calls[0][0] as ChartSelection;
      expect(picked.key).toBe("radar2:cell:a:x");
      expect(ids(picked)).toEqual(["i1"]);
    });

    it("a bar of the few-spokes chart selects its series within its spoke", () => {
      const onSelect = vi.fn();
      const two2 = select("initiative:status", "initiative", opts("a", "b"));
      const data = response({
        radar: { ...CATALOGUE, spoke_fields: [two2] },
        initiatives: [init("i1", "a"), init("i2", "b"), init("i3", "a")],
      });
      renderWithProviders(<Harness data={data} onSelect={onSelect} />);
      expect(chartTitled(TITLE1).option.series[0].type).toBe("bar");
      click(TITLE1, { componentType: "series", seriesType: "bar", seriesName: "opex", dataIndex: 0 });
      const picked = onSelect.mock.calls[0][0] as ChartSelection;
      expect(picked.label).toBe("OpEx · ALPHA");
      expect(ids(picked)).toEqual(["i1", "i3"]);
    });

    it("an axis name nobody drew selects nothing", () => {
      const onSelect = vi.fn();
      renderWithProviders(<Harness data={response()} onSelect={onSelect} />);
      click(TITLE1, { componentType: "radar", name: "NOPE" });
      expect(onSelect).not.toHaveBeenCalled();
    });
  });
});
