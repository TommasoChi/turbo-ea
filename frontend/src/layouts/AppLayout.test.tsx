import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import AppLayout from "./AppLayout";
import { NAV_ITEM_DEFS } from "./navItems";
import { AuthProvider } from "@/hooks/AuthContext";
import {
  registerExtension,
  resetExtensionHost,
  UI_SDK_VERSION,
  type ExtensionNavGroup,
} from "@/lib/extensionHost";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/api/client", () => ({
  api: { get: vi.fn() },
}));

vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: vi.fn(),
}));

vi.mock("@/hooks/useBpmEnabled", () => ({
  useBpmEnabled: vi.fn(),
}));

vi.mock("@/hooks/useValueChainEnabled", () => ({
  useValueChainEnabled: vi.fn(),
}));

vi.mock("@/hooks/useEventStream", () => ({
  useEventStream: vi.fn(),
}));

vi.mock("@/hooks/useGrcEnabled", () => ({
  useGrcEnabled: vi.fn(),
}));

vi.mock("@/hooks/useArchimateEnabled", () => ({
  useArchimateEnabled: () => ({ archimateEnabled: true, archimateLoaded: true, invalidateArchimate: vi.fn() }),
}));

// Stub notification components that make their own API calls
vi.mock("@/components/NotificationBell", () => ({
  default: () => <div data-testid="notification-bell" />,
}));
vi.mock("@/components/NotificationPreferencesDialog", () => ({
  default: () => null,
}));
vi.mock("@/components/SearchDialog", () => ({
  default: () => null,
}));

import { api } from "@/api/client";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useBpmEnabled } from "@/hooks/useBpmEnabled";
import { useGrcEnabled } from "@/hooks/useGrcEnabled";
import { useValueChainEnabled } from "@/hooks/useValueChainEnabled";

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();

  vi.mocked(useMetamodel).mockReturnValue({
    types: [],
    relationTypes: [],
    loading: false,
    getType: () => undefined,
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  });

  vi.mocked(useBpmEnabled).mockReturnValue({ bpmEnabled: true, loading: false });

  vi.mocked(useValueChainEnabled).mockReturnValue({
    valueChainEnabled: true,
    valueChainRawEnabled: true,
    valueChainLoaded: true,
    invalidateValueChain: vi.fn(),
  });

  vi.mocked(useGrcEnabled).mockReturnValue({
    grcEnabled: true,
    grcLoaded: true,
    invalidateGrc: vi.fn(),
  });

  // Badge counts API
  vi.mocked(api.get).mockResolvedValue({ open_todos: 0, pending_surveys: 0 });
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const adminUser = {
  id: "u1",
  display_name: "Admin User",
  email: "admin@turboea.local",
  role: "admin",
  permissions: { "*": true } as Record<string, boolean>,
};

const viewerUser = {
  id: "u2",
  display_name: "Viewer User",
  email: "viewer@turboea.local",
  role: "viewer",
  permissions: {
    "inventory.view": true,
    "reports.ea_dashboard": true,
    "diagrams.view": true,
  } as Record<string, boolean>,
};

const onLogout = vi.fn();

// The real `useValueChainEnabled` folds BPM into its effective flag (Value
// Chain is off whenever BPM is); this file mocks the two hooks separately, so a
// BPM-off test has to say so for the Value Chain mock too.
function bpmOffFoldsIntoValueChain() {
  vi.mocked(useValueChainEnabled).mockReturnValue({
    valueChainEnabled: false,
    valueChainRawEnabled: true,
    valueChainLoaded: true,
    invalidateValueChain: vi.fn(),
  });
}

function renderLayout(
  user = adminUser,
  initialPath = "/",
) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthProvider user={user} refreshUser={async () => {}}>
        <AppLayout user={user} onLogout={onLogout}>
          <div data-testid="page-content">Page Content</div>
        </AppLayout>
      </AuthProvider>
    </MemoryRouter>,
  );
}

