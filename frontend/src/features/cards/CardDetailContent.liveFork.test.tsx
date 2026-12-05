/**
 * A live card update also refreshes the fork's own sections: Costs, Licensing
 * and the Initiative's PML widgets reload when another user changes the card.
 */
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => {
  class ApiError extends Error {}
  return {
    api: { get: vi.fn(), put: vi.fn(), patch: vi.fn(), post: vi.fn(), delete: vi.fn() },
    ApiError,
    isAbortError: () => false,
    isAuthenticated: () => true,
  };
});
vi.mock("@/hooks/useEventStream", () => import("@/test/hooks").then((m) => m.useEventStreamModule()));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: vi.fn() }));
vi.mock("@/hooks/useCalculatedFields", () => ({
  useCalculatedFields: () => ({ calculatedFields: {}, isCalculated: () => false, loading: false }),
}));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({
    fmt: { format: (v: number) => `$${v}` },
    fmtShort: (v: number) => `$${v}`,
    symbol: "$",
    currency: "USD",
  }),
}));
vi.mock("@/hooks/usePpmEnabled", () => ({ usePpmEnabled: () => ({ ppmEnabled: true }) }));
vi.mock("@/hooks/useGrcEnabled", () => ({ useGrcEnabled: () => ({ grcEnabled: false }) }));
vi.mock("@/hooks/useCardTabActivity", () => ({
  useCardTabActivity: () => ({ hasUpdates: () => false, noteVisit: () => {} }),
}));
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => null,
  useAuthContext: () => ({ user: { id: "u1", permissions: { "*": true } } }),
}));
vi.mock("@/hooks/usePermissions", () => ({ usePermissions: () => ({ can: () => true }) }));
vi.mock("@/features/ppm/PpmInitiativeTimeline", () => ({ default: () => null }));
vi.mock("@/features/ppm/InitiativeFinancialSummary", () => ({
  default: ({ revision }: { revision: number }) => (
    <div data-testid="financial" data-revision={revision} />
  ),
}));
vi.mock("@/features/ppm/InitiativeCompletion", () => ({
  default: ({ revision }: { revision: number }) => (
    <div data-testid="completion" data-revision={revision} />
  ),
}));
vi.mock("@/components/EolLinkSection", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessFlowTab", () => ({ default: () => null }));
vi.mock("@/features/bpm/ProcessAssessmentPanel", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/SoAWTab", () => ({ default: () => null }));
vi.mock("@/features/cards/sections/CostsSection", () => ({
  default: ({ refreshKey }: { refreshKey?: number }) => (
    <div data-testid="costs" data-refresh={refreshKey} />
  ),
}));
vi.mock("@/features/cards/sections/LicensingSection", () => ({
  default: ({ refreshKey }: { refreshKey?: number }) => (
    <div data-testid="licensing" data-refresh={refreshKey} />
  ),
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

import { api } from "@/api/client";
import { useMetamodel } from "@/hooks/useMetamodel";
import { resetCardWatch } from "@/hooks/useCardWatch";
import { emitEvent, hookState } from "@/test/hooks";
import type { Card } from "@/types";
import CardDetailContent from "./CardDetailContent";

const section = (name: string, fields: { key: string; label: string; type: string }[]) => ({
  section: name,
  fields,
});
const TYPE = (key: string) => ({
  key,
  label: key,
  icon: "apps",
  color: "#0f7eb5",
  has_hierarchy: false,
  subtypes: [],
  fields_schema: [
    section("Cost & Timeline", [
      { key: "costBudget", label: "Budget", type: "cost" },
      { key: "costActual", label: "Actual Cost", type: "cost" },
      { key: "startDate", label: "Start Date", type: "date" },
    ]),
  ],
  section_config: {},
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
    attributes: { costBudget: 1, costActual: 1, startDate: "2026-01-01" },
    tags: [],
    stakeholders: [],
  }) as unknown as Card;
const perms = {
  can_view: true,
  can_edit: true,
  can_view_costs: true,
  can_edit_costs: true,
} as unknown as Parameters<typeof CardDetailContent>[0]["perms"];

function renderFor(type: string) {
  const def = TYPE(type);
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
        perms={perms}
        onCardUpdate={() => {}}
        showLdvSection={false}
        showPpmTab={false}
        showPpmSummary
      />
    </MemoryRouter>,
  );
}

const attr = (testId: string, name: string) => screen.getByTestId(testId).getAttribute(name);
/** Hello, then the catch-up read the first watch registration brings. */
async function watched() {
  act(() => emitEvent({ event: "event.stream.hello", stream_id: "s-1", watch_ttl_seconds: 300 }));
  await waitFor(() => expect(attr("costs", "data-refresh")).toBe("1"), { timeout: 3000 });
}
function ping() {
  act(() => emitEvent({ event: "event.stream.card_changed", card_id: "card-1" }));
}

beforeEach(() => {
  hookState.reset();
  resetCardWatch();
  vi.mocked(api.get).mockReset().mockImplementation(async (path: string) =>
    path.endsWith("/schedule") ? { initiative_id: "card-1" } : [],
  );
  vi.mocked(api.put).mockReset().mockResolvedValue({ card_ids: ["card-1"], expires_in: 300 });
});

describe("CardDetailContent — live refresh of Costs, Licensing and PML widgets", () => {
  it("leaves them untouched until a live update arrives", async () => {
    renderFor("Initiative");
    expect(await screen.findByTestId("completion")).toBeInTheDocument();
    expect(attr("completion", "data-revision")).toBe("0");
  });

  it("moves the Costs and Licensing refresh keys on each live update", async () => {
    renderFor("Application");
    expect(await screen.findByTestId("costs")).toHaveAttribute("data-refresh", "0");
    expect(screen.getByTestId("licensing")).toHaveAttribute("data-refresh", "0");
    await watched();
    expect(attr("licensing", "data-refresh")).toBe("1");
    ping();
    await waitFor(() => expect(attr("costs", "data-refresh")).toBe("2"), { timeout: 3000 });
    expect(attr("licensing", "data-refresh")).toBe("2");
  });

  it("reloads every Initiative PML widget on a live update", async () => {
    renderFor("Initiative");
    await screen.findByText("No risks yet");
    expect(attr("completion", "data-revision")).toBe("0");
    expect(attr("financial", "data-revision")).toBe("0");
    const reads = (suffix: string) =>
      vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith(suffix)).length;
    expect([reads("/risks"), reads("/reports")]).toEqual([1, 1]);
    act(() => emitEvent({ event: "event.stream.hello", stream_id: "s-1", watch_ttl_seconds: 300 }));
    await waitFor(() => expect(attr("completion", "data-revision")).toBe("1"), { timeout: 3000 });
    expect(attr("financial", "data-revision")).toBe("1");
    await waitFor(() => expect([reads("/risks"), reads("/reports")]).toEqual([2, 2]));
  });
});
