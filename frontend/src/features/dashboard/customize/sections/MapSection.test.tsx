import { act, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/i18n";
import type { CardType, DashboardQuery } from "@/types";
import { type ConfigDraft, measureGroup } from "../widgetConfigModel";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));

import { mockApi } from "@/test/apiMock";
import {
  APPLICATION_TYPE,
  CARD_TYPES,
  IT_COMPONENT_TYPE,
  makeCardType,
  makeField,
  makeSection,
  RELATION_TYPES,
} from "@/test/fixtures/metamodel";
import { hookState, withMetamodel } from "@/test/hooks";
import { renderWithProviders } from "@/test/render";
import MapSection from "./MapSection";
import { defaultLocationField } from "./mapFields";

const ORGANIZATION: CardType = makeCardType({
  key: "Organization",
  label: "Organization",
  fields_schema: [
    makeSection({
      fields: [
        makeField({ key: "location", label: "Location", type: "text" }),
        makeField({ key: "headCount", label: "Head Count", type: "number" }),
      ],
    }),
  ],
});
// Two text fields, neither keyed `location`: nothing to prefer.
const SITE: CardType = makeCardType({
  key: "Site",
  label: "Site",
  fields_schema: [
    makeSection({
      fields: [
        makeField({ key: "address", label: "Address", type: "text" }),
        makeField({ key: "city", label: "City", type: "text" }),
      ],
    }),
  ],
});
// A type with no text field at all cannot be mapped.
const NO_TEXT: CardType = makeCardType({
  key: "Metric",
  label: "Metric",
  fields_schema: [
    makeSection({ fields: [makeField({ key: "weight", label: "Weight", type: "number" })] }),
  ],
});

const QUERY: DashboardQuery = { card_type: "Organization", group_by: "card" };

const tc = (k: string, o?: Record<string, unknown>) => i18n.t(`common:${k}`, o) as string;

const base = {
  title: "",
  query: QUERY,
  chart: "map",
  drill: true,
  showValues: false,
  max: "",
  goodDirection: "up",
  thresholdWarn: "",
  thresholdGood: "",
  format: "number",
  maxRows: "12",
  activityFilter: "all",
  viewsFilter: "all",
  viewsQueryOnly: false,
  rankBy: "average_quality",
  minCards: "3",
  leaderboardTypes: [],
  leaderboardRoles: [],
  countingRolesOnly: true,
  flags: [],
  relationPresence: { rt: null, has: true },
  sparkline: false,
  secondary: "",
  yField: "",
  sizeField: "",
  locationField: "location",
  beneath: "",
} as ConfigDraft;

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const combo = (label: string) =>
  screen.getByRole("combobox", { name: new RegExp(`^${escapeRegExp(label)}`) });

async function options(
  user: ReturnType<typeof renderWithProviders>["user"],
  label: string,
): Promise<string[]> {
  await user.click(combo(label));
  const listbox = await screen.findByRole("listbox");
  const out = within(listbox)
    .getAllByRole("option")
    .map((o) => o.textContent ?? "");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("listbox")).not.toBeInTheDocument());
  return out;
}

async function choose(
  user: ReturnType<typeof renderWithProviders>["user"],
  label: string,
  option: string,
) {
  await user.click(combo(label));
  const listbox = await screen.findByRole("listbox");
  await user.click(within(listbox).getByRole("option", { name: option }));
  await waitFor(() => expect(screen.queryByRole("listbox")).not.toBeInTheDocument());
}

beforeEach(() => {
  hookState.reset();
  mockApi.reset();
  mockApi.on("get", "/dashboards/places/branches?*", []);
  withMetamodel([...CARD_TYPES, ORGANIZATION, NO_TEXT], RELATION_TYPES);
});

function renderSection(initial: ConfigDraft = base, extraTypes: CardType[] = []) {
  const set = vi.fn();
  const setQuery = vi.fn();
  function Harness() {
    const [draft, setDraft] = useState(initial);
    return (
      <MapSection
        draft={draft}
        set={(key, value) => {
          set(key, value);
          setDraft((d) => ({ ...d, [key]: value }));
        }}
        setQuery={(patch) => {
          setQuery(patch);
          setDraft((d) => ({ ...d, query: { ...d.query, ...patch } }));
        }}
        cardTypes={[APPLICATION_TYPE, IT_COMPONENT_TYPE, ORGANIZATION, NO_TEXT, ...extraTypes]}
        measures={["headCount"]}
      />
    );
  }
  return { ...renderWithProviders(<Harness />), set, setQuery };
}

