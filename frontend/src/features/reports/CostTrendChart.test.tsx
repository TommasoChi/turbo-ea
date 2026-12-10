import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, waitFor } from "@testing-library/react";
import CostTrendChart from "./CostTrendChart";
import type { TrendSankey } from "./costTrendRows";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() }, isAbortError: () => false }));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => `$${v}` } }),
}));
// jsdom has no canvas: the chart is the shared test double, and a test reads the option the page built.
vi.mock("@/components/charts/EChart", () => import("@/test/echartMock").then((m) => m.echartModule()));
import { api } from "@/api/client";
import { echartState } from "@/test/echartMock";

/** What the chart plots: each component's per-year totals, in year order. */
const rowsOf = () =>
  Object.fromEntries(
    echartState.last().option.series.map((s: { name: string; data: number[] }) => [s.name, s.data]),
  );
const yearLabels = () => echartState.last().option.xAxis.data as string[];
const paramsOf = (path: string) => new URLSearchParams(path.split("?")[1]);
// The current fiscal year (2026) is sent without fiscal_year.
const yearOf = (path: string) => paramsOf(path).get("fiscal_year") ?? "2026";
const barKeys = () => (echartState.props.length ? echartState.last().option.series.map((s: { name: string }) => s.name) : []);
const calls = () => vi.mocked(api.get).mock.calls.map(([p]) => String(p));

const COMPONENTS = ["licenseCost", "serviceCost"];
// A stable array, as the page passes: a new `years` array is a new request.
const YEARS = [2025, 2026];
const ONE_YEAR = [2025];
const props = (over: Partial<React.ComponentProps<typeof CostTrendChart>> = {}) => ({
  typeParam: "Application",
  components: COMPONENTS,
  years: YEARS,
  currentFiscalYear: 2026,
  ...over,
});

const card = (id: string, costs: Record<string, number>) => ({ id, type: "Application", costs });
const sankey = (...cards: ReturnType<typeof card>[]): TrendSankey => ({ nodes: cards, links: [] });

const YEAR_COSTS: Record<string, Record<string, number>> = {
  "2025": { licenseCost: 100, serviceCost: 50 },
  "2026": { licenseCost: 120, serviceCost: 60 },
};
const answerPerYear = () =>
  vi.mocked(api.get).mockImplementation((path: string) =>
    Promise.resolve(sankey(card("a", YEAR_COSTS[yearOf(path)] ?? {}))) as never,
  );

beforeEach(() => {
  vi.clearAllMocks();
  echartState.reset();
  answerPerYear();
});

