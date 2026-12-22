import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { api } from "@/api/client";
import { MemoryRouter } from "react-router";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// ---------------------------------------------------------------------------
// Mocks — keep AttributeSection REAL (so hiddenFieldKeys is actually honored),
// stub every other section/tab and the heavy hooks.
// ---------------------------------------------------------------------------

vi.mock("@/api/client", () => ({
  api: { get: vi.fn().mockResolvedValue([]), patch: vi.fn(), post: vi.fn(), delete: vi.fn() },
  ApiError: class extends Error {},
  isAbortError: () => false,
}));

vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: vi.fn() }));
vi.mock("@/hooks/useCalculatedFields", () => ({
  useCalculatedFields: () => ({ calculatedFields: {}, isCalculated: () => false, loading: false }),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => "$" + v }, fmtShort: (v: number) => `$${v}`, symbol: "$", currency: "USD" }),
}));
const pml = vi.hoisted(() => ({ enabled: false, canView: true, canManage: true, canComments: true, canAutomations: true }));
const sectionGroups = vi.hoisted(() => ({ value: undefined as string[] | undefined }));
const commentsReply = vi.hoisted(() => ({ value: [] as unknown }));
const completionReply = vi.hoisted(() => ({ value: { completion: 40, wbs_count: 3 } as unknown }));
const reportsReply = vi.hoisted(() => ({ value: [] as unknown }));
const risksReply = vi.hoisted(() => ({ value: [] as unknown }));
const comparisonReply = vi.hoisted(() => ({ value: undefined as unknown }));
vi.mock("@/hooks/usePpmEnabled", () => ({ usePpmEnabled: () => ({ ppmEnabled: pml.enabled }) }));
vi.mock("@/hooks/useGrcEnabled", () => ({ useGrcEnabled: () => ({ grcEnabled: false }) }));
vi.mock("@/hooks/useCardTabActivity", () => ({
  useCardTabActivity: () => ({ hasUpdates: () => false, noteVisit: () => {} }),
}));
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => null,
  useAuthContext: () => ({ user: { id: "u1", permissions: { "*": true } } }),
}));
vi.mock("@/hooks/usePermissions", () => ({ usePermissions: () => ({ can: (permission: string) => permission === "ppm.view" ? pml.canView : permission === "ppm.manage" ? pml.canManage : permission === "comments.view" ? pml.canComments : permission === "automations.view" ? pml.canAutomations : true }) }));