describe("defaultLocationField", () => {
  it("prefers a field keyed location, then a type's only text field, else none", () => {
    expect(defaultLocationField(ORGANIZATION)).toBe("location");
    // IT Component has one text field, `version`.
    expect(defaultLocationField(IT_COMPONENT_TYPE)).toBe("version");
    const two = makeCardType({
      key: "Two",
      fields_schema: [makeSection({ fields: [makeField({ key: "a" }), makeField({ key: "b" })] })],
    });
    expect(defaultLocationField(two)).toBe("");
    expect(defaultLocationField(SITE)).toBe("");
    // Among several text fields, the one keyed `location` — wherever it sits.
    const hq = makeCardType({
      key: "Hq",
      fields_schema: [
        makeSection({
          fields: [
            makeField({ key: "address", type: "text" }),
            makeField({ key: "location", type: "text" }),
          ],
        }),
      ],
    });
    expect(defaultLocationField(hq)).toBe("location");
    expect(defaultLocationField(NO_TEXT)).toBe("");
    expect(defaultLocationField(undefined)).toBe("");
  });
});

const BRANCHES =
  "/dashboards/places/branches?card_type=Organization&group_by=card&location=location";
const SALES = { id: "c-sales", name: "Sales", type: "Organization", path: "Group / Sales" };
const picker = () => combo(tc("dashboard.config.beneath"));