describe("CostTrendChart", () => {
  it("sends one Sankey request per year, without fiscal_year for the current one", async () => {
    render(<CostTrendChart {...props()} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    expect(calls()).toEqual([
      "/reports/cost-sankey?type=Application&cost_field=costTotalAnnual&fiscal_year=2025",
      "/reports/cost-sankey?type=Application&cost_field=costTotalAnnual",
    ]);
    await waitFor(() =>
      expect(rowsOf()).toEqual({ licenseCost: [100, 120], serviceCost: [50, 60] }),
    );
  });

  it("sends group_by and card_filters on every request and refetches when card_filters changes", async () => {
    const filters = JSON.stringify({ Application: { attrFilters: { status: ["active"] } } });
    const { rerender } = render(<CostTrendChart {...props({ groupBy: "provider", cardFilters: filters })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    for (const path of calls()) {
      expect(paramsOf(path).get("card_filters")).toBe(filters);
      expect(paramsOf(path).get("group_by")).toBe("provider");
    }
    rerender(<CostTrendChart {...props({ groupBy: "provider", cardFilters: undefined })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(4));
    expect(paramsOf(calls()[3]).has("card_filters")).toBe(false);
  });

  it("draws one bar per component, keyed by the technical key, with distinct colours", async () => {
    render(<CostTrendChart {...props()} />);
    await waitFor(() => expect(barKeys()).toEqual(COMPONENTS));
    const fills = echartState
      .last()
      .option.series.map((s: { itemStyle: { color: string } }) => s.itemStyle.color);
    expect(new Set(fills).size).toBe(2);
  });

  it("follows a new component list without a new request", async () => {
    const { rerender } = render(<CostTrendChart {...props()} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [100, 120], serviceCost: [50, 60] }));
    rerender(<CostTrendChart {...props({ components: ["licenseCost"] })} />);
    await waitFor(() => expect(barKeys()).toEqual(["licenseCost"]));
    expect(rowsOf()).toEqual({ licenseCost: [100, 120] });
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("does not refetch for a new array with the same components", async () => {
    const years = [2025, 2026];
    const { rerender } = render(<CostTrendChart {...props({ years })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    rerender(<CostTrendChart {...props({ years, components: [...COMPONENTS] })} />);
    await act(async () => {});
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("labels the axis with FY names", async () => {
    render(<CostTrendChart {...props({ years: [2025, 2026, 2027] })} />);
    await waitFor(() => expect(yearLabels()).toHaveLength(3));
    expect(yearLabels()).toEqual(["FY25", "FY26 - Current", "FY27 - Forecast"]);
  });

  it("sends no group_by param without a groupBy prop", async () => {
    render(<CostTrendChart {...props({ years: [2025] })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalled());
    for (const p of calls()) expect(p).not.toContain("group_by");
  });

  it("aborts the requests still in flight when the years change", async () => {
    vi.mocked(api.get).mockImplementation(() => new Promise(() => {}) as never);
    const { rerender } = render(<CostTrendChart {...props({ years: [2025] })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
    const firstSignals = vi.mocked(api.get).mock.calls.map(([, opts]) => opts?.signal);

    rerender(<CostTrendChart {...props({ years: [2026] })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));

    expect(firstSignals).toHaveLength(1);
    for (const signal of firstSignals) expect(signal?.aborted).toBe(true);
    const latestSignals = vi.mocked(api.get).mock.calls.slice(1).map(([, opts]) => opts?.signal);
    for (const signal of latestSignals) expect(signal?.aborted).toBe(false);
  });

  it("keeps the latest selection's rows when an older request resolves last", async () => {
    const pending: { year: string; resolve: (v: unknown) => void }[] = [];
    vi.mocked(api.get).mockImplementation(
      (path: string) =>
        new Promise((resolve) => {
          pending.push({ year: yearOf(path), resolve });
        }) as never,
    );
    const settle = (year: string, cost: number) =>
      pending
        .filter((p) => p.year === year)
        .forEach((p) => p.resolve(sankey(card("a", { licenseCost: cost, serviceCost: cost }))));

    const { rerender } = render(<CostTrendChart {...props({ years: [2025] })} />);
    await waitFor(() => expect(pending).toHaveLength(1));
    rerender(<CostTrendChart {...props({ years: [2026] })} />);
    await waitFor(() => expect(pending).toHaveLength(2));

    settle("2026", 7);
    const latest = { licenseCost: [7], serviceCost: [7] };
    await waitFor(() => expect(rowsOf()).toEqual(latest));

    await act(async () => {
      settle("2025", 99); // the superseded request lands last
    });
    expect(rowsOf()).toEqual(latest);
  });

  it("keeps the rows it had, and does not crash, when one year's request fails", async () => {
    const { rerender } = render(<CostTrendChart {...props()} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [100, 120], serviceCost: [50, 60] }));

    const logged = vi.spyOn(console, "error").mockImplementation(() => {}); // the hook's last-resort net
    vi.mocked(api.get).mockImplementation((path: string) =>
      yearOf(path) === "2025"
        ? (Promise.reject(new Error("boom")) as never)
        : (Promise.resolve(sankey(card("a", { licenseCost: 1, serviceCost: 1 }))) as never),
    );
    rerender(<CostTrendChart {...props({ refreshVersion: 1 })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(4));
    await waitFor(() => expect(logged).toHaveBeenCalled());
    expect(rowsOf()).toEqual({ licenseCost: [100, 120], serviceCost: [50, 60] });
    logged.mockRestore();
  });
});

describe("CostTrendChart selection and scope", () => {
  // Cards a, b under group "fin", c under "ops"; costs per card.
  const GROUPED: TrendSankey = {
    nodes: [
      card("a", { licenseCost: 10 }),
      card("b", { licenseCost: 5 }),
      card("c", { licenseCost: 7 }),
      { id: "group:fin", type: "Group" },
      { id: "group:ops", type: "Group" },
    ],
    links: [
      { source: 3, target: 0 },
      { source: 3, target: 1 },
      { source: 4, target: 2 },
    ],
  };
  const withGroups = () => vi.mocked(api.get).mockImplementation(() => Promise.resolve(GROUPED) as never);
  const one = (over: Partial<React.ComponentProps<typeof CostTrendChart>>) =>
    props({ components: ["licenseCost"], years: ONE_YEAR, ...over });

  it("sums only the selected card across years", async () => {
    withGroups();
    render(<CostTrendChart {...one({ selection: { kind: "card", id: "b" } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [5] }));
  });

  it("sums the group's members and sends group_by", async () => {
    withGroups();
    render(<CostTrendChart {...one({ groupBy: "field:dept", selection: { kind: "group", keys: ["fin"] } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [15] }));
    expect(calls()[0]).toContain("group_by=field%3Adept");
  });

  it("sums several raw group keys (Others)", async () => {
    withGroups();
    render(<CostTrendChart {...one({ selection: { kind: "group", keys: ["fin", "ops"] } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [22] }));
  });

  it("respects the scope closure", async () => {
    withGroups();
    render(<CostTrendChart {...one({ scopeIds: new Set(["a", "c"]) })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [17] }));
  });

  it("sums every card without selection or scope", async () => {
    withGroups();
    render(<CostTrendChart {...one({})} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [22] }));
  });

  it("recomputes the rows for a new selection or scope without a new request", async () => {
    withGroups();
    const { rerender } = render(<CostTrendChart {...one({})} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [22] }));
    rerender(<CostTrendChart {...one({ selection: { kind: "card", id: "b" } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [5] }));
    rerender(<CostTrendChart {...one({ scopeIds: new Set(["a"]) })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [10] }));
    expect(api.get).toHaveBeenCalledTimes(1);
  });
});

describe("CostTrendChart grouped by provider", () => {
  // Card "a" is split over two providers: one link per share, each with its own costs.
  const SHARES: TrendSankey = {
    nodes: [
      card("a", { licenseCost: 100 }),
      card("b", { licenseCost: 5 }),
      { id: "group:p1", type: "Group" },
      { id: "group:p2", type: "Group" },
    ],
    links: [
      { source: 2, target: 0, costs: { licenseCost: 70 } },
      { source: 3, target: 0, costs: { licenseCost: 30 } },
      { source: 3, target: 1, costs: { licenseCost: 5 } },
    ],
  };
  const withShares = () => vi.mocked(api.get).mockImplementation(() => Promise.resolve(SHARES) as never);
  const provider = (over: Partial<React.ComponentProps<typeof CostTrendChart>>) =>
    props({ components: ["licenseCost"], years: ONE_YEAR, groupBy: "provider", ...over });

  it("a drilled provider group shows that group's shares", async () => {
    withShares();
    render(<CostTrendChart {...provider({ selection: { kind: "group", keys: ["p2"] } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [35] }));
    expect(calls()[0]).toContain("group_by=provider");
  });

  it("keeps the rows of the previous grouping until the answers of the new one land", async () => {
    withShares();
    const selection = { kind: "group", keys: ["p2"] } as const;
    const { rerender } = render(<CostTrendChart {...provider({ groupBy: "field:x", selection })} />);
    // By field both cards sit in group p2, whole.
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [105] }));
    let land: (r: TrendSankey) => void = () => {};
    vi.mocked(api.get).mockImplementation(() => new Promise((res) => { land = res as never; }));
    rerender(<CostTrendChart {...provider({ groupBy: "provider", selection })} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    expect(rowsOf()).toEqual({ licenseCost: [105] });
    await act(async () => land(SHARES));
    // By provider only p2's shares count: 30 + 5.
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [35] }));
  });

  it("a card split over two providers sums to its whole cost", async () => {
    withShares();
    render(<CostTrendChart {...provider({ selection: { kind: "card", id: "a" } })} />);
    await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [100] }));
  });
});

it("refetches every year when the refresh version changes", async () => {
  const years = [2025, 2026];
  const { rerender } = render(<CostTrendChart {...props({ years, refreshVersion: 0 })} />);
  await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
  await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [100, 120], serviceCost: [50, 60] }));
  vi.mocked(api.get).mockImplementation((path: string) =>
    Promise.resolve(sankey(card("a", { licenseCost: Number(yearOf(path)) / 100, serviceCost: 7 }))) as never,
  );
  rerender(<CostTrendChart {...props({ years, refreshVersion: 1 })} />);
  await waitFor(() => expect(api.get).toHaveBeenCalledTimes(4));
  await waitFor(() => expect(rowsOf()).toEqual({ licenseCost: [20.25, 20.26], serviceCost: [7, 7] }));
});