vi.mock("@/features/ppm/PpmInitiativeTimeline", () => ({ default: ({ schedule }: { schedule?: { start_date?: string; actual_start_date?: string } }) => <span data-testid="initiative-timeline">{schedule?.start_date} {schedule?.actual_start_date}</span> }));
vi.mock("@/features/ppm/PpmCostTab", () => ({ default: () => <div>Cost tab content</div> }));
vi.mock("@/features/ppm/PpmGanttTab", () => ({ default: () => <div>Gantt tab content</div> }));
vi.mock("@/features/ppm/PpmRiskTab", () => ({ default: () => <div>Risk tab content</div> }));
vi.mock("@/features/ppm/StatusReportDialog", () => ({
  default: ({ initiativeId, report, onSaved, onClose }: { initiativeId: string; report?: unknown; onSaved: () => void; onClose: () => void }) => (
    <div role="dialog" aria-label="report editor" data-initiative={initiativeId} data-edit={String(!!report)}>
      <button onClick={onSaved}>save report</button>
      <button onClick={onClose}>close editor</button>
    </div>
  ),
}));
vi.mock("@/components/EolLinkSection", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessFlowTab", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessAssessmentPanel", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/SoAWTab", () => ({ default: () => null }));

// Real AttributeSection; everything else in the barrel stubbed to null so we
// don't drag in React Flow / heavy tab deps.
vi.mock("@/features/cards/sections", async () => {
  const mod = (await vi.importActual(
    "@/features/cards/sections/AttributeSection",
  )) as { default: unknown };
  const stub = () => null;
  return {
    AttributeSection: mod.default,
    DescriptionSection: stub,
    LifecycleSection: stub,
    HierarchySection: stub,
    SuccessorsSection: stub,
    RelationsSection: ({ initialExpanded }: { initialExpanded: boolean }) => (
      <div data-testid="relations" data-expanded={initialExpanded} />
    ),
    LayeredDependencySection: stub,
    CommentsTab: stub,
    TodosTab: stub,
    StakeholdersTab: stub,
    ResourcesTab: stub,
    AdrsTab: stub,
    HistoryTab: stub,
    RisksTab: stub,
    ComplianceTab: stub,
    TagsSection: stub,
    DataQualityPill: stub,
  };
});

import Box from "@mui/material/Box";
import { useMetamodel } from "@/hooks/useMetamodel";
import { registerExtension, resetExtensionHost, UI_SDK_VERSION } from "@/lib/extensionHost";
import type { Card } from "@/types";
import CardDetailContent from "./CardDetailContent";

const APP_TYPE = {
  key: "Application",
  label: "Application",
  icon: "apps",
  color: "#0f7eb5",
  has_hierarchy: false,
  subtypes: [],
  fields_schema: [
    {
      section: "Indicators",
      fields: [
        { key: "fieldA", label: "Indicator A", type: "text" },
        { key: "fieldB", label: "Indicator B", type: "text" },
      ],
    },
  ],
  section_config: {},
};

const card = {
  id: "card-1",
  name: "My App",
  type: "Application",
  description: "",
  status: "ACTIVE",
  approval_status: "DRAFT",
  data_quality: 50,
  lifecycle: {},
  attributes: { fieldA: "a", fieldB: "b" },
  tags: [],
  stakeholders: [],
} as unknown as Card;

const perms = {
  can_view: true,
  can_edit: true,
  can_view_costs: true,
  can_edit_costs: true,
} as unknown as Parameters<typeof CardDetailContent>[0]["perms"];

/** A headless provider that reports `keys` hidden for extension `daaf` on mount. */
function hideProvider(keys: string[]) {
  return function Provider({ report }: { report: (k: string, ks: string[]) => void }) {
    React.useEffect(() => {
      report("daaf", keys);
    }, [report]);
    return null;
  };
}

function renderContent(boScoped = false) {
  return render(
    <MemoryRouter>
      <CardDetailContent card={card} perms={perms} onCardUpdate={() => {}} showLdvSection={false} boScoped={boScoped} />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  resetExtensionHost();
  pml.enabled = false;
  pml.canView = true;
  pml.canManage = true;
  completionReply.value = { completion: 40, wbs_count: 3 };
  reportsReply.value = [];
  risksReply.value = [];
  comparisonReply.value = undefined;
  commentsReply.value = [];
  pml.canComments = true;
  pml.canAutomations = true;
  vi.mocked(api.get).mockReset().mockResolvedValue([]);
  vi.mocked(useMetamodel).mockReturnValue({
    types: [APP_TYPE],
    relationTypes: [],
    loading: false,
    getType: (k: string) => (k === "Application" ? APP_TYPE : undefined),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  } as unknown as ReturnType<typeof useMetamodel>);
});

describe("CardDetailContent extension field visibility", () => {
  it("shows the BO relationships above the other sections in the diagram panel", async () => {
    renderContent(true);
    const relations = screen.getByTestId("relations");
    const attributes = await screen.findByText("Indicators");
    expect(relations).toHaveAttribute("data-expanded", "true");
    expect(relations.compareDocumentPosition(attributes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("keeps inventory extension providers and header slots out of a scoped card", async () => {
    registerExtension("daaf", {
      key: "daaf",
      sdkVersion: UI_SDK_VERSION,
      fieldVisibility: hideProvider(["fieldB"]),
      slots: [{ slot: "card.detail.header", id: "scoped", component: () => <span>Inventory slot</span> }],
    });

    renderContent(true);

    expect(await screen.findByText("Indicator A")).toBeInTheDocument();
    expect(screen.getByText("Indicator B")).toBeInTheDocument();
    expect(screen.queryByText("Inventory slot")).not.toBeInTheDocument();
  });

  it("shows all fields when no provider hides anything", async () => {
    renderContent();
    expect(await screen.findByText("Indicator A")).toBeInTheDocument();
    expect(screen.getByText("Indicator B")).toBeInTheDocument();
    expect(screen.getByText("Indicators")).toBeInTheDocument();
  });

  it("hides a field a provider reports, keeps the rest", async () => {
    registerExtension("daaf", {
      key: "daaf",
      sdkVersion: UI_SDK_VERSION,
      fieldVisibility: hideProvider(["fieldB"]),
    });
    renderContent();
    // The section + the non-hidden field stay; the reported field disappears.
    expect(await screen.findByText("Indicator A")).toBeInTheDocument();
    expect(screen.getByText("Indicators")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Indicator B")).not.toBeInTheDocument());
  });

  it("collapses the whole section when a provider hides all its fields", async () => {
    registerExtension("daaf", {
      key: "daaf",
      sdkVersion: UI_SDK_VERSION,
      fieldVisibility: hideProvider(["fieldA", "fieldB"]),
    });
    renderContent();
    // Section header and both fields are gone once every field is hidden.
    await waitFor(() => expect(screen.queryByText("Indicators")).not.toBeInTheDocument());
    expect(screen.queryByText("Indicator A")).not.toBeInTheDocument();
    expect(screen.queryByText("Indicator B")).not.toBeInTheDocument();
  });
});

describe("CardDetailContent extension header slot", () => {
  const Chip = ({ label }: { label: string }) => <span>{label}</span>;

  it("lays several contributions out in one row", async () => {
    registerExtension("one", {
      key: "one",
      sdkVersion: UI_SDK_VERSION,
      slots: [
        { slot: "card.detail.header", id: "a", component: () => <Chip label="chip-a" /> },
      ],
    });
    registerExtension("two", {
      key: "two",
      sdkVersion: UI_SDK_VERSION,
      slots: [
        { slot: "card.detail.header", id: "b", component: () => <Chip label="chip-b" /> },
      ],
    });
    renderContent();
    const chipA = await screen.findByText("chip-a");
    const chipB = screen.getByText("chip-b");
    const row = screen.getByTestId("card-header-slot");
    // Both live in the SAME container, and that container is a flex row — the
    // thing that stops two extensions' chips stacking on separate lines.
    expect(row).toContainElement(chipA);
    expect(row).toContainElement(chipB);
    expect(row).toHaveStyle({ display: "flex" });
  });

  it("neutralises a contribution's own margin so old bundles still line up", async () => {
    // `align-items: center` centres a flex item's MARGIN box, so a contribution
    // that spaces itself — as every extension built before this row does —
    // renders higher than a margin-less sibling. Measured in Chromium with the
    // shapes actually installed (12px band / no margin / 8px band): three
    // baselines 6px apart before this rule, one baseline after.
    //
    // jsdom has no layout engine and only a partial cascade — it does not apply
    // a child-combinator rule to `getComputedStyle` — so what is checkable HERE
    // is that the rule is emitted against the row's own class, doubled for
    // specificity so it outranks the child's own emotion class. The layout
    // consequence is proven in the browser, not here.
    registerExtension("one", {
      key: "one",
      sdkVersion: UI_SDK_VERSION,
      slots: [
        {
          slot: "card.detail.header",
          id: "banded",
          component: () => (
            <Box data-testid="banded" sx={{ mb: 1.5 }}>
              chip-a
            </Box>
          ),
        },
      ],
    });
    renderContent();
    await screen.findByTestId("banded");
    const row = screen.getByTestId("card-header-slot");
    const rowClass = [...row.classList].find((c) => c.startsWith("css-"));
    const css = [...document.querySelectorAll("style")].map((s) => s.textContent).join("");
    // `.css-x.css-x>*{margin:0px}` — (0,2,0) beats the child's own (0,1,0),
    // which a single `& > *` would only tie with and lose on source order.
    expect(css).toContain(`.${rowClass}.${rowClass}>*{margin:0px;}`);
  });

  it("leaves the row empty when a contribution renders nothing", async () => {
    registerExtension("one", {
      key: "one",
      sdkVersion: UI_SDK_VERSION,
      slots: [{ slot: "card.detail.header", id: "a", component: () => null }],
    });
    renderContent();
    // `&:empty` then hides the band, so an undecorated card keeps no stray margin.
    await waitFor(() => expect(screen.getByTestId("card-header-slot")).toBeEmptyDOMElement());
  });
});

describe("CardDetailContent automation runs chip", () => {
  const runs = { count: 2, last_state: "done", last_rule_name: "R", last_started_at: null };
  const asked = () => vi.mocked(api.get).mock.calls.filter(([path]) => String(path).startsWith("/automations/"));
  beforeEach(() => {
    vi.mocked(api.get).mockImplementation(async (path: string) => (path.startsWith("/automations/") ? runs : []));
  });

  it("puts the chip first in the header row, before the extension slot", async () => {
    registerExtension("one", {
      key: "one",
      sdkVersion: UI_SDK_VERSION,
      slots: [{ slot: "card.detail.header", id: "a", component: () => <span>slot-chip</span> }],
    });
    renderContent();
    const chip = await screen.findByRole("link", { name: /2 automation runs/ });
    const row = screen.getByTestId("card-header-slot");
    expect(row.firstElementChild).toBe(chip);
    expect(row).toContainElement(screen.getByText("slot-chip"));
  });

  it("shows it on the PPM initiative page's card tab", async () => {
    render(
      <MemoryRouter>
        <CardDetailContent card={{ ...card, type: "Initiative" }} perms={perms} onCardUpdate={() => {}} showBpmTabs={false} showPpmTab={false} />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("link", { name: /2 automation runs/ })).toHaveAttribute("href", "/admin/automations/activity?card=card-1");
  });

  it("asks for nothing without automations.view", async () => {
    pml.canAutomations = false;
    renderContent();
    await screen.findByText("Indicator A");
    expect(asked()).toHaveLength(0);
    expect(screen.getByTestId("card-header-slot")).toBeEmptyDOMElement();
  });

  it("asks for nothing on a scoped card", async () => {
    renderContent(true);
    await screen.findByText("Indicator A");
    expect(asked()).toHaveLength(0);
  });
});

describe("CardDetailContent Initiative summaries", () => {
  function initiative(summaryConfig = {}, canViewCosts = true, schedule = {}, permsOverride: Record<string, boolean> = {}, withSummary = true, hiddenDates: string[] = []) {
    const type = {
      ...APP_TYPE, key: "Initiative",
      fields_schema: [{
        section: "Cost & Timeline", groups: sectionGroups.value, fields: [
          { key: "costBudget", label: "Budget", type: "cost" },
          { key: "costActual", label: "Actual Cost", type: "cost" },
          { key: "startDate", label: "Start Date", type: "date" },
          { key: "actualStart", label: "Actual Start", type: "date" },
          { key: "endDate", label: "End Date", type: "date" },
          { key: "actualEnd", label: "Actual End", type: "date" },
        ],
      }],
      section_config: summaryConfig,
      subtypes: hiddenDates.length ? [{ key: "s", label: "S", hidden_fields: hiddenDates }] : [],
    };
    vi.mocked(useMetamodel).mockReturnValue({
      ...vi.mocked(useMetamodel)(), getType: () => type,
    } as unknown as ReturnType<typeof useMetamodel>);
    vi.mocked(api.get).mockImplementation(async (path) => path.endsWith("/financials")
      ? {
        initiative_id: card.id,
        card_comparison: comparisonReply.value ?? {
          budget: { capex: "60", opex: "40", total: "100", derived: false },
          actual: { capex: "30", opex: "40", total: "70", derived: false },
          erp: { capex: "10", opex: "25", total: "35", derived: false },
        },
      }
      : path.endsWith("/comments") ? commentsReply.value
      : path.endsWith("/completion")
        ? (completionReply.value instanceof Error ? Promise.reject(completionReply.value) : completionReply.value)
        : path.endsWith("/schedule")
        ? { initiative_id: card.id, start_date: "2026-04-01", actual_start_date: "2026-05-15", ...schedule }
        : path.endsWith("/reports") ? (reportsReply.value instanceof Error ? Promise.reject(reportsReply.value) : reportsReply.value)
        : path.endsWith("/risks") ? (risksReply.value instanceof Error ? Promise.reject(risksReply.value) : risksReply.value) : []);
    const record = { ...card, type: "Initiative", subtype: hiddenDates.length ? "s" : undefined, attributes: {
      costBudget: 100, costActual: 70, costErp: 35, startDate: "2026-04-01", actualStart: "2026-05-15",
      endDate: "2026-09-30", actualEnd: "2026-10-15",
    } };
    vi.mocked(api.patch).mockResolvedValue(record);
    return render(<MemoryRouter><CardDetailContent card={record} perms={{ ...perms, can_view_costs: canViewCosts, ...permsOverride }}
      onCardUpdate={() => {}} showLdvSection={false} showPpmTab={false} {...(withSummary ? { showPpmSummary: true } : {})} /></MemoryRouter>);
  }

  it("places the Total budget bar and the Timeline inside the configured groups", async () => {
    pml.enabled = true;
    initiative();
    const summary = screen.getByRole("button", { name: /cost & timeline/i }).closest(".MuiAccordion-root");
    const total = await screen.findByText("Total", { exact: true });
    expect(summary).toContainElement(total);
    expect(summary).toContainElement(await screen.findByTestId("initiative-timeline"));
    const group = screen.getByText("Cost", { exact: true }).parentElement?.parentElement;
    expect(group).toContainElement(total);
    expect(screen.getByText("Timeline", { exact: true }).parentElement?.parentElement).toContainElement(
      screen.getByTestId("initiative-timeline"),
    );
  });

  it("offers Cost, Timeline, Health Summary and Risk Management management for the initiative", async () => {
    pml.enabled = true;
    initiative();
    const summary = screen.getByRole("button", { name: /cost & timeline/i }).closest(".MuiAccordion-root")!;
    await waitFor(() => expect(screen.getAllByRole("button", { name: /manage/i })).toHaveLength(4));
    expect(summary).toContainElement(screen.getByText("Health Summary"));
    expect(summary).toContainElement(screen.getByText("Risk Management"));
    const manageHealth = screen.getByRole("button", { name: /manage health summary/i });
    expect(manageHealth.parentElement).toBe(screen.getByText("Health Summary").parentElement);
    const costHeading = screen.getByText("Cost", { exact: true });
    const timelineHeading = screen.getByText("Timeline", { exact: true });
    expect(screen.getByRole("button", { name: /manage budget & costs/i }).parentElement).toBe(costHeading.parentElement);
    expect(screen.getByRole("button", { name: /manage timeline/i }).parentElement).toBe(timelineHeading.parentElement);
    fireEvent.click(screen.getByRole("button", { name: /manage budget & costs/i }));
    expect(await screen.findByRole("dialog", { name: /budget & costs/i })).toBeInTheDocument();
    expect(await screen.findByText("Cost tab content")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /manage timeline/i }));
    expect(await screen.findByRole("dialog", { name: /gantt/i })).toBeInTheDocument();
    expect(await screen.findByText("Gantt tab content")).toBeInTheDocument();
  });

  it("the full card page shows Health Summary and Risk Management for an Initiative", async () => {
    pml.enabled = true;
    reportsReply.value = [{ id: "r1", report_date: "2026-03-01", created_at: "x", schedule_health: "onTrack", scope_health: "onTrack", cost_health: null, summary: "Latest words", accomplishments: "", next_steps: "" }];
    initiative();
    expect(await screen.findByText("Latest words")).toBeInTheDocument();
    expect(screen.getByText("Risk Management")).toBeInTheDocument();
    const accordion = screen.getByRole("button", { name: /cost & timeline/i }).closest(".MuiAccordion-root")!;
    const health = screen.getByText("Health Summary");
    expect(accordion).toContainElement(health);
    const lastGroup = screen.getByText("Cost", { exact: true }).parentElement!.parentElement!;
    expect(lastGroup.compareDocumentPosition(health) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(health.compareDocumentPosition(screen.getByText("Risk Management")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith(`/ppm/initiatives/${card.id}/risks`, expect.anything());
  });

  it("draws Health Summary, Risk Management and Comments at the position of the section group of that name", async () => {
    pml.enabled = true;
    sectionGroups.value = ["Cost", "Timeline", " comments ", "Risk Management", "Health Summary"];
    commentsReply.value = [];
    try {
      initiative();
      const comments = await screen.findByText("No comments yet.");
      const risk = screen.getByText("Risk Management");
      const health = screen.getByText("Health Summary");
      const after = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
      expect(after(screen.getByTestId("initiative-timeline"), comments)).toBe(true);
      expect(after(comments, risk)).toBe(true);
      expect(after(risk, health)).toBe(true);
      expect(screen.getAllByText("Health Summary")).toHaveLength(1);
    } finally {
      sectionGroups.value = undefined;
    }
  });

  it("shows the two latest comments in the section and View all opens the Comments tab", async () => {
    pml.enabled = true;
    commentsReply.value = [1, 2, 3].map((n) => ({ id: `c${n}`, card_id: card.id, user_id: "u", user_display_name: "Ada", content: `Remark ${n}`, replies: [] }));
    initiative();
    const accordion = screen.getByRole("button", { name: /cost & timeline/i }).closest(".MuiAccordion-root")!;
    const first = await screen.findByText("Remark 1");
    expect(accordion).toContainElement(first);
    expect(screen.getByText("Remark 2")).toBeInTheDocument();
    expect(screen.queryByText("Remark 3")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View all" }));
    await waitFor(() => expect(screen.getByRole("tab", { name: /^comments/i })).toHaveAttribute("aria-selected", "true"));
  });

  it("shows no Comments group, and reads no comments, without comments.view", async () => {
    pml.enabled = true;
    pml.canComments = false;
    try {
      initiative();
      expect(await screen.findByText("Risk Management")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "View all" })).not.toBeInTheDocument();
      expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/comments$/), expect.anything());
    } finally {
      pml.canComments = true;
    }
  });

  it("the side panel does not", async () => {
    pml.enabled = true;
    initiative({}, true, {}, {}, false);
    expect(await screen.findByTestId("initiative-timeline")).toBeInTheDocument();
    expect(screen.queryByText("Health Summary")).not.toBeInTheDocument();
    expect(screen.queryByText("Risk Management")).not.toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/(risks|reports)$/), expect.anything());
  });

  it("Manage in Health Summary opens the status report editor and a save refreshes the summary", async () => {
    pml.enabled = true;
    initiative();
    fireEvent.click(await screen.findByRole("button", { name: /manage health summary/i }));
    const dialog = await screen.findByRole("dialog", { name: "report editor" });
    expect(dialog).toHaveAttribute("data-initiative", card.id);
    expect(dialog).toHaveAttribute("data-edit", "false");
    const reads = () => vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith("/reports")).length;
    const before = reads();
    fireEvent.click(screen.getByRole("button", { name: "save report" }));
    await waitFor(() => expect(reads()).toBeGreaterThan(before));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("Manage in Risk Management opens the popup on the risks tab", async () => {
    pml.enabled = true;
    initiative();
    fireEvent.click(await screen.findByRole("button", { name: /manage risks/i }));
    expect(await screen.findByRole("dialog", { name: /risk management/i })).toBeInTheDocument();
    expect(await screen.findByText("Risk tab content")).toBeInTheDocument();
  });

  it("both Manage buttons are absent without ppm.manage and can_edit", async () => {
    pml.enabled = true;
    pml.canManage = false;
    const view = initiative();
    expect(await screen.findByText("Risk Management")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage health summary|manage risks/i })).not.toBeInTheDocument();
    view.unmount();
    pml.canManage = true;
    initiative({}, true, {}, { can_edit: false });
    expect(await screen.findByText("Risk Management")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage health summary|manage risks/i })).not.toBeInTheDocument();
  });

  it("Risk Management renders for a user without cost view", async () => {
    pml.enabled = true;
    initiative({}, false);
    expect(await screen.findByText("Risk Management")).toBeInTheDocument();
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith(`/ppm/initiatives/${card.id}/risks`, expect.anything());
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/financials$/), expect.anything());
  });

  it("keeps initiative summaries visible without offering management to viewers", async () => {
    pml.enabled = true;
    pml.canManage = false;
    initiative();
    expect(await screen.findByTestId("initiative-timeline")).toBeInTheDocument();
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage timeline/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage health summary/i })).not.toBeInTheDocument();
  });

  it("offers Timeline and Health Summary management only with card edit", async () => {
    pml.enabled = true;
    initiative({}, true, {}, { can_edit: false });
    expect(await screen.findByTestId("initiative-timeline")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage timeline/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage health summary/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /manage budget & costs/i })).toBeInTheDocument();
  });

  it("offers the cost Manage only to who can edit costs, and keeps Timeline for a card editor", async () => {
    pml.enabled = true;
    initiative({}, true, {}, { can_edit_costs: false });
    expect(await screen.findByRole("button", { name: /manage timeline/i })).toBeInTheDocument();
    expect(await screen.findByText("Total", { exact: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage budget & costs/i })).not.toBeInTheDocument();
  });

  it("offers the cost Manage to a cost editor without card edit, and no other Manage", async () => {
    pml.enabled = true;
    initiative({}, true, {}, { can_edit: false, can_edit_costs: true });
    expect(await screen.findByRole("button", { name: /manage budget & costs/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage timeline/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage health summary/i })).not.toBeInTheDocument();
  });

  it("offers no cost Manage without ppm.manage even for a cost editor", async () => {
    pml.enabled = true;
    pml.canManage = false;
    initiative();
    expect(await screen.findByText("Total", { exact: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage budget & costs/i })).not.toBeInTheDocument();
  });

  it("takes the Cost dot from the latest report, not from a second schedule read", async () => {
    pml.enabled = true;
    reportsReply.value = [{ id: "r1", report_date: "2026-03-01", created_at: "x", schedule_health: "onTrack", scope_health: "onTrack", cost_health: "atRisk", summary: "", accomplishments: "", next_steps: "" }];
    initiative();
    expect(await screen.findByText("Cost", { selector: ".MuiTypography-body2" })).toBeInTheDocument();
    expect(screen.queryByText("No status reports yet")).not.toBeInTheDocument();
    await screen.findByTestId("initiative-timeline");
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith("/schedule"))).toHaveLength(1);
  });

  it("shows no Cost dot when the report carries no cost health", async () => {
    pml.enabled = true;
    reportsReply.value = [{ id: "r1", report_date: "2026-03-01", created_at: "x", schedule_health: "onTrack", scope_health: "onTrack", cost_health: null, summary: "", accomplishments: "", next_steps: "" }];
    initiative({}, false);
    await screen.findByText("Schedule", { selector: ".MuiTypography-body2" });
    expect(screen.queryByText("Cost", { selector: ".MuiTypography-body2" })).not.toBeInTheDocument();
  });

  it("keeps Health Summary and Risk Management when a subtype hides every date field", async () => {
    pml.enabled = true;
    initiative({}, true, {}, {}, true, ["startDate", "actualStart", "endDate", "actualEnd"]);
    expect(await screen.findByText("Risk Management")).toBeInTheDocument();
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    // The section is open on the cost fields, so the absent dates are really hidden.
    expect(screen.getAllByText("Actual Cost").length).toBeGreaterThan(0);
    for (const label of ["Start Date", "Actual Start", "End Date", "Actual End"]) {
      expect(screen.queryByText(label)).not.toBeInTheDocument();
    }
  });

  it("says so when the status reports cannot be read, instead of claiming there are none", async () => {
    pml.enabled = true;
    reportsReply.value = new Error("Reports unavailable");
    initiative();
    expect(await screen.findByText("Reports unavailable")).toBeInTheDocument();
    expect(screen.queryByText("No status reports yet")).not.toBeInTheDocument();
  });

  it("says so when the risks cannot be read, instead of loading forever", async () => {
    pml.enabled = true;
    risksReply.value = new Error("Risks unavailable");
    initiative();
    expect(await screen.findByText("Risks unavailable")).toBeInTheDocument();
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument();
  });

  it("closes an open management dialog when the initiative changes", async () => {
    pml.enabled = true;
    const view = initiative();
    fireEvent.click(await screen.findByRole("button", { name: /manage timeline/i }));
    expect(await screen.findByRole("dialog", { name: /gantt/i })).toBeInTheDocument();
    const other = { ...card, id: "other-initiative", type: "Initiative" };
    view.rerender(<MemoryRouter><CardDetailContent card={other} perms={perms}
      onCardUpdate={() => {}} showLdvSection={false} showPpmTab={false} /></MemoryRouter>);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("closes an open management dialog when PML permission is lost", async () => {
    pml.enabled = true;
    const view = initiative();
    fireEvent.click(await screen.findByRole("button", { name: /manage timeline/i }));
    expect(await screen.findByRole("dialog", { name: /gantt/i })).toBeInTheDocument();
    pml.canView = false;
    const record = { ...card, type: "Initiative" };
    view.rerender(<MemoryRouter><CardDetailContent card={record} perms={perms}
      onCardUpdate={() => {}} showLdvSection={false} showPpmTab={false} /></MemoryRouter>);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("keeps ordinary Metamodel fields when PML is disabled", () => {
    initiative();
    expect(screen.getByText("Actual Cost")).toBeInTheDocument();
    expect(screen.getByText("Actual Start")).toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/(financials|schedule|completion|risks|reports)$/), expect.anything());
    expect(screen.queryByText("Total", { exact: true })).not.toBeInTheDocument();
    expect(screen.queryByTestId("initiative-timeline")).not.toBeInTheDocument();
  });

  it("does not mount private requests on hidden sections or without PML access", () => {
    pml.enabled = true;
    const view = initiative({ "custom:0": { hidden: true } });
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/(financials|schedule|completion|risks|reports)$/), expect.anything());
    view.unmount();
    pml.canView = false;
    initiative();
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/(financials|schedule|completion|risks|reports)$/), expect.anything());
  });

  it("refreshes the same Initiative schedule after saving the date without requesting financials for restricted readers", async () => {
    pml.enabled = true;
    initiative({}, false);
    const schedule = await screen.findByTestId("initiative-timeline");
    expect(schedule).toHaveTextContent("2026-05-15");
    expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/\/financials$/), expect.anything());
    vi.mocked(api.get).mockImplementation(async (path) => path.endsWith("/schedule")
      ? { initiative_id: card.id, start_date: "2026-04-01", actual_start_date: "2026-06-02" }
      : []);
    const accordion = schedule.closest<HTMLElement>(".MuiAccordion-root");
    if (accordion) accordion.scrollIntoView = vi.fn();
    fireEvent.click(screen.getByRole("button", { name: "edit" }));
    fireEvent.change(screen.getByLabelText("Actual Start"), { target: { value: "2026-06-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByTestId("initiative-timeline")).toHaveTextContent("2026-06-02"));
    expect(screen.getByTestId("initiative-timeline")).toHaveTextContent("2026-04-01");
    expect(api.patch).toHaveBeenCalledWith("/cards/" + card.id, expect.objectContaining({ attributes: expect.objectContaining({ actualStart: "2026-06-02" }) }));
  });

  it("the Cost group shows one Total budget bar for a user with cost view", async () => {
    pml.enabled = true;
    initiative();
    const total = await screen.findByText("Total", { exact: true });
    const group = screen.getByText("Cost", { exact: true }).parentElement?.parentElement as HTMLElement;
    expect(group).toContainElement(total);
    expect(within(group).getAllByRole("progressbar")).toHaveLength(2);
    expect(within(group).getByText("ERP")).toBeInTheDocument();
    expect(screen.queryByText("CapEx")).not.toBeInTheDocument();
    expect(screen.queryByText("OpEx")).not.toBeInTheDocument();
    expect(within(group).getByText("Budget")).toBeInTheDocument();
    expect(within(group).getByText("Actual Cost")).toBeInTheDocument();
  });

  it("feeds the Total bar from card_comparison: the amounts, the ratio and each derived flag", async () => {
    pml.enabled = true;
    comparisonReply.value = {
      budget: { capex: "0", opex: "0", total: "100", derived: true },
      actual: { capex: "0", opex: "0", total: "70", derived: false },
      erp: { capex: "0", opex: "0", total: "0", derived: false },
    };
    initiative();
    await screen.findByText("Total", { exact: true });
    const group = screen.getByText("Cost", { exact: true }).parentElement?.parentElement as HTMLElement;
    const bar = within(group).getAllByRole("progressbar")[0];
    expect(bar).toHaveAttribute("aria-valuenow", "70");
    expect(bar).toHaveAttribute("data-derived-budget", "true");
    expect(bar).not.toHaveAttribute("data-derived-actual");
    expect(screen.getByText(/\(70%\)/)).toBeInTheDocument();
  });

  it("draws the ERP row from card_comparison.erp: the total and its derived flag", async () => {
    pml.enabled = true;
    comparisonReply.value = {
      budget: { capex: "0", opex: "0", total: "100", derived: false },
      actual: { capex: "0", opex: "0", total: "70", derived: false },
      erp: { capex: "0", opex: "0", total: "52", derived: true },
    };
    initiative();
    await screen.findByText("Total", { exact: true });
    const group = screen.getByText("Cost", { exact: true }).parentElement?.parentElement as HTMLElement;
    const erp = within(group).getAllByRole("progressbar")[1];
    expect(erp).toHaveAttribute("aria-valuenow", "52");
    expect(erp).toHaveAttribute("data-derived-actual", "true");
  });

  it("shows no bar and keeps the lock placeholders without cost view", async () => {
    pml.enabled = true;
    initiative({}, false);
    expect(await screen.findByTestId("initiative-timeline")).toBeInTheDocument();
    expect(screen.queryByText("Total", { exact: true })).not.toBeInTheDocument();
    expect(screen.getAllByText("lock")).toHaveLength(2);
  });

  it("Completion shows next to the dates as the ring", async () => {
    pml.enabled = true;
    initiative();
    const ring = await screen.findByText("40%");
    const timeline = screen.getByText("Timeline", { exact: true }).parentElement?.parentElement as HTMLElement;
    expect(timeline).toContainElement(ring);
    expect(timeline).toContainElement(screen.getByText("Start Date"));
    const cost = screen.getByText("Cost", { exact: true }).parentElement?.parentElement as HTMLElement;
    expect(cost).not.toContainElement(ring);
  });

  it("Completion says there are no work packages when the initiative has none", async () => {
    pml.enabled = true;
    completionReply.value = { completion: 0, wbs_count: 0 };
    initiative();
    expect(await screen.findByText("No work packages yet")).toBeInTheDocument();
    expect(screen.queryByText("0%")).not.toBeInTheDocument();
  });

  it("Completion shows the error when the figure cannot be read", async () => {
    pml.enabled = true;
    completionReply.value = new Error("completion down");
    initiative();
    expect(await screen.findByText("completion down")).toBeInTheDocument();
  });
});