async function openArchitecture(user: ReturnType<typeof userEvent.setup>, branch: string) {
  await user.click(screen.getByRole("button", { name: "Architecture" }));
  await user.click(await screen.findByRole("menuitem", { name: new RegExp(branch) }));
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("NAV_ITEM_DEFS — Business/Application/Technology Architecture rework", () => {
  it("keeps strategy_process as the nested Business host with Customer Journey", () => {
    const item = NAV_ITEM_DEFS.find((i) => i.labelKey === "architecture")?.children?.find((i) => i.labelKey === "strategy_process");
    expect(item).toBeDefined();
    expect(item?.children?.map((c) => c.labelKey)).toEqual([
      "valueChain",
      "customerJourney",
      "bpm",
      "businessDiagram",
    ]);
  });

  it("gives app_data its Application & Data Architecture static children", () => {
    const item = NAV_ITEM_DEFS.find((i) => i.labelKey === "architecture")?.children?.find((i) => i.labelKey === "app_data");
    expect(item).toBeDefined();
    expect(item?.children?.map((c) => c.labelKey)).toEqual(["boRelationship", "dataFlow", "applicationDiagram"]);
  });

  it("keeps Technology under Architecture with its Diagram child", () => {
    const item = NAV_ITEM_DEFS.find((i) => i.labelKey === "architecture")?.children?.find((i) => i.labelKey === "technologyArchitecture");
    expect(item).toBeDefined();
    expect(item?.children?.map((c) => c.labelKey)).toEqual(["technologyDiagram"]);
  });

  it("keeps the Diagrams destination under Architecture", () => {
    const item = NAV_ITEM_DEFS.find((i) => i.labelKey === "architecture")?.children?.find((i) => i.labelKey === "diagrams");
    expect(item).toEqual({ labelKey: "diagrams", icon: "schema", path: "/diagrams" });
  });
});

describe("AppLayout", () => {
  it("renders children content", () => {
    renderLayout();
    expect(screen.getByTestId("page-content")).toBeInTheDocument();
  });

  it("renders the brand logo", () => {
    renderLayout();
    expect(screen.getByAltText(/turbo ea/i)).toBeInTheDocument();
  });

  it("renders core navigation items for admin", () => {
    renderLayout();

    // Nav items render as <a> (RouterLink) so Ctrl+Click opens a new tab —
    // ARIA role is `link`, not `button`. Reports and the fork-local
    // Business Architecture (BPM's host — see below) are dropdown triggers,
    // so they stay buttons instead.
    expect(screen.getByRole("link", { name: /dashboard/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /inventory/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /reports/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Architecture$/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /diagrams/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /todos/i })).toBeInTheDocument();
  });

  it("shows BPM under the Business Architecture dropdown", async () => {
    const user = userEvent.setup();
    renderLayout();

    expect(screen.queryByRole("link", { name: /Business Process Management/i })).not.toBeInTheDocument();

    await openArchitecture(user, "Business");
    const item = await screen.findByRole("menuitem", { name: /Business Process Management/i });
    expect(item).toHaveAttribute("href", "/bpm");
  });

  it("keeps Business reachable for its Diagram when BPM and Value Chain are both disabled", async () => {
    // Business Diagram (archimatediagrams.business.manage) is a static child independent of the
    // bpm/valueChain module flags, so the admin user (who holds every
    // permission) still sees the group even with both modules off.
    vi.mocked(useBpmEnabled).mockReturnValue({ bpmEnabled: false, loading: false });
    bpmOffFoldsIntoValueChain();
    renderLayout();

    await openArchitecture(userEvent.setup(), "Business");
    expect(screen.getByRole("menuitem", { name: /Business Diagram/ })).toHaveAttribute("href", "/business-architecture/diagram");
  });

  describe("Value Chain nav entry", () => {
    const withPerms = (permissions: Record<string, boolean>) => ({ ...viewerUser, permissions });
    const openOrgProcess = (u: ReturnType<typeof userEvent.setup>) => openArchitecture(u, "Business");

    it("lists Value Chain (with BPM) for a user holding both permissions", async () => {
      const user = userEvent.setup();
      renderLayout(withPerms({ "bpm.view": true, "bpm.value_chain": true }));

      await openOrgProcess(user);
      expect(await screen.findByRole("menuitem", { name: /value chain/i })).toHaveAttribute(
        "href",
        "/value-chain",
      );
      expect(screen.getByRole("menuitem", { name: /Business Process Management/i })).toBeInTheDocument();
    });

    it("keeps BPM but drops Value Chain when only the Value Chain module is off", async () => {
      vi.mocked(useValueChainEnabled).mockReturnValue({
        valueChainEnabled: false,
        valueChainRawEnabled: true,
        valueChainLoaded: true,
        invalidateValueChain: vi.fn(),
      });
      const user = userEvent.setup();
      renderLayout(withPerms({ "bpm.view": true, "bpm.value_chain": true }));

      await openOrgProcess(user);
      expect(await screen.findByRole("menuitem", { name: /Business Process Management/i })).toBeInTheDocument();
      expect(screen.queryByRole("menuitem", { name: /value chain/i })).not.toBeInTheDocument();
    });

    it("hides the whole group when BPM is off, the user only has bpm.value_chain, and lacks diagrams.view too", () => {
      vi.mocked(useBpmEnabled).mockReturnValue({ bpmEnabled: false, loading: false });
      bpmOffFoldsIntoValueChain();
      renderLayout(withPerms({ "bpm.value_chain": true }));

      expect(screen.queryByRole("button", { name: /^Architecture$/i })).not.toBeInTheDocument();
    });

    it("shows BPM only to a user with bpm.view but not bpm.value_chain", async () => {
      const user = userEvent.setup();
      renderLayout(withPerms({ "bpm.view": true }));

      await openOrgProcess(user);
      expect(await screen.findByRole("menuitem", { name: /Business Process Management/i })).toBeInTheDocument();
      expect(screen.queryByRole("menuitem", { name: /value chain/i })).not.toBeInTheDocument();
    });
  });

  it("hides nav items based on permissions", () => {
    // Viewer has no soaw.view permission, so Delivery should be hidden
    renderLayout(viewerUser);

    expect(screen.queryByRole("link", { name: /delivery/i })).not.toBeInTheDocument();
  });

  it("shows Create button for users with inventory.create permission", () => {
    renderLayout();
    expect(screen.getByRole("button", { name: /create/i })).toBeInTheDocument();
  });

  it("hides Create button for users without inventory.create permission", () => {
    renderLayout(viewerUser);
    expect(screen.queryByRole("button", { name: /^create$/i })).not.toBeInTheDocument();
  });

  it("shows user menu with name, email, and version", async () => {
    const user = userEvent.setup();
    renderLayout();

    // The user menu button is the last IconButton in the toolbar
    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText("Admin User")).toBeInTheDocument();
      expect(screen.getByText("admin@turboea.local")).toBeInTheDocument();
      expect(screen.getByText("v0.0.0-test")).toBeInTheDocument();
    });
  });

  it("calls onLogout when Logout menu item is clicked", async () => {
    const user = userEvent.setup();
    renderLayout();

    // Open user menu
    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText("Logout")).toBeInTheDocument();
    });

    await user.click(screen.getByText("Logout"));
    expect(onLogout).toHaveBeenCalled();
  });

  it("shows admin items in user menu for admin users", async () => {
    const user = userEvent.setup();
    renderLayout();

    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText("Metamodel")).toBeInTheDocument();
      expect(screen.getByText("Users & Roles")).toBeInTheDocument();
      expect(screen.getByText("Settings")).toBeInTheDocument();
    });
  });

  it("hides admin items in user menu for non-admin users", async () => {
    const user = userEvent.setup();
    renderLayout(viewerUser);

    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText("Logout")).toBeInTheDocument();
    });

    expect(screen.queryByText("Metamodel")).not.toBeInTheDocument();
    expect(screen.queryByText("Users & Roles")).not.toBeInTheDocument();
  });

  it("fetches badge counts on mount", async () => {
    renderLayout();

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith("/notifications/badge-counts");
    });
  });

  it("renders notification bell", () => {
    renderLayout();
    expect(screen.getByTestId("notification-bell")).toBeInTheDocument();
  });

  it("renders search icon button", () => {
    renderLayout();
    expect(screen.getByRole("button", { name: /search/i })).toBeInTheDocument();
  });
});

