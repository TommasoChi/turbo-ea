import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "@/api/client";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

// Real AttributeSection, a marker for the Costs section, every other section stubbed.
vi.mock("@/api/client", () => ({
  api: { get: vi.fn().mockResolvedValue([]), patch: vi.fn(), post: vi.fn(), delete: vi.fn() },
  ApiError: class extends Error {},
}));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: vi.fn() }));
const trackSpy = vi.hoisted(() => vi.fn());
vi.mock("@/features/cards/useLiveCardUpdates", async (importActual) => {
  const actual = await importActual<typeof import("@/features/cards/useLiveCardUpdates")>();
  return {
    ...actual,
    useLiveCardUpdates: (...args: Parameters<typeof actual.useLiveCardUpdates>) => {
      const live = actual.useLiveCardUpdates(...args);
      return {
        ...live,
        trackOwnWrite: ((run: () => Promise<unknown>, anchor: string | null) => {
          trackSpy(anchor);
          return live.trackOwnWrite(run, anchor);
        }) as typeof live.trackOwnWrite,
      };
    },
  };
});
vi.mock("@/hooks/useCalculatedFields", () => ({
  useCalculatedFields: () => ({ calculatedFields: {}, isCalculated: () => false, loading: false }),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({ fmt: { format: (v: number) => `$${v}` }, fmtShort: (v: number) => `$${v}`, symbol: "$" }),
}));
vi.mock("@/hooks/usePpmEnabled", () => ({ usePpmEnabled: () => ({ ppmEnabled: false }) }));
vi.mock("@/hooks/useGrcEnabled", () => ({ useGrcEnabled: () => ({ grcEnabled: false }) }));
vi.mock("@/hooks/useCardTabActivity", () => ({
  useCardTabActivity: () => ({ hasUpdates: () => false, noteVisit: () => {} }),
}));
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => null,
  useAuthContext: () => ({ user: { id: "u1", permissions: { "*": true } } }),
}));
vi.mock("@/hooks/usePermissions", () => ({ usePermissions: () => ({ can: () => true }) }));
vi.mock("@/components/EolLinkSection", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessFlowTab", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessAssessmentPanel", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/SoAWTab", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/LicensingSection", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/CostsSection", () => ({
  default: ({ cardId }: { cardId: string }) => <div data-testid="costs-section">{cardId}</div>,
}));
vi.mock("@/features/cards/sections", async () => {
  const mod = (await vi.importActual("@/features/cards/sections/AttributeSection")) as {
    default: unknown;
  };
  const stub = () => null;
  return {
    AttributeSection: mod.default,
    DescriptionSection: stub,
    LifecycleSection: stub,
    HierarchySection: stub,
    SuccessorsSection: stub,
    RelationsSection: stub,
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

import { useMetamodel } from "@/hooks/useMetamodel";
import { resetExtensionHost } from "@/lib/extensionHost";
import type { Card } from "@/types";
import CardDetailContent from "./CardDetailContent";

const typeOf = (key: string, sectionConfig: Record<string, unknown> = {}) => ({
  key,
  label: key,
  icon: "apps",
  color: "#0f7eb5",
  has_hierarchy: false,
  subtypes: [],
  fields_schema: [
    {
      section: "Indicators",
      fields: [
        { key: "fieldA", label: "Indicator A", type: "text" },
        { key: "costTotalAnnual", label: "Total Annual Cost", type: "cost" },
        { key: "costBudget", label: "Budget", type: "cost" },
        { key: "plannedRun", label: "Planned run", type: "cost" },
        { key: "lockedCost", label: "Locked cost", type: "cost", readonly: true },
      ],
    },
  ],
  section_config: sectionConfig,
});

const cardOf = (type: string) =>
  ({
    id: "card-1",
    name: "X",
    type,
    description: "",
    status: "ACTIVE",
    approval_status: "DRAFT",
    data_quality: 50,
    lifecycle: {},
    attributes: { fieldA: "a", costTotalAnnual: 1000 },
    tags: [],
    stakeholders: [],
  }) as unknown as Card;

const perms = { can_view: true, can_edit: true, can_view_costs: true } as unknown as Parameters<
  typeof CardDetailContent
>[0]["perms"];

function renderFor(
  type: string,
  sectionConfig: Record<string, unknown> = {},
  p = perms,
  autoFieldKeys: string[] = [],
) {
  const def = typeOf(type, sectionConfig);
  vi.mocked(useMetamodel).mockReturnValue({
    types: [def],
    relationTypes: [],
    loading: false,
    getType: (k: string) => (k === type ? def : undefined),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  } as unknown as ReturnType<typeof useMetamodel>);
  return render(
    <MemoryRouter>
      <CardDetailContent
        card={cardOf(type)}
        perms={p}
        autoFieldKeys={autoFieldKeys}
        onCardUpdate={() => {}}
        showLdvSection={false}
      />
    </MemoryRouter>,
  );
}

beforeEach(() => resetExtensionHost());

describe("CardDetailContent costs section", () => {
  it.each(["Application", "ITComponent"])("mounts the Costs section for %s", async (type) => {
    renderFor(type);
    expect(await screen.findByTestId("costs-section")).toHaveTextContent("card-1");
  });

  it("hides the derived total attribute for those types, keeps the other fields", async () => {
    renderFor("Application");
    expect(await screen.findByText("Indicator A")).toBeInTheDocument();
    expect(screen.queryByText("Total Annual Cost")).not.toBeInTheDocument();
  });

  it("leaves another type unchanged: no Costs section, total attribute shown", async () => {
    renderFor("Initiative");
    expect(await screen.findByText("Total Annual Cost")).toBeInTheDocument();
    expect(screen.queryByTestId("costs-section")).not.toBeInTheDocument();
  });

  it("honours the admin hiding the section", async () => {
    renderFor("Application", { costs: { hidden: true } });
    expect(await screen.findByText("Indicator A")).toBeInTheDocument();
    expect(screen.queryByTestId("costs-section")).not.toBeInTheDocument();
  });

  describe("history by fiscal year", () => {
    const open = async () => {
      const user = userEvent.setup();
      await user.click(await screen.findByRole("button", { name: /history by fiscal year/i }));
    };
    const withCosts = { ...perms, can_edit_costs: true } as typeof perms;

    it("lists the hand-typed cost fields only, not auto or read-only ones", async () => {
      vi.mocked(api.get).mockResolvedValue({ rows: [] } as never);
      renderFor("Initiative", {}, withCosts, ["costBudget"]);
      await open();
      const region = screen.getAllByRole("region").at(-1) as HTMLElement;
      expect(within(region).getByText("Total Annual Cost")).toBeInTheDocument();
      expect(within(region).getByText("Planned run")).toBeInTheDocument();
      expect(within(region).queryByText("Budget")).not.toBeInTheDocument();
      expect(within(region).queryByText("Locked cost")).not.toBeInTheDocument();
    });

    it("excludes a calculated field", async () => {
      vi.mocked(api.get).mockResolvedValue({ rows: [] } as never);
      renderFor("Provider", {}, withCosts, ["plannedRun", "costBudget", "costTotalAnnual"]);
      expect(screen.queryByRole("button", { name: /history by fiscal year/i })).not.toBeInTheDocument();
      await screen.findByText("Indicator A");
    });

    it("is hidden without cost visibility", async () => {
      renderFor("Initiative", {}, { ...perms, can_view_costs: false } as typeof perms);
      await screen.findByText("Indicator A");
      expect(screen.queryByRole("button", { name: /history by fiscal year/i })).not.toBeInTheDocument();
    });

    it("is not offered for Application / IT Component (cost items)", async () => {
      renderFor("Application", {}, withCosts);
      await screen.findByTestId("costs-section");
      expect(screen.queryByRole("button", { name: /history by fiscal year/i })).not.toBeInTheDocument();
    });

    it("counts a history delete as the viewer's own write", async () => {
      vi.mocked(api.get).mockResolvedValue({ rows: [{ fiscal_year: 2024, field_key: "plannedRun", value: 5 }] } as never);
      vi.mocked(api.delete).mockResolvedValue(undefined as never);
      trackSpy.mockClear();
      renderFor("Initiative", {}, withCosts, ["costBudget", "costTotalAnnual"]);
      await open();
      await userEvent.setup().click(await screen.findByRole("button", { name: /delete/i }));
      await waitFor(() => expect(api.delete).toHaveBeenCalled());
      expect(trackSpy).toHaveBeenCalledTimes(1);
    });

    it("is read-only without the cost-edit right", async () => {
      vi.mocked(api.get).mockResolvedValue({ rows: [{ fiscal_year: 2024, field_key: "plannedRun", value: 5 }] } as never);
      renderFor("Initiative", {}, { ...perms, can_edit_costs: false } as typeof perms, ["costBudget", "costTotalAnnual"]);
      await open();
      await screen.findByText("2024");
      expect(screen.queryByRole("button", { name: /^add$/i })).not.toBeInTheDocument();
    });
  });
});
