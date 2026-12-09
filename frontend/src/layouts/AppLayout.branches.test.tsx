/**
 * Branch coverage for AppLayout beyond `AppLayout.test.tsx`: the mobile drawer
 * and the compact (icon-only) bar, the user menu's secondary entries, the
 * license / impersonation / denied-path banners, module toggles that reshape
 * the bar, and `navPlacement` for top-level extension routes.
 *
 * Uses the shared test kit (`@/test/apiMock`, `@/test/hooks`) rather than the
 * sibling file's bespoke mocks, so every request the layout makes is scripted.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useEffect } from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation, useNavigate, useSearchParams } from "react-router";
import { createTheme, ThemeProvider } from "@mui/material/styles";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useBpmEnabled", () => import("@/test/hooks").then((m) => m.useBpmEnabledModule()));
vi.mock("@/hooks/useValueChainEnabled", () => import("@/test/hooks").then((m) => m.useValueChainEnabledModule()));
vi.mock("@/hooks/useGrcEnabled", () => import("@/test/hooks").then((m) => m.useGrcEnabledModule()));
vi.mock("@/hooks/usePpmEnabled", () => import("@/test/hooks").then((m) => m.usePpmEnabledModule()));
vi.mock("@/hooks/useArchimateEnabled", () => import("@/test/hooks").then((m) => m.useArchimateEnabledModule()));
vi.mock("@/hooks/useTurboLensReady", () =>
  import("@/test/hooks").then((m) => m.useTurboLensReadyModule()),
);
vi.mock("@/hooks/useThemeMode", () => import("@/test/hooks").then((m) => m.useThemeModeModule()));
vi.mock("@/hooks/useEventStream", () => import("@/test/hooks").then((m) => m.useEventStreamModule()));

const local = vi.hoisted(() => ({ sponsor: true, locales: ["en", "de"] as string[] }));

vi.mock("@/hooks/useSponsorButtonEnabled", () => ({
  useSponsorButtonEnabled: () => ({ sponsorButtonEnabled: local.sponsor, loaded: true }),
}));
vi.mock("@/hooks/useEnabledLocales", () => ({
  useEnabledLocales: () => ({ enabledLocales: local.locales }),
}));
vi.mock("@/hooks/useAppTitle", () => ({ useAppTitle: () => "Turbo EA" }));
vi.mock("@/hooks/useNavbarStyle", () => ({
  useNavbarStyle: () => ({ bg: "#1a1a2e", fg: "#ffffff" }),
}));

// Dialogs the layout only opens and closes: a stub that shows when open and
// offers its close callback is enough to drive the layout's wiring.
function stubDialog(name: string) {
  return {
    default: ({ open, onClose }: { open: boolean; onClose: () => void }) =>
      open ? (
        <div data-testid={`${name}-dialog`}>
          <button onClick={onClose}>close-{name}</button>
        </div>
      ) : null,
  };
}
vi.mock("@/components/NotificationBell", () => ({
  default: () => <div data-testid="notification-bell" />,
}));
vi.mock("@/components/NotificationPreferencesDialog", () => stubDialog("notif"));
vi.mock("@/components/SearchDialog", () => stubDialog("search"));
vi.mock("@/components/SponsorshipDialog", () => stubDialog("sponsor"));
vi.mock("@/features/admin/ImpersonateRoleDialog", () => stubDialog("impersonate"));
vi.mock("@/components/CreateCardDialog", () => ({
  default: ({
    open,
    onClose,
    onCreate,
  }: {
    open: boolean;
    onClose: () => void;
    onCreate: (data: Record<string, unknown>) => Promise<string>;
  }) =>
    open ? (
      <div data-testid="create-dialog">
        <button onClick={onClose}>close-create</button>
        <button
          onClick={async () => {
            const id = await onCreate({ type: "Application", name: "New App" });
            document.body.setAttribute("data-created", id);
          }}
        >
          do-create
        </button>
      </div>
    ) : null,
}));

import i18n from "@/i18n";
import { invalidateCustomLocales } from "@/hooks/useCustomLocales";
import AppLayout from "./AppLayout";
import { cachedUserOptions, fetchUserOptions } from "@/components/UserMultiSelect";
import { AuthProvider } from "@/hooks/AuthContext";
import { mockApi } from "@/test/apiMock";
import { emitEvent, hookState } from "@/test/hooks";
import { setViewportWidth } from "@/test/matchMedia";
import { registerExtension, resetExtensionHost, UI_SDK_VERSION, type ExtensionNavGroup } from "@/lib/extensionHost";

type LayoutUser = Parameters<typeof AppLayout>[0]["user"];

const adminUser: LayoutUser = {
  id: "u1",
  display_name: "Admin User",
  email: "admin@turboea.local",
  role: "admin",
  permissions: { "*": true },
};

const viewerUser: LayoutUser = {
  id: "u2",
  display_name: "Viewer User",
  email: "viewer@turboea.local",
  role: "viewer",
  permissions: {
    "inventory.view": true,
    "reports.ea_dashboard": true,
    "diagrams.view": true,
  },
};

const onLogout = vi.fn();
const refreshUser = vi.fn(async () => {});

function LocationProbe() {
  const loc = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <div data-testid="location">{loc.pathname}</div>
      <div data-testid="location-query">{loc.pathname + loc.search}</div>
      <button onClick={() => navigate(-1)}>History back</button>
      <button onClick={() => navigate(1)}>History forward</button>
    </>
  );
}

function renderLayout(
  user: LayoutUser = adminUser,
  entry: string | { pathname: string; state?: unknown } = "/",
  direction: "ltr" | "rtl" = "ltr",
) {
  return render(
    <ThemeProvider theme={createTheme({ direction })}>
      <MemoryRouter initialEntries={[entry]}>
        <AuthProvider
          user={user as unknown as Parameters<typeof AuthProvider>[0]["user"]}
          refreshUser={refreshUser}
        >
          <AppLayout user={user} onLogout={onLogout}>
            <LocationProbe />
          </AppLayout>
        </AuthProvider>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

const pathname = () => screen.getByTestId("location").textContent;

async function openUserMenu(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /account_circle/i }));
  await screen.findByText("Logout");
}

beforeEach(() => {
  hookState.reset();
  mockApi.reset();
  resetExtensionHost();
  onLogout.mockClear();
  refreshUser.mockClear();
  local.sponsor = true;
  local.locales = ["en", "de"];
  localStorage.removeItem("refCatExpanded");
  document.body.removeAttribute("data-created");
  // Off unless a test turns it on: the Reports dropdown then holds core reports only.
  hookState.turboLens = { ...hookState.turboLens, turboLensReady: false };
  mockApi.on("get", "/notifications/badge-counts", { open_todos: 0, pending_surveys: 0 });
  mockApi.on("get", "/extensions/status", []);
});

afterEach(() => {
  resetExtensionHost();
});

describe("navigation hierarchy", () => {
  beforeEach(() => {
    hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
  });

  function barLabels() {
    return Array.from(screen.getByRole("banner").querySelectorAll("a, button"))
      .map((element) => {
        const copy = element.cloneNode(true) as HTMLElement;
        copy.querySelectorAll(".material-symbols-outlined").forEach((icon) => icon.remove());
        return copy.textContent?.trim() ?? "";
      })
      .filter((label) => !!label && !["Create", "Create Card"].includes(label));
  }

  function contribution(id: string, navGroup?: ExtensionNavGroup, navPlacement?: string) {
    return {
      id, path: `/ext/hierarchy/${id}`, label: `Extension ${id}`, icon: "star",
      navGroup, navPlacement, component: () => null,
    };
  }

  function install(routes: ReturnType<typeof contribution>[]) {
    registerExtension("hierarchy", { key: "hierarchy", sdkVersion: UI_SDK_VERSION, routes });
  }

  async function openBranch(user: ReturnType<typeof userEvent.setup>, top: string, branch?: string) {
    await user.click(screen.getByRole("button", { name: new RegExp(top) }));
    if (branch) await user.click(await screen.findByRole("menuitem", { name: new RegExp(branch) }));
  }

  it("renders the approved top-level order without inventing a What-if extension", () => {
    renderLayout();
    expect(barLabels()).toEqual([
      "Dashboard", "Inventory", "Reports", "Architecture", "Project Management", "Governance", "Todos",
    ]);
    expect(screen.queryByText(/What.if Analysis/i)).not.toBeInTheDocument();
  });

  it("opens Business and reaches the clickable Customer Journey leaf", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openBranch(user, "Architecture", "Business");
    const journey = await screen.findByRole("menuitem", { name: /Customer Journey/ });
    expect(journey).toHaveAttribute("href", "/business-architecture/customer-journey");
    expect(screen.getAllByRole("menuitem").map((node) => node.getAttribute("href")).filter(Boolean)).toEqual([
      "/value-chain", "/business-architecture/customer-journey", "/bpm", "/business-architecture/diagram",
    ]);
    await user.click(journey);
    expect(pathname()).toBe("/business-architecture/customer-journey");
    await waitFor(() => expect(screen.queryAllByRole("menuitem")).toHaveLength(0));
  });

  it("keeps Architecture Business open during same-path query REPLACE normalization", async () => {
    function NormalizingPage({ normalize }: { normalize: boolean }) {
      const [searchParams, setSearchParams] = useSearchParams();
      useEffect(() => {
        if (normalize && !searchParams.has("tab")) {
          const next = new URLSearchParams(searchParams);
          next.set("tab", "overview");
          setSearchParams(next, { replace: true });
        }
      }, [normalize, searchParams, setSearchParams]);
      return <LocationProbe />;
    }
    const layout = (normalize: boolean) => (
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider user={adminUser as Parameters<typeof AuthProvider>[0]["user"]} refreshUser={refreshUser}>
          <AppLayout user={adminUser} onLogout={onLogout}>
            <NormalizingPage normalize={normalize} />
          </AppLayout>
        </AuthProvider>
      </MemoryRouter>
    );
    const user = userEvent.setup();
    const { rerender } = render(layout(false));
    await openBranch(user, "Architecture", "Business");
    expect(await screen.findByRole("menuitem", { name: /Customer Journey/ })).toBeVisible();

    rerender(layout(true));

    await waitFor(() => expect(screen.getByTestId("location-query")).toHaveTextContent("/?tab=overview"));
    expect(screen.getByRole("menuitem", { name: /Customer Journey/ })).toBeVisible();
    expect(screen.getByRole("menuitem", { name: /Customer Journey/ })).toHaveAttribute("href", "/business-architecture/customer-journey");
  });

  it.each([
    ["PUSH", "/grc?tab=risk", "/grc?tab=risk"],
    ["POP", -1, "/grc?tab=compliance"],
    ["PUSH", "/inventory", "/inventory"],
    ["REPLACE", "/inventory", "/inventory"],
  ] as const)("closes open navigation for %s to %s", async (action, destination, expectedPath) => {
    let navigate!: ReturnType<typeof useNavigate>;
    function NavigationDriver() {
      navigate = useNavigate();
      return <LocationProbe />;
    }
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/grc?tab=compliance", "/grc?tab=governance"]}>
        <AuthProvider user={adminUser as Parameters<typeof AuthProvider>[0]["user"]} refreshUser={refreshUser}>
          <AppLayout user={adminUser} onLogout={onLogout}>
            <NavigationDriver />
          </AppLayout>
        </AuthProvider>
      </MemoryRouter>,
    );
    await openBranch(user, "Governance");
    expect(screen.getByRole("menuitem", { name: /Risk/ })).toBeVisible();

    act(() => {
      if (typeof destination === "number") navigate(destination);
      else navigate(destination, { replace: action === "REPLACE" });
    });

    await waitFor(() => expect(screen.queryAllByRole("menuitem")).toHaveLength(0));
    expect(screen.getByTestId("location-query")).toHaveTextContent(expectedPath);
  });

  it("keeps all reports and puts ordered costs in one nested group", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openBranch(user, "Reports");
    expect(screen.getAllByRole("menuitem").map((node) => node.getAttribute("href")).filter(Boolean)).toEqual([
      "/reports/portfolio", "/reports/flexible-portfolio", "/reports/capability-map", "/reports/lifecycle",
      "/reports/dependencies", "/reports/matrix", "/reports/data-quality", "/reports/saved",
    ]);
    await user.click(screen.getByRole("menuitem", { name: /Cost & Licensing/ }));
    expect(screen.getAllByRole("menuitem").map((node) => node.getAttribute("href")).filter(Boolean)).toEqual([
      "/reports/build-cost", "/reports/cost", "/reports/licensing", "/reports/eol",
    ]);
  });

  it("prunes denied Architecture and cost leaves while retaining the authorized End of Life report", async () => {
    const user = userEvent.setup();
    renderLayout({ ...viewerUser, permissions: { "reports.ea_dashboard": true, "reports.portfolio": true } });
    expect(screen.queryByRole("button", { name: /Architecture/ })).not.toBeInTheDocument();
    await openBranch(user, "Reports");
    expect(screen.getByRole("menuitem", { name: /Application Portfolio/ })).toHaveAttribute("href", "/reports/portfolio");
    await user.click(screen.getByRole("menuitem", { name: /Cost & Licensing/ }));
    expect(screen.getAllByRole("menuitem").map((node) => node.getAttribute("href"))).toEqual(["/reports/eol"]);
  });

  it("prunes module-disabled Business and Technology while keeping permitted Application leaves", async () => {
    hookState.bpm = { bpmEnabled: false, bpmLoaded: true };
    hookState.valueChain = { valueChainEnabled: false, valueChainRawEnabled: true, valueChainLoaded: true };
    hookState.archimate = { archimateEnabled: false, archimateLoaded: true };
    const user = userEvent.setup();
    renderLayout();
    await openBranch(user, "Architecture");
    expect(screen.queryByRole("menuitem", { name: /Business/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Technology/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("menuitem", { name: /Application/ }));
    expect(screen.getByRole("menuitem", { name: /Data Modeller/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Data Flow/ })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Application Diagram/ })).not.toBeInTheDocument();
  });

  it("keeps grouped legacy extension routes in their intended branches exactly once", async () => {
    install([
      contribution("Business", "strategy_process"), contribution("Application A", "app_data"),
      contribution("Application B", "app_data"), contribution("Report", "reports"), contribution("Governance", "grc"),
    ]);
    const user = userEvent.setup();
    renderLayout();
    await openBranch(user, "Architecture", "Application");
    expect(screen.getAllByRole("menuitem").map((node) => node.getAttribute("href")).filter(Boolean)).toEqual([
      "/application-architecture/bo-relationship", "/application-architecture/data-flow",
      "/ext/hierarchy/Application A", "/ext/hierarchy/Application B", "/application-architecture/diagram",
    ]);
    await user.keyboard("{Escape}");
    await openBranch(user, "Architecture", "Business");
    expect(screen.getAllByRole("menuitem", { name: /Extension Business/ })).toHaveLength(1);
    await user.keyboard("{Escape}");
    await openBranch(user, "Reports");
    const reportLinks = screen.getAllByRole("menuitem").map((node) => node.getAttribute("href"));
    expect(reportLinks.filter((href) => href === "/ext/hierarchy/Report")).toHaveLength(1);
    expect(reportLinks.indexOf("/ext/hierarchy/Report")).toBeLessThan(reportLinks.indexOf("/reports/saved"));
    await user.keyboard("{Escape}");
    await openBranch(user, "Governance");
    expect(screen.getAllByRole("menuitem", { name: /Extension Governance/ })).toHaveLength(1);
    expect(screen.getByRole("menuitem", { name: /Enterprise Architecture/ })).toHaveAttribute("href", "/grc?tab=governance");
  });

  it("keeps admin routes out of the bar and custom groups under their own permissions", async () => {
    registerExtension("hierarchy", {
      key: "hierarchy", sdkVersion: UI_SDK_VERSION,
      navGroups: [{ id: "own", label: "Custom tools", icon: "build", permission: "ext.hierarchy.tools" }],
      routes: [
        { ...contribution("Admin", "admin"), permission: "ext.hierarchy.admin" },
        { ...contribution("Custom"), navGroup: "own" as ExtensionNavGroup },
      ],
    });
    const user = userEvent.setup();
    renderLayout({ ...viewerUser, permissions: { "ext.hierarchy.admin": true, "ext.hierarchy.tools": true } });
    expect(screen.queryByRole("link", { name: /Extension Admin/ })).not.toBeInTheDocument();
    await openBranch(user, "Custom tools");
    expect(screen.getAllByRole("menuitem", { name: /Extension Custom/ })).toHaveLength(1);
    await user.keyboard("{Escape}");
    await openUserMenu(user);
    expect(screen.getByRole("menuitem", { name: /Extension Admin/ })).toHaveAttribute("href", "/ext/hierarchy/Admin");
  });

  it("hides denied admin and custom extension groups while preserving ungrouped contributions", () => {
    registerExtension("hierarchy", {
      key: "hierarchy", sdkVersion: UI_SDK_VERSION,
      navGroups: [{ id: "own", label: "Custom tools", icon: "build", permission: "ext.hierarchy.tools" }],
      routes: [
        { ...contribution("Admin", "admin"), permission: "ext.hierarchy.admin" },
        { ...contribution("Custom"), navGroup: "own" as ExtensionNavGroup },
        contribution("Ungrouped"),
      ],
    });
    renderLayout(viewerUser);
    expect(screen.queryByRole("button", { name: /Custom tools/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Extension Admin|Extension Custom/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Extension Ungrouped/ })).toBeInTheDocument();
  });

  it("falls back permitted grouped routes when their Reports or Governance host is denied", () => {
    install([contribution("Report", "reports"), contribution("Governance", "grc")]);
    renderLayout({ ...viewerUser, permissions: {} });
    expect(screen.getAllByRole("link", { name: /Extension Report/ })).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: /Extension Governance/ })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /Reports|Governance/ })).not.toBeInTheDocument();
  });

  it("removes only Building Cost from nested costs when PPM is off", async () => {
    hookState.ppm = { ppmEnabled: false, ppmLoaded: true };
    const user = userEvent.setup();
    renderLayout();
    expect(screen.queryByRole("button", { name: /Project Management/ })).not.toBeInTheDocument();
    await openBranch(user, "Reports", "Cost & Licensing");
    expect(screen.queryByRole("menuitem", { name: /Building Cost/ })).not.toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Running Cost/ })).toHaveAttribute("href", "/reports/cost");
    expect(screen.getByRole("menuitem", { name: /Licensing/ })).toHaveAttribute("href", "/reports/licensing");
    expect(screen.getByRole("menuitem", { name: /End of Life/ })).toHaveAttribute("href", "/reports/eol");
  });

  it("preserves report contributions and TurboLens with the reorganized report groups", async () => {
    hookState.turboLens = { ...hookState.turboLens, turboLensReady: true };
    install([contribution("Report", "reports")]);
    const user = userEvent.setup();
    renderLayout();
    await openBranch(user, "Reports");
    expect(screen.getByRole("menuitem", { name: /TurboLens/ })).toHaveAttribute("href", "/turbolens");
    expect(screen.getByRole("menuitem", { name: /Saved Reports/ })).toHaveAttribute("href", "/reports/saved");
    expect(screen.getByRole("menuitem", { name: /Extension Report/ })).toBeInTheDocument();
  });

  it("keeps extension-only Business reachable while Governance falls back when its module is off", async () => {
    hookState.bpm = { bpmEnabled: false, bpmLoaded: true };
    hookState.valueChain = { valueChainEnabled: false, valueChainRawEnabled: false, valueChainLoaded: true };
    hookState.archimate = { archimateEnabled: false, archimateLoaded: true };
    hookState.grc = { grcEnabled: false, grcLoaded: true };
    install([contribution("Business", "strategy_process"), contribution("Governance", "grc")]);
    const user = userEvent.setup();
    renderLayout();
    expect(screen.getByRole("link", { name: /Extension Governance/ })).toHaveAttribute("href", "/ext/hierarchy/Governance");
    await openBranch(user, "Architecture", "Business");
    expect(screen.getByRole("menuitem", { name: /Extension Business/ })).toHaveAttribute("href", "/ext/hierarchy/Business");
    expect(screen.queryByRole("menuitem", { name: /Customer Journey/ })).not.toBeInTheDocument();
  });

  it.each(["strategy_process", "app_data", "technologyArchitecture", "diagrams"])(
    "maps the visible legacy %s anchor to Architecture", (anchor) => {
      install([contribution("A", undefined, `before:${anchor}`)]);
      renderLayout();
      const labels = barLabels();
      expect(labels.indexOf("Extension A")).toBe(labels.indexOf("Architecture") - 1);
    },
  );

  it("preserves A then B after a visible app_data anchor", () => {
    install([contribution("A", undefined, "after:app_data"), contribution("B", undefined, "after:app_data")]);
    renderLayout();
    const labels = barLabels();
    expect(labels.slice(labels.indexOf("Architecture"), labels.indexOf("Architecture") + 3)).toEqual([
      "Architecture", "Extension A", "Extension B",
    ]);
  });

  it("preserves A then B for two start placements", () => {
    install([contribution("A", undefined, "start"), contribution("B", undefined, "start")]);
    renderLayout();
    expect(barLabels().slice(0, 3)).toEqual(["Extension A", "Extension B", "Dashboard"]);
  });

  it("keeps unknown nested cost placement anchors at the end", () => {
    install([contribution("Placed", undefined, "before:reports.cost")]);
    renderLayout();
    expect(barLabels().at(-1)).toBe("Extension Placed");
    expect(screen.getByRole("link", { name: /Extension Placed/ })).toHaveAttribute("href", "/ext/hierarchy/Placed");
  });

  it("keeps core Architecture identity when a standalone SDK route uses the same label", async () => {
    registerExtension("collision", {
      key: "collision", sdkVersion: UI_SDK_VERSION,
      routes: [{
        id: "root", path: "/ext/collision/root", label: "architecture", icon: "star",
        navPlacement: "start", component: () => null,
      }],
    });
    install([contribution("Placed", undefined, "before:diagrams")]);
    const user = userEvent.setup();
    renderLayout();
    const core = screen.getByRole("button", { name: "Architecture" });
    const sdk = screen.getAllByRole("link").find((link) => link.getAttribute("href") === "/ext/collision/root");
    expect(sdk).toBeDefined();
    expect.soft(sdk).toHaveTextContent("architecture");
    const placed = screen.getByRole("link", { name: /Extension Placed/ });
    expect.soft(core.previousElementSibling).toBe(placed);

    await user.click(core);

    expect(await screen.findByRole("menuitem", { name: /Business/ })).toBeVisible();
  });

  it.each([true, false])(
    "uses only the surviving core Diagrams anchor despite an SDK label collision: core visible=%s",
    (coreVisible) => {
      registerExtension("hierarchy", {
        key: "hierarchy", sdkVersion: UI_SDK_VERSION,
        navGroups: [{ id: "tools", label: "Compliance tools", icon: "shield" }],
        routes: [
          { ...contribution("SDK diagram"), label: "diagrams", navGroup: "tools" as ExtensionNavGroup },
          contribution("Placed", undefined, "before:diagrams"),
        ],
      });
      renderLayout(coreVisible ? adminUser : { ...viewerUser, permissions: { "boRelationship.view": true } });
      const labels = barLabels();
      expect(labels).toContain("Architecture");
      expect(labels).toContain("Compliance tools");
      if (coreVisible) {
        expect(labels.slice(labels.indexOf("Architecture") - 1, labels.indexOf("Architecture") + 1)).toEqual([
          "Extension Placed", "Architecture",
        ]);
      } else {
        expect(labels.at(-1)).toBe("Extension Placed");
      }
    },
  );

  it("does not inject a GRC contribution into an SDK route labelled grc", async () => {
    hookState.grc = { grcEnabled: false, grcLoaded: true };
    install([
      { ...contribution("Report route", "reports"), label: "grc" },
      contribution("Governance route", "grc"),
    ]);
    const user = userEvent.setup();
    renderLayout();
    expect(screen.getByRole("link", { name: /Extension Governance route/ })).toHaveAttribute("href", "/ext/hierarchy/Governance route");
    await openBranch(user, "Reports");
    const report = screen.getByRole("menuitem", { name: /grc/ });
    expect(report).toHaveAttribute("href", "/ext/hierarchy/Report route");
    expect(report).not.toHaveAttribute("aria-haspopup");
    expect(screen.queryByRole("menuitem", { name: /Extension Governance route/ })).not.toBeInTheDocument();
  });

  it("marks only core Governance active when a Reports SDK leaf is labelled grc", async () => {
    install([{ ...contribution("GRC labelled report", "reports"), label: "grc" }]);
    const user = userEvent.setup();
    renderLayout(adminUser, "/grc");
    const reports = screen.getByRole("button", { name: "Reports" });
    expect.soft(reports).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("button", { name: "Governance" })).toHaveAttribute("aria-current", "page");

    await user.click(reports);

    const leaf = screen.getAllByRole("menuitem").find((item) => item.getAttribute("href") === "/ext/hierarchy/GRC labelled report");
    expect(leaf).toBeDefined();
    expect.soft(leaf).toHaveTextContent("grc");
    expect(leaf).toHaveAttribute("href", "/ext/hierarchy/GRC labelled report");
  });

  it.each(["strategy_process", "app_data", "technologyArchitecture", "diagrams", "ppm", "grc"])(
    "falls back to end for absent %s instead of reviving it through an unrelated Architecture child", (anchor) => {
      install([contribution("A", undefined, `before:${anchor}`)]);
      renderLayout({ ...viewerUser, permissions: { "boRelationship.view": anchor === "app_data" ? false : true, "bpm.view": anchor === "app_data" } });
      const labels = barLabels().filter((label) => label !== "Create Card");
      expect(labels.at(-1)).toBe("Extension A");
      expect(labels).toContain("Architecture");
    },
  );

  it.each([false, true])("keeps EA Delivery in the Project Management slot when PPM is off and GRC enabled=%s is unusable", (grcEnabled) => {
    hookState.ppm = { ppmEnabled: false, ppmLoaded: true };
    hookState.grc = { grcEnabled, grcLoaded: true };
    renderLayout({ ...viewerUser, permissions: { "diagrams.view": true, "adr.view": true } });
    const labels = barLabels();
    expect(labels.indexOf("EA Delivery")).toBe(labels.indexOf("Architecture") + 1);
    expect(labels.indexOf("EA Delivery")).toBeLessThan(labels.indexOf("Todos"));
    expect(screen.getByRole("link", { name: /EA Delivery/ })).toHaveAttribute("href", "/reports/ea-delivery");
    expect(screen.queryByRole("button", { name: /Project Management/ })).not.toBeInTheDocument();
  });

  it("does not promote EA Delivery without either document permission", () => {
    hookState.ppm = { ppmEnabled: false, ppmLoaded: true };
    hookState.grc = { grcEnabled: false, grcLoaded: true };
    renderLayout(viewerUser);
    expect(screen.queryByRole("link", { name: /EA Delivery/ })).not.toBeInTheDocument();
  });

  it("selects Governance query leaves and follows back and forward navigation", async () => {
    localStorage.setItem("turboea.grc.tab", "risk");
    const user = userEvent.setup();
    renderLayout(adminUser, "/grc?tab=compliance");
    await openBranch(user, "Governance");
    expect(screen.getByRole("menuitem", { name: /Compliance/ })).toHaveClass("Mui-selected");
    expect(screen.getByRole("menuitem", { name: /Risk/ })).not.toHaveClass("Mui-selected");
    await user.click(screen.getByRole("menuitem", { name: /Enterprise Architecture/ }));
    expect(screen.getByTestId("location-query")).toHaveTextContent("/grc?tab=governance");
    await user.click(screen.getByRole("button", { name: "History back" }));
    await openBranch(user, "Governance");
    expect(screen.getByRole("menuitem", { name: /Compliance/ })).toHaveClass("Mui-selected");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "History forward" }));
    await openBranch(user, "Governance");
    expect(screen.getByRole("menuitem", { name: /Enterprise Architecture/ })).toHaveClass("Mui-selected");
  });

  it("marks only the Governance parent active for bare grc even with Risk remembered", async () => {
    localStorage.setItem("turboea.grc.tab", "risk");
    const user = userEvent.setup();
    renderLayout(adminUser, "/grc");
    const parent = screen.getByRole("button", { name: /Governance/ });
    expect(parent).toHaveAttribute("aria-current", "page");
    await user.click(parent);
    for (const leaf of screen.getAllByRole("menuitem")) expect(leaf).not.toHaveClass("Mui-selected");
  });

  it("keyboard-opens compact Architecture at 900px and Escape restores trigger focus", async () => {
    setViewportWidth(900);
    const user = userEvent.setup();
    renderLayout();
    const trigger = screen.getByRole("button", { name: "Architecture" });
    trigger.focus();
    await user.keyboard("{Enter}");
    const business = await screen.findByRole("menuitem", { name: /Business/ });
    business.focus();
    await user.keyboard("{ArrowRight}");
    expect(await screen.findByRole("menuitem", { name: /Customer Journey/ })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryAllByRole("menuitem")).toHaveLength(0));
    expect(trigger).toHaveFocus();
  });

  it.each([
    ["ltr", "{ArrowRight}", "{ArrowLeft}"],
    ["rtl", "{ArrowLeft}", "{ArrowRight}"],
  ] as const)("returns focus to Business before moving to Application with ArrowDown in %s", async (direction, openArrow, returnArrow) => {
    // jsdom must model a foreground document for MUI's real focus containment.
    const foreground = vi.spyOn(document, "hasFocus").mockReturnValue(true);
    try {
      const user = userEvent.setup();
      renderLayout(adminUser, "/", direction);
      await user.click(screen.getByRole("button", { name: "Architecture" }));
      const business = await screen.findByRole("menuitem", { name: /Business/ });
      await waitFor(() => expect(business).toHaveFocus());

      await user.keyboard(openArrow);
      const firstLeaf = await screen.findByRole("menuitem", { name: /Value Chain/ });
      await waitFor(() => expect(firstLeaf).toHaveFocus());
      await user.keyboard(returnArrow);

      await waitFor(() => expect(screen.queryByRole("menuitem", { name: /Customer Journey/ })).not.toBeInTheDocument());
      expect(business).toHaveFocus();
      await user.keyboard("{ArrowDown}");
      expect(screen.getByRole("menuitem", { name: /Application/ })).toHaveFocus();
    } finally {
      foreground.mockRestore();
    }
  });

  it("opens nested Business with ArrowLeft in RTL and preserves modifier-click links", async () => {
    const user = userEvent.setup();
    renderLayout(adminUser, "/", "rtl");
    await openBranch(user, "Architecture");
    const business = screen.getByRole("menuitem", { name: /Business/ });
    business.focus();
    await user.keyboard("{ArrowLeft}");
    const journey = await screen.findByRole("menuitem", { name: /Customer Journey/ });
    expect(journey).toHaveAttribute("href", "/business-architecture/customer-journey");
    const preventBrowserNavigation = (event: Event) => event.preventDefault();
    document.addEventListener("click", preventBrowserNavigation);
    try {
      fireEvent.click(journey, { ctrlKey: true });
    } finally {
      document.removeEventListener("click", preventBrowserNavigation);
    }
    expect(pathname()).toBe("/");
  });

  it("expands mobile Architecture and Business independently and closes the drawer on a leaf", async () => {
    setViewportWidth(500);
    const user = userEvent.setup();
    renderLayout();
    await user.click(screen.getByRole("button", { name: /^menu$/ }));
    const drawer = await screen.findByRole("presentation");
    await user.click(within(drawer).getByText("Architecture"));
    await user.click(within(drawer).getByText("Business"));
    expect(within(drawer).queryByText("Data Flow")).not.toBeInTheDocument();
    await user.click(await within(drawer).findByRole("link", { name: /Customer Journey/ }));
    expect(pathname()).toBe("/business-architecture/customer-journey");
    await waitFor(() => expect(screen.queryByRole("presentation")).not.toBeInTheDocument());
  });
});

describe("AppLayout — banners", () => {
  it("shows the extension license banner for grace / expired entries only, and links to the admin page", async () => {
    mockApi.on("get", "/extensions/status", [
      { key: "alpha", version: "1.0.0", entitlement_state: "grace" },
      { key: "beta", version: "1.0.0", entitlement_state: "active" },
      { key: "gamma", version: "1.0.0", entitlement_state: "expired" },
    ]);
    const user = userEvent.setup();
    renderLayout();

    const banner = await screen.findByText(/alpha \(grace\), gamma \(expired\)/);
    expect(banner).not.toHaveTextContent(/beta/);
    await user.click(screen.getByRole("button", { name: "Manage" }));
    expect(pathname()).toBe("/admin/extensions");
  });

  it("never asks for extension status without the manage permission", async () => {
    renderLayout(viewerUser);
    await waitFor(() => expect(mockApi.callsOf("get", "/notifications/badge-counts").length).toBeGreaterThan(0));
    expect(mockApi.callsOf("get", "/extensions/status")).toHaveLength(0);
  });

  it("swallows a failing extension-status request (no banner)", async () => {
    mockApi.fail("get", "/extensions/status", 500);
    renderLayout();
    await waitFor(() => expect(mockApi.callsOf("get", "/extensions/status")).toHaveLength(1));
    expect(screen.queryByRole("button", { name: "Manage" })).not.toBeInTheDocument();
  });

  it("renders the impersonation banner and stops impersonating on click", async () => {
    mockApi.auth.stopImpersonating.mockResolvedValue({ access_token: "tok" });
    const user = userEvent.setup();
    renderLayout({ ...adminUser, impersonated_role: "viewer", impersonated_role_label: "Viewer" });

    expect(screen.getByRole("status")).toHaveTextContent("Viewing as Viewer");
    await user.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(refreshUser).toHaveBeenCalled());
    expect(mockApi.auth.stopImpersonating).toHaveBeenCalledTimes(1);
    // The button re-enables once the request settles.
    await waitFor(() => expect(screen.getByRole("button", { name: "Stop" })).toBeEnabled());
  });

  it("drops the cached user list when impersonation stops", async () => {
    mockApi.auth.stopImpersonating.mockResolvedValue({ access_token: "tok" });
    mockApi.on("get", "/users", []);
    await fetchUserOptions();
    expect(cachedUserOptions()).not.toBeNull();
    const user = userEvent.setup();
    renderLayout({ ...adminUser, impersonated_role: "viewer", impersonated_role_label: "Viewer" });

    await user.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(cachedUserOptions()).toBeNull());
  });

  it("falls back to the raw role key and survives a failing stop request", async () => {
    mockApi.auth.stopImpersonating.mockRejectedValue(new Error("nope"));
    const user = userEvent.setup();
    renderLayout({ ...adminUser, impersonated_role: "auditor" });

    expect(screen.getByRole("status")).toHaveTextContent("Viewing as auditor");
    await user.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Stop" })).toBeEnabled());
    expect(refreshUser).not.toHaveBeenCalled();
  });

  it("hides the 'View as role' entry while already impersonating", async () => {
    const user = userEvent.setup();
    renderLayout({ ...adminUser, impersonated_role: "viewer" });
    await openUserMenu(user);
    expect(screen.queryByText("View as role…")).not.toBeInTheDocument();
  });

  it("announces a denied deep link handed over in router state, then lets it be dismissed", async () => {
    const user = userEvent.setup();
    renderLayout(adminUser, { pathname: "/", state: { deniedPath: "/admin/users" } });

    const alert = await screen.findByText(/You don't have access to that page/);
    expect(alert).toBeInTheDocument();
    await user.click(within(screen.getByRole("alert")).getByRole("button", { name: /close/i }));
    await waitFor(() =>
      expect(screen.queryByText(/You don't have access to that page/)).not.toBeInTheDocument(),
    );
  });
});

describe("AppLayout — module toggles reshape the bar", () => {
  it("groups Project List under Project Management and keeps its existing destination", async () => {
    hookState.ppm = { ppmEnabled: true, ppmLoaded: true };
    renderLayout();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Project Management" }));
    expect(await screen.findByRole("menuitem", { name: /Project List/ })).toHaveAttribute("href", "/ppm");
  });
  it("promotes EA Delivery after Architecture when PPM and GRC are off", () => {
    hookState.ppm = { ppmEnabled: false, ppmLoaded: true };
    hookState.grc = { grcEnabled: false, grcLoaded: true };
    renderLayout();

    const delivery = screen.getByRole("link", { name: /EA Delivery/ });
    expect(delivery).toHaveAttribute("href", "/reports/ea-delivery");
    expect(screen.queryByRole("button", { name: "Project Management" })).not.toBeInTheDocument();
    const architecture = screen.getByRole("button", { name: "Architecture" });
    expect(architecture.compareDocumentPosition(delivery) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  // Issue #1400: EA Delivery lists SoAWs and decisions, so its entry follows
  // either read permission, never `soaw.view` alone.
  it.each([
    ["adr.view", true],
    ["soaw.view", true],
    ["inventory.view", false],
  ])("with PPM off, a role holding only %s sees the EA Delivery entry: %s", (permission, shown) => {
    hookState.ppm = { ppmEnabled: false, ppmLoaded: true };
    renderLayout({ ...viewerUser, permissions: { [permission]: true } });

    expect(screen.queryAllByRole("link", { name: /EA Delivery/ })).toHaveLength(shown ? 1 : 0);
  });

  it("appends TurboLens to the Reports dropdown, after a divider, when AI is ready", async () => {
    hookState.turboLens = { ...hookState.turboLens, turboLensReady: true };
    const user = userEvent.setup();
    renderLayout();

    await user.click(screen.getByRole("button", { name: /reports/i }));
    const item = await screen.findByRole("menuitem", { name: /TurboLens/ });
    expect(item).toHaveAttribute("href", "/turbolens");
    // Picking an entry closes the dropdown.
    await user.click(item);
    await waitFor(() => expect(screen.queryByRole("menuitem", { name: /TurboLens/ })).not.toBeInTheDocument());
  });

  it("keeps TurboLens out of the dropdown for a role without turbolens.view", async () => {
    hookState.turboLens = { ...hookState.turboLens, turboLensReady: true };
    const user = userEvent.setup();
    renderLayout(viewerUser);

    await user.click(screen.getByRole("button", { name: /reports/i }));
    await screen.findAllByRole("menuitem");
    expect(screen.queryByRole("menuitem", { name: /TurboLens/ })).not.toBeInTheDocument();
  });

  it("closes the group dropdown on Escape", async () => {
    const user = userEvent.setup();
    renderLayout();
    await user.click(screen.getByRole("button", { name: /reports/i }));
    await screen.findAllByRole("menuitem");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryAllByRole("menuitem")).toHaveLength(0));
  });
});

describe("AppLayout — top-level extension routes honour navPlacement", () => {
  function routeAt(id: string, label: string, navPlacement?: string) {
    return {
      id,
      path: `/ext/place-ext/${id}`,
      label,
      icon: "star",
      navPlacement,
      component: () => null,
    };
  }

  function barHrefs(): string[] {
    return screen.getAllByRole("link").map((a) => a.getAttribute("href") ?? "");
  }

  it("inserts before an anchor and keeps two routes sharing it in registration order", () => {
    registerExtension("place-ext", {
      key: "place-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [routeAt("one", "Ext One", "before:diagrams"), routeAt("two", "Ext Two", "before:diagrams")],
    });
    renderLayout();

    const hrefs = barHrefs();
    const one = hrefs.indexOf("/ext/place-ext/one");
    const two = hrefs.indexOf("/ext/place-ext/two");
    expect(one).toBeGreaterThan(-1);
    expect(one).toBeLessThan(two);
    const second = screen.getByRole("link", { name: /Ext Two/ });
    const architecture = screen.getByRole("button", { name: "Architecture" });
    expect(second.compareDocumentPosition(architecture) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("puts a 'start' route first and degrades a missing anchor to the end", () => {
    hookState.bpm = { bpmEnabled: false, bpmLoaded: true };
    registerExtension("place-ext", {
      key: "place-ext",
      sdkVersion: UI_SDK_VERSION,
      routes: [routeAt("first", "Ext First", "start"), routeAt("orphan", "Ext Orphan", "after:bpm")],
    });
    renderLayout();

    const hrefs = barHrefs();
    // Brand logo, then the extension, then Dashboard (both core links are "/").
    expect(hrefs.slice(0, 3)).toEqual(["/", "/ext/place-ext/first", "/"]);
    // BPM is off, so "after:bpm" falls back to the default: the end of the bar.
    expect(hrefs[hrefs.length - 1]).toBe("/ext/place-ext/orphan");
  });
});

describe("AppLayout — user menu", () => {
  it("opens and closes notification settings, the manual link and the sponsor dialog", async () => {
    const user = userEvent.setup();
    renderLayout();

    await openUserMenu(user);
    await user.click(screen.getByRole("menuitem", { name: /Notification Settings/ }));
    expect(await screen.findByTestId("notif-dialog")).toBeInTheDocument();
    await user.click(screen.getByText("close-notif"));
    expect(screen.queryByTestId("notif-dialog")).not.toBeInTheDocument();

    await openUserMenu(user);
    const manual = screen.getByRole("menuitem", { name: /User Manual/ });
    expect(manual).toHaveAttribute("href", "https://docs.turbo-ea.org/");
    expect(manual).toHaveAttribute("target", "_blank");
    manual.addEventListener("click", (e) => e.preventDefault());
    await user.click(manual);
    await waitFor(() => expect(screen.queryByText("Logout")).not.toBeInTheDocument());

    await openUserMenu(user);
    // White on the sponsor gradient, never the text button's primary blue.
    expect(screen.getByRole("button", { name: /Sponsor/ })).toHaveStyle({ color: createTheme().palette.common.white });
    await user.click(screen.getByRole("button", { name: /Sponsor/ }));
    expect(await screen.findByTestId("sponsor-dialog")).toBeInTheDocument();
    await user.click(screen.getByText("close-sponsor"));
    expect(screen.queryByTestId("sponsor-dialog")).not.toBeInTheDocument();
  });

  it("hides the sponsor button when the setting is off", async () => {
    local.sponsor = false;
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    expect(screen.queryByRole("button", { name: /Sponsor/ })).not.toBeInTheDocument();
  });

  it("labels the theme toggle by the mode it switches to", async () => {
    hookState.themeMode = "dark";
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    expect(screen.getByRole("menuitem", { name: /Light Mode/ })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Dark Mode/ })).not.toBeInTheDocument();
  });

  it("lists only enabled locales and persists a pick to the user's profile", async () => {
    mockApi.on("patch", "/users/u1", {});
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);

    await user.click(screen.getByRole("menuitem", { name: /Language/ }));
    expect(await screen.findByRole("menuitem", { name: "Deutsch" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Français" })).not.toBeInTheDocument();
    // Re-picking English keeps the rest of the file in English.
    await user.click(screen.getByRole("menuitem", { name: "English" }));
    await waitFor(() => expect(mockApi.callsOf("patch", "/users/u1")).toHaveLength(1));
    expect(mockApi.callsOf("patch", "/users/u1")[0].body).toEqual({ locale: "en" });
    expect(i18n.language).toBe("en");
    // The menu closes once the save has answered, after the request.
    await waitFor(() => expect(screen.queryByText("Logout")).not.toBeInTheDocument());
  });

  it("lists enabled custom languages after the built-in ones, by native name", async () => {
    invalidateCustomLocales([
      { code: "he", name: "עברית", rtl: true, hash: "h" },
      { code: "th", name: "ไทย", rtl: false, hash: "t" },
    ]);
    try {
      const user = userEvent.setup();
      renderLayout();
      await openUserMenu(user);
      await user.click(screen.getByRole("menuitem", { name: /Language/ }));
      await screen.findByRole("menuitem", { name: "עברית" });
      const menus = screen.getAllByRole("menu");
      const menu = menus[menus.length - 1];
      expect(within(menu).getAllByRole("menuitem").map((m) => m.textContent)).toEqual([
        "English",
        "Deutsch",
        "עברית",
        "ไทย",
      ]);
      expect(within(menu).getByRole("menuitem", { name: "English" })).toHaveClass("Mui-selected");
      expect(within(menu).getByRole("menuitem", { name: "עברית" })).not.toHaveClass("Mui-selected");
    } finally {
      invalidateCustomLocales([]);
    }
  });

  it("loads a custom language on pick, persists it and names it in the menu", async () => {
    invalidateCustomLocales([{ code: "he", name: "עברית", rtl: true, hash: "h" }]);
    mockApi.on("patch", "/users/u1", {});
    mockApi.on("get", "/custom-locales/he/bundle", {
      code: "he",
      name: "עברית",
      rtl: true,
      hash: "h",
      resources: { nav: { "userMenu.language": "שפה" } },
    });
    try {
      const user = userEvent.setup();
      renderLayout();
      await openUserMenu(user);
      await user.click(screen.getByRole("menuitem", { name: /Language/ }));
      await user.click(await screen.findByRole("menuitem", { name: "עברית" }));

      await waitFor(() => expect(i18n.language).toBe("he"));
      expect(mockApi.callsOf("get", "/custom-locales/he/bundle")).toHaveLength(1);
      await waitFor(() => expect(mockApi.callsOf("patch", "/users/u1")).toHaveLength(1));
      expect(mockApi.callsOf("patch", "/users/u1")[0].body).toEqual({ locale: "he" });

      await user.click(screen.getByRole("button", { name: /account_circle/i }));
      const language = await screen.findByRole("menuitem", { name: /שפה/ });
      expect(language).toHaveTextContent(/עברית$/);
      // The language menu marks the custom language as the current one.
      await user.click(language);
      expect(await screen.findByRole("menuitem", { name: "עברית" })).toHaveClass("Mui-selected");
      expect(screen.getByRole("menuitem", { name: "English" })).not.toHaveClass("Mui-selected");
    } finally {
      invalidateCustomLocales([]);
      await act(() => i18n.changeLanguage("en"));
    }
  });

  it("treats a failed locale save as best-effort", async () => {
    mockApi.fail("patch", "/users/u1", 500);
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    await user.click(screen.getByRole("menuitem", { name: /Language/ }));
    await user.click(await screen.findByRole("menuitem", { name: "English" }));
    await waitFor(() => expect(mockApi.callsOf("patch", "/users/u1")).toHaveLength(1));
    expect(screen.getByTestId("location")).toBeInTheDocument();
  });

  it("closes the language submenu on Escape without picking", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    await user.click(screen.getByRole("menuitem", { name: /Language/ }));
    await screen.findByRole("menuitem", { name: "Deutsch" });
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("menuitem", { name: "Deutsch" })).not.toBeInTheDocument());
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("expands the reference catalogues, persists the choice and navigates from it", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);

    const toggle = screen.getByRole("menuitem", { name: /Reference Catalogues/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("menuitem", { name: /Capability Catalogue/ })).not.toBeInTheDocument();
    await user.click(toggle);
    expect(localStorage.getItem("refCatExpanded")).toBe("true");

    for (const [label, href] of [
      [/Process Catalogue/, "/process-catalogue"],
      [/Value Stream Catalogue/, "/value-stream-catalogue"],
      [/Principles Catalogue/, "/principles-catalogue"],
    ] as const) {
      expect(await screen.findByRole("menuitem", { name: label })).toHaveAttribute("href", href);
    }
    await user.click(screen.getByRole("menuitem", { name: /Capability Catalogue/ }));
    expect(pathname()).toBe("/capability-catalogue");
    await waitFor(() => expect(screen.queryByText("Logout")).not.toBeInTheDocument());

    // Each of the others navigates and closes the menu too.
    for (const [label, href] of [
      [/Process Catalogue/, "/process-catalogue"],
      [/Value Stream Catalogue/, "/value-stream-catalogue"],
      [/Principles Catalogue/, "/principles-catalogue"],
    ] as const) {
      await openUserMenu(user);
      await user.click(await screen.findByRole("menuitem", { name: label }));
      expect(pathname()).toBe(href);
    }
  });

  it("starts with the catalogues expanded when the choice was persisted, and collapses them", async () => {
    localStorage.setItem("refCatExpanded", "true");
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);

    const toggle = screen.getByRole("menuitem", { name: /Reference Catalogues/ });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(localStorage.getItem("refCatExpanded")).toBe("false");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("closes the menu when an admin entry is followed", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    await user.click(screen.getByRole("menuitem", { name: /Metamodel/ }));
    expect(pathname()).toBe("/admin/metamodel");
    await waitFor(() => expect(screen.queryByText("Logout")).not.toBeInTheDocument());
  });

  it("opens the role-impersonation dialog from 'View as role'", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    await user.click(screen.getByRole("menuitem", { name: /View as role/ }));
    expect(await screen.findByTestId("impersonate-dialog")).toBeInTheDocument();
    await user.click(screen.getByText("close-impersonate"));
    expect(screen.queryByTestId("impersonate-dialog")).not.toBeInTheDocument();
  });

  it("closes on Escape", async () => {
    const user = userEvent.setup();
    renderLayout();
    await openUserMenu(user);
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByText("Logout")).not.toBeInTheDocument());
  });
});

describe("AppLayout — toolbar actions", () => {
  it("opens search from the icon and from Ctrl+K, but ignores a bare K", async () => {
    const user = userEvent.setup();
    renderLayout();

    fireEvent.keyDown(document, { key: "k" });
    expect(screen.queryByTestId("search-dialog")).not.toBeInTheDocument();

    fireEvent.keyDown(document, { key: "k", ctrlKey: true });
    expect(await screen.findByTestId("search-dialog")).toBeInTheDocument();
    await user.click(screen.getByText("close-search"));
    expect(screen.queryByTestId("search-dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /search/i }));
    expect(await screen.findByTestId("search-dialog")).toBeInTheDocument();
  });

  it("opens the global create dialog and posts the new card", async () => {
    mockApi.on("post", "/cards", { id: "new-card-id" });
    const user = userEvent.setup();
    renderLayout();

    await user.click(screen.getByRole("button", { name: /^add\s*Create$/ }));
    await user.click(await screen.findByText("do-create"));
    await waitFor(() => expect(document.body.getAttribute("data-created")).toBe("new-card-id"));
    expect(mockApi.callsOf("post", "/cards")[0].body).toEqual({ type: "Application", name: "New App" });

    await user.click(screen.getByText("close-create"));
    expect(screen.queryByTestId("create-dialog")).not.toBeInTheDocument();
  });

  it("marks Todos with a badge and refreshes the counts after a relevant event", async () => {
    let calls = 0;
    mockApi.on("get", "/notifications/badge-counts", () => {
      calls += 1;
      return { open_todos: calls > 1 ? 2 : 0, pending_surveys: 0 };
    });
    renderLayout();
    await waitFor(() => expect(calls).toBeGreaterThan(0));
    const before = calls;

    act(() => {
      emitEvent({ event: "card.updated" });
    });
    act(() => {
      emitEvent({ event: "todo.created" });
      emitEvent({ event: "survey.sent" });
    });
    // Two relevant events coalesce into one refresh after the 500ms debounce.
    await waitFor(() => expect(calls).toBe(before + 1), { timeout: 2000 });
    const todos = screen.getByRole("link", { name: /Todos/ });
    await waitFor(() => expect(todos.querySelector(".MuiBadge-invisible")).toBeNull());
  });

  it("re-reads the counts when the event stream reconnects, and ignores a failing read", async () => {
    let calls = 0;
    mockApi.on("get", "/notifications/badge-counts", () => {
      calls += 1;
      throw new Error("down");
    });
    renderLayout();
    await waitFor(() => expect(calls).toBeGreaterThan(0));
    const before = calls;
    act(() => {
      for (const reconnect of hookState.eventStream.reconnect) reconnect();
    });
    await waitFor(() => expect(calls).toBe(before + 1), { timeout: 2000 });
  });
});

describe("AppLayout — compact bar", () => {
  it("renders icon buttons with tooltips and opens a group's dropdown from its icon", async () => {
    setViewportWidth(900);
    const user = userEvent.setup();
    renderLayout();

    // Plain items stay links (Ctrl+Click opens a tab), labelled by their tooltip.
    expect(screen.getByRole("link", { name: "Inventory" })).toHaveAttribute("href", "/inventory");
    expect(screen.queryByRole("button", { name: /expand_more/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reports" }));
    expect(await screen.findByRole("menuitem", { name: /Saved/ })).toBeInTheDocument();
  });
});

describe("AppLayout — mobile drawer", () => {
  beforeEach(() => setViewportWidth(500));

  async function openDrawer(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: /^menu$/ }));
    return screen.findByRole("presentation");
  }

  it("hides the desktop nav and search icon, and offers an icon-only Create", async () => {
    const user = userEvent.setup();
    renderLayout();

    expect(screen.queryByRole("link", { name: /Inventory/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^search$/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create" }));
    expect(await screen.findByTestId("create-dialog")).toBeInTheDocument();
  });

  it("navigates from top-level entries, the brand and expanded groups, closing each time", async () => {
    const user = userEvent.setup();
    renderLayout();

    let drawer = await openDrawer(user);
    await user.click(within(drawer).getByText("Inventory"));
    expect(pathname()).toBe("/inventory");
    await waitFor(() => expect(screen.queryByRole("presentation")).not.toBeInTheDocument());

    drawer = await openDrawer(user);
    await user.click(within(drawer).getByRole("img", { name: "Turbo EA" }));
    expect(pathname()).toBe("/");

    drawer = await openDrawer(user);
    await user.click(within(drawer).getByText("Reports"));
    await user.click(within(drawer).getByText("Saved Reports"));
    expect(pathname()).toBe("/reports/saved");
  });

  it("expands the admin section and follows an admin entry", async () => {
    const user = userEvent.setup();
    renderLayout();
    const drawer = await openDrawer(user);

    await user.click(within(drawer).getByText("Admin"));
    await user.click(await within(drawer).findByText("Metamodel"));
    expect(pathname()).toBe("/admin/metamodel");
  });

  it("opens search and create from the drawer", async () => {
    const user = userEvent.setup();
    renderLayout();

    let drawer = await openDrawer(user);
    await user.click(within(drawer).getByText("Search cards..."));
    expect(await screen.findByTestId("search-dialog")).toBeInTheDocument();
    await user.click(screen.getByText("close-search"));

    drawer = await openDrawer(user);
    await user.click(within(drawer).getByText("Create Card"));
    expect(await screen.findByTestId("create-dialog")).toBeInTheDocument();
  });

  it("logs out from the drawer footer and closes on Escape", async () => {
    const user = userEvent.setup();
    renderLayout();

    let drawer = await openDrawer(user);
    expect(within(drawer).getByText("admin@turboea.local")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("presentation")).not.toBeInTheDocument());

    drawer = await openDrawer(user);
    await user.click(within(drawer).getByRole("button", { name: /Logout/ }));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("shows neither admin nor create for a viewer", async () => {
    const user = userEvent.setup();
    renderLayout(viewerUser);
    const drawer = await openDrawer(user);
    expect(within(drawer).queryByText("Admin")).not.toBeInTheDocument();
    expect(within(drawer).queryByText("Create Card")).not.toBeInTheDocument();
  });
});