describe("AppLayout — extension nav placement", () => {
  beforeEach(() => resetExtensionHost());
  afterEach(() => resetExtensionHost());

  it("places a reports-group extension route under the Reports menu, not top-level", async () => {
    registerExtension("digital-autonomy", {
      key: "digital-autonomy",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "quadrant",
          path: "/ext/digital-autonomy/quadrant",
          label: "Autonomy Report",
          icon: "scatter_plot",
          navGroup: "reports",
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    // Not a top-level nav item.
    expect(screen.queryByRole("link", { name: /Autonomy Report/i })).not.toBeInTheDocument();

    // Appears inside the Reports dropdown, linking to its /ext path.
    await user.click(screen.getByRole("button", { name: /reports/i }));
    const item = await screen.findByRole("menuitem", { name: /Autonomy Report/i });
    expect(item).toHaveAttribute("href", "/ext/digital-autonomy/quadrant");
  });

  it("groups a strategy_process-navGroup extension route under the Business Architecture menu, not top-level", async () => {
    registerExtension("organization", {
      key: "organization",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "org-explorer",
          path: "/ext/organization/explorer",
          label: "Organization Explorer",
          icon: "account_tree",
          navGroup: "strategy_process" as ExtensionNavGroup,
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    expect(
      screen.queryByRole("link", { name: /Organization Explorer/i }),
    ).not.toBeInTheDocument();

    await openArchitecture(user, "Business");
    const item = await screen.findByRole("menuitem", { name: /Organization Explorer/i });
    expect(item).toHaveAttribute("href", "/ext/organization/explorer");
  });

  it("groups an app_data-navGroup extension route under the Application & Data Architecture menu, not top-level", async () => {
    registerExtension("product-technology-what-if", {
      key: "product-technology-what-if",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "what-if",
          path: "/ext/product-technology-what-if/analysis",
          label: "What-If Analysis",
          icon: "query_stats",
          navGroup: "app_data" as ExtensionNavGroup,
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    expect(screen.queryByRole("link", { name: /What-If Analysis/i })).not.toBeInTheDocument();

    await openArchitecture(user, "Application");
    const item = await screen.findByRole("menuitem", { name: /What-If Analysis/i });
    expect(item).toHaveAttribute("href", "/ext/product-technology-what-if/analysis");
  });

  it.each([true, false])("shows Data Modeller only with view permission: %s", async (allowed) => {
    const user = userEvent.setup();
    renderLayout({ ...viewerUser, permissions: { ...viewerUser.permissions, "boRelationship.view": allowed } });
    await openArchitecture(user, "Application");
    const item = screen.queryByRole("menuitem", { name: /Data Modeller/i });
    if (allowed) expect(item).toHaveAttribute("href", "/application-architecture/bo-relationship");
    else expect(item).not.toBeInTheDocument();
  });

  it("keeps Application's static children when no extension targets the group", async () => {
    renderLayout();
    await openArchitecture(userEvent.setup(), "Application");
    expect(screen.getByRole("menuitem", { name: /Data Flow/ })).toHaveAttribute("href", "/application-architecture/data-flow");
  });


  it("renders an extension-defined navigation group as a dropdown", async () => {
    registerExtension("swot-analysis", {
      key: "swot-analysis",
      sdkVersion: UI_SDK_VERSION,
      navGroups: [
        {
          id: "swot_analysis",
          label: "SWOT Analysis",
          icon: "grid_view",
          permission: "ext.swot-analysis.view",
        },
      ],
      routes: [
        {
          id: "product-swot",
          path: "/ext/swot-analysis/product",
          label: "Product SWOT",
          icon: "assessment",
          permission: "ext.swot-analysis.view",
          navGroup: "swot_analysis" as ExtensionNavGroup,
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    expect(screen.queryByRole("link", { name: /Product SWOT/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /SWOT Analysis/i }));
    const item = await screen.findByRole("menuitem", { name: /Product SWOT/i });
    expect(item).toHaveAttribute("href", "/ext/swot-analysis/product");
  });

  it("keeps a route without navGroup as a top-level nav item", () => {
    registerExtension("legacy-ext", {
      key: "legacy-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "page",
          path: "/ext/legacy-ext/page",
          label: "Legacy Page",
          icon: "star",
          component: () => null,
        },
      ],
    });
    renderLayout();
    expect(screen.getByRole("link", { name: /Legacy Page/i })).toBeInTheDocument();
  });

  it("places a grc-group extension route under the GRC menu, keeping the GRC page itself", async () => {
    registerExtension("gov-ext", {
      key: "gov-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "register",
          path: "/ext/gov-ext/register",
          label: "Gov Register",
          icon: "gavel",
          navGroup: "grc",
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    expect(screen.queryByRole("link", { name: /Gov Register/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Governance$/i }));
    const item = await screen.findByRole("menuitem", { name: /Gov Register/i });
    expect(item).toHaveAttribute("href", "/ext/gov-ext/register");
    // GRC is a page, not just a menu — becoming a dropdown must not lose it.
    expect(screen.getByRole("menuitem", { name: /Enterprise Architecture/i })).toHaveAttribute("href", "/grc?tab=governance");
  });

  it("opens each group's own children — not the first group's", async () => {
    // One shared menu anchor used to render `navItems.find(n => n.children)`,
    // so a second group showed the Reports entries under its own button.
    registerExtension("both-ext", {
      key: "both-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "r",
          path: "/ext/both-ext/report",
          label: "Grouped Report",
          icon: "insights",
          navGroup: "reports",
          component: () => null,
        },
        {
          id: "g",
          path: "/ext/both-ext/register",
          label: "Grouped Register",
          icon: "gavel",
          navGroup: "grc",
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    await user.click(screen.getByRole("button", { name: /^Governance$/i }));
    expect(await screen.findByRole("menuitem", { name: /Grouped Register/i })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Grouped Report/i })).not.toBeInTheDocument();
  });

  it("falls back to a top-level entry when the group's nav item is absent", async () => {
    // GRC module off (or no grc.view): the group host is gone, and swallowing
    // the route there would make a licensed page unreachable from the nav.
    vi.mocked(useGrcEnabled).mockReturnValue({
      grcEnabled: false,
      grcLoaded: true,
      invalidateGrc: vi.fn(),
    });
    registerExtension("gov-ext", {
      key: "gov-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "register",
          path: "/ext/gov-ext/register",
          label: "Gov Register",
          icon: "gavel",
          navGroup: "grc",
          component: () => null,
        },
      ],
    });
    renderLayout();
    expect(screen.getByRole("link", { name: /Gov Register/i })).toHaveAttribute(
      "href",
      "/ext/gov-ext/register",
    );
  });

  it("falls back to a top-level entry when the user lacks the group's permission", async () => {
    // The group's own permission is derived from ROUTE_PERMISSIONS rather than
    // declared on the nav item, so the injection check has to go through
    // hasNavPerm — reading a bare `permission` field would see "none required",
    // inject into a host the final filter then drops, and swallow the route.
    registerExtension("gov-ext", {
      key: "gov-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "register",
          path: "/ext/gov-ext/register",
          label: "Gov Register",
          icon: "gavel",
          navGroup: "grc",
          component: () => null,
        },
      ],
    });
    // GRC is enabled, but this role cannot open it.
    renderLayout(viewerUser);

    expect(screen.queryByRole("button", { name: /^Governance$/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Gov Register/i })).toHaveAttribute(
      "href",
      "/ext/gov-ext/register",
    );
  });

  it("places an admin-group extension route in the user menu's Admin section, never the bar", async () => {
    registerExtension("rules-ext", {
      key: "rules-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "rules",
          path: "/ext/rules-ext",
          label: "Rules Console",
          icon: "bolt",
          navGroup: "admin",
          permission: "ext.rules-ext.view",
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    // Not a top-level nav item, and not injected into Reports.
    expect(screen.queryByRole("link", { name: /Rules Console/i })).not.toBeInTheDocument();

    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);
    const item = await screen.findByRole("menuitem", { name: /Rules Console/i });
    expect(item).toHaveAttribute("href", "/ext/rules-ext");
    // Listed after the core admin entries, under the same heading.
    const metamodel = screen.getByText("Metamodel");
    expect(metamodel.compareDocumentPosition(item) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("hides an admin-group extension route from a user without its permission", async () => {
    registerExtension("rules-ext", {
      key: "rules-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "rules",
          path: "/ext/rules-ext",
          label: "Rules Console",
          icon: "bolt",
          navGroup: "admin",
          permission: "ext.rules-ext.view",
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout(viewerUser);

    const allButtons = screen.getAllByRole("button");
    await user.click(allButtons[allButtons.length - 1]);
    await waitFor(() => expect(screen.getByText("Logout")).toBeInTheDocument());
    // No Admin section at all: the route did not conjure one, and it did not
    // fall back to the bar either.
    expect(screen.queryByRole("menuitem", { name: /Rules Console/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Rules Console/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Metamodel")).not.toBeInTheDocument();
  });

  it("ignores a route whose navGroup is not whitelisted (no crash, no injection)", async () => {
    registerExtension("bad-ext", {
      key: "bad-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [
        {
          id: "x",
          path: "/ext/bad-ext/x",
          label: "Nowhere Report",
          icon: "warning",
          navGroup: "adminPanels" as ExtensionNavGroup,
          component: () => null,
        },
      ],
    });
    const user = userEvent.setup();
    renderLayout();

    // Not a top-level item…
    expect(screen.queryByRole("link", { name: /Nowhere Report/i })).not.toBeInTheDocument();
    // …and not injected into Reports either.
    await user.click(screen.getByRole("button", { name: /reports/i }));
    expect(screen.queryByRole("menuitem", { name: /Nowhere Report/i })).not.toBeInTheDocument();
  });
});