describe("MapSection", () => {
  it("offers only types with a text field, their text fields and the numeric measures", async () => {
    const { user } = renderSection();
    expect(screen.getByTestId("config-map")).toBeInTheDocument();
    expect(screen.getByText(tc("dashboard.config.mapCardTypeHelp"))).toBeInTheDocument();
    expect(screen.getByText(tc("dashboard.config.dotSizeHelp"))).toBeInTheDocument();
    expect(screen.getByText(tc("dashboard.config.beneathHelp"))).toBeInTheDocument();
    expect(screen.getByText(tc("dashboard.config.locationFieldHelp"))).toBeInTheDocument();
    expect(screen.queryByText(tc("errors.generic"))).not.toBeInTheDocument();
    expect(combo(tc("dashboard.config.cardType"))).toHaveTextContent("Organization");
    expect(await options(user, tc("dashboard.config.cardType"))).toEqual([
      "Application",
      "IT Component",
      "Organization",
    ]);
    expect(await options(user, tc("dashboard.config.locationField"))).toEqual(["Location"]);
    expect(screen.getByTestId("config-card-type")).toBeRequired();
    expect(screen.getByTestId("config-location-field")).toBeRequired();
    expect(screen.getByTestId("config-dot-size")).not.toBeRequired();
    const sizes = await options(user, tc("dashboard.config.dotSize"));
    expect(sizes[0]).toBe(tc("dashboard.config.dotSizeCount"));
    expect(sizes).toContain("Head Count");
    expect(picker()).toBeEnabled();
    expect(picker()).toHaveAttribute("placeholder", tc("dashboard.config.beneathPlaceholder"));
    expect(mockApi.callsOf("get").map(({ path }) => path)).toEqual([BRANCHES]);
    // The measures are grouped under their kind.
    await user.click(combo(tc("dashboard.config.dotSize")));
    const listbox = await screen.findByRole("listbox");
    expect(
      within(listbox).getByText(tc(`dashboard.config.group.${measureGroup("headCount")}`)),
    ).toBeInTheDocument();
  });

  it("stores another of the type's text fields as the location", async () => {
    const { user, set } = renderSection(
      { ...base, query: { card_type: "Site", group_by: "card" }, locationField: "address" },
      [SITE],
    );
    expect(await options(user, tc("dashboard.config.locationField"))).toEqual(["Address", "City"]);
    await choose(user, tc("dashboard.config.locationField"), "City");
    expect(set).toHaveBeenLastCalledWith("locationField", "city");
  });

  it("explains that a saved branch is available only to readers with access", () => {
    const { unmount } = renderSection(base);
    expect(screen.queryByTestId("config-beneath-visible")).not.toBeInTheDocument();
    unmount();
    renderSection({ ...base, beneath: "Group" });
    expect(screen.getByTestId("config-beneath-visible")).toHaveTextContent(
      tc("dashboard.config.beneathVisible"),
    );
  });

  it("picking another type takes its default location field and drops the subtree", async () => {
    const { user, set, setQuery } = renderSection({ ...base, beneath: "Group" });
    await choose(user, tc("dashboard.config.cardType"), "IT Component");
    expect(setQuery).toHaveBeenLastCalledWith({ card_type: "ITComponent" });
    expect(set).toHaveBeenCalledWith("locationField", "version");
    expect(set).toHaveBeenLastCalledWith("beneath", "");
  });

  it("stores the size measure, and back to card count", async () => {
    const { user, set } = renderSection();
    await choose(user, tc("dashboard.config.dotSize"), "Head Count");
    expect(set).toHaveBeenLastCalledWith("sizeField", "headCount");
    await choose(user, tc("dashboard.config.dotSize"), tc("dashboard.config.dotSizeCount"));
    expect(set).toHaveBeenLastCalledWith("sizeField", "");
  });

  it("stores a picked card as its name path, shows it as a chip and clears it", async () => {
    mockApi.on("get", BRANCHES, [SALES]);
    const { user, set } = renderSection();
    await user.click(picker());
    await user.click(await screen.findByRole("option", { name: "Group / Sales" }));
    const chip = await screen.findByTestId("config-beneath-chip");
    expect(set).toHaveBeenLastCalledWith("beneath", "Group / Sales");
    expect(chip).toHaveTextContent("Group / Sales");
    expect(chip).toHaveAttribute("title", tc("dashboard.config.beneathClear"));
    expect(
      within(screen.getByTestId("config-beneath")).getByText(tc("dashboard.config.beneath")),
    ).toBeInTheDocument();
    // A pick that worked leaves no error behind.
    expect(screen.queryByText(tc("errors.generic"))).not.toBeInTheDocument();
    expect(
      screen.queryByPlaceholderText(tc("dashboard.config.beneathPlaceholder")),
    ).not.toBeInTheDocument();
    await user.click(within(chip).getByTestId("CancelIcon"));
    expect(set).toHaveBeenLastCalledWith("beneath", "");
    expect(picker()).toBeEnabled();
  });

  it("stores the server's canonical escaped path without reading the inventory or hierarchy", async () => {
    const path = "Group / A\\/B / R\\/D";
    mockApi.on("get", BRANCHES, [{ ...SALES, name: "R/D", path }]);
    const { user, set } = renderSection();
    await user.click(picker());
    await user.click(await screen.findByRole("option", { name: path }));
    expect(set).toHaveBeenLastCalledWith("beneath", path);
    expect(mockApi.callsOf("get").map((call) => call.path)).toEqual([BRANCHES]);
  });

  it.each(["Group / Sales", "Group / A\\/B / C\\\\D"])(
    "finds a pasted option after the server search for %s",
    async (path) => {
      const branch = { ...SALES, path };
      mockApi.on("get", BRANCHES, [branch]);
      const search = BRANCHES + "&" + new URLSearchParams({ search: path });
      mockApi.on("get", search, [branch, { ...branch, id: "other", path: path + " / Team" }]);
      const { user, set } = renderSection();
      await user.click(picker());
      const option = await screen.findByRole("option");
      expect(option.textContent).toBe(path);
      await user.paste(option.textContent ?? "");
      expect(await screen.findByRole("option", { name: path + " / Team" })).toBeVisible();
      await user.click(screen.getByRole("option", { name: path }));
      expect(screen.getByTestId("config-beneath-chip")).toHaveTextContent(path);
      expect(set).toHaveBeenLastCalledWith("beneath", path);
      expect(mockApi.callsOf("get").map((call) => call.path)).toEqual([BRANCHES, search]);
    },
  );

  it("uses the branch catalogue for search and keeps the filters and cost size", async () => {
    const url =
      "/dashboards/places/branches?card_type=Organization&flags=stale&group_by=card&location=location&size=costTotalAnnual";
    mockApi.on("get", url + "&search=Sales", [SALES]);
    const { user } = renderSection({ ...base, flags: ["stale"], sizeField: "costTotalAnnual" });
    await user.type(picker(), "Sales");
    expect(await screen.findByRole("option", { name: "Group / Sales" })).toBeVisible();
    expect(mockApi.callsOf("get").map(({ path }) => path)).toEqual([url, url + "&search=Sales"]);
  });

  it("drops the previous choices immediately when the measure changes", async () => {
    mockApi.on("get", BRANCHES, [SALES]);
    mockApi.on("get", BRANCHES + "&size=headCount", [{ ...SALES, path: "Other", name: "Other" }]);
    const { user, set } = renderSection();
    await user.click(picker());
    expect(await screen.findByRole("option", { name: "Group / Sales" })).toBeVisible();
    await user.keyboard("{Escape}");
    await choose(user, tc("dashboard.config.dotSize"), "Head Count");
    await user.click(picker());
    expect(await screen.findByRole("option", { name: "Other" })).toBeVisible();
    expect(screen.queryByRole("option", { name: /Sales/ })).toBeNull();
    expect(set).not.toHaveBeenCalledWith("beneath", expect.anything());
  });

  it("discards a pending branch lookup when switching card type", async () => {
    let release!: (v: unknown) => void;
    mockApi.on(
      "get",
      BRANCHES,
      () =>
        new Promise((resolve) => {
          release = resolve;
        }),
    );
    mockApi.on(
      "get",
      "/dashboards/places/branches?card_type=ITComponent&group_by=card&location=version",
      [{ id: "component", type: "ITComponent", name: "IT", path: "IT" }],
    );
    const { user, set } = renderSection();
    await choose(user, tc("dashboard.config.cardType"), "IT Component");
    await user.click(picker());
    expect(await screen.findByRole("option", { name: "IT" })).toBeVisible();
    await act(async () => release([SALES]));
    expect(screen.queryByRole("option", { name: /Sales/ })).toBeNull();
    expect(set).not.toHaveBeenCalledWith("beneath", "Group / Sales");
  });

  it.each([true, false])(
    "keeps the most recent lookup when a previous request fails=%s",
    async (fail) => {
      let finish!: () => void;
      mockApi.on(
        "get",
        BRANCHES,
        () =>
          new Promise((resolve, reject) => {
            finish = () => (fail ? reject(new Error("Hidden branch")) : resolve([SALES]));
          }),
      );
      mockApi.on("get", BRANCHES + "&search=Other", [{ ...SALES, name: "Other", path: "Other" }]);
      const { user, set } = renderSection();
      await user.type(picker(), "Other");
      const option = await screen.findByRole("option", { name: "Other" });
      await act(async () => finish());
      expect(screen.queryByText(tc("errors.generic"))).toBeNull();
      await user.click(option);
      expect(set).toHaveBeenLastCalledWith("beneath", "Other");
      expect(screen.getByTestId("config-beneath-chip")).toHaveTextContent("Other");
    },
  );

  it("never exposes an error from a refused branch search or retries against inventory", async () => {
    mockApi.fail("get", BRANCHES, 403, "Hidden branch");
    const { set } = renderSection();
    expect(await screen.findByText(tc("errors.generic"))).toBeInTheDocument();
    expect(screen.queryByText("Hidden branch")).toBeNull();
    expect(set).not.toHaveBeenCalled();
    expect(mockApi.callsOf("get").map((call) => call.path)).toEqual([BRANCHES]);
  });

  it("allows refining a search that returned the full page", async () => {
    mockApi.on(
      "get",
      BRANCHES,
      Array.from({ length: 50 }, (_, i) => ({
        ...SALES,
        id: String(i),
        path: String(i),
        name: String(i),
      })),
    );
    renderSection();
    expect(await screen.findByText(tc("dashboard.config.beneathRefine"))).toBeVisible();
  });

  it("switches the picker off until type and location are chosen", () => {
    const { unmount } = renderSection({ ...base, query: { group_by: "card" } });
    expect(picker()).toBeDisabled();
    unmount();
    renderSection({ ...base, locationField: "" });
    expect(picker()).toBeDisabled();
    expect(mockApi.callsOf("get")).toEqual([]);
  });
});
