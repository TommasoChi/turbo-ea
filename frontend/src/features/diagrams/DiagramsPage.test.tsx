import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";

/* ── mocks ─────────────────────────────────────────────────────── */

const mockNavigate = vi.fn();
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});
vi.mock("@/api/client", async () => ({
  ...await vi.importActual("@/api/client"),
  isAbortError: (error: unknown) => error instanceof Error && error.name === "AbortError",
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), put: vi.fn() },
}));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      { key: "Initiative", label: "Initiative", icon: "rocket_launch", color: "#33cc58" },
      { key: "Application", label: "Application", icon: "apps", color: "#0f7eb5" },
    ],
    relationTypes: [],
    loading: false,
  }),
}));
vi.mock("@/hooks/useDateFormat", () => ({
  useDateFormat: () => ({ formatDate: (iso: string) => iso }),
}));
// Group dialogs are exercised separately; stub them. The assign stub exposes
// a button so we can drive its onSaved callback and assert the gallery updates.
vi.mock("./ManageGroupsDialog", () => ({ default: () => null }));
vi.mock("./AssignGroupsDialog", () => ({
  default: ({ open, onSaved }: { open: boolean; onSaved: (ids: string[]) => void }) =>
    open ? (
      <button onClick={() => onSaved(["s1"])}>stub-assign-save</button>
    ) : null,
}));

import { api, ApiError } from "@/api/client";
import { AuthProvider } from "@/hooks/AuthContext";
import { alpha, createTheme } from "@mui/material/styles";
import type { User } from "@/types";
import DiagramsPage from "./DiagramsPage";

const diagrams = [
  {
    id: "d1",
    name: "Architecture Overview",
    description: "High-level system diagram",
    card_ids: ["i1"],
    group_ids: [],
    card_count: 5,
    created_by_name: "Ada Admin",
    is_favorite: false,
    updated_at: "2025-06-10T10:00:00Z",
  },
  {
    id: "d2",
    name: "Data Flow Map",
    description: "",
    card_ids: [],
    group_ids: [],
    card_count: 0,
    created_by_name: "Mel Member",
    is_favorite: false,
    updated_at: "2025-06-08T10:00:00Z",
  },
];

const cards = {
  items: [
    { id: "i1", name: "Digital Transformation", type: "Initiative" },
    { id: "a1", name: "NexaCore ERP", type: "Application" },
  ],
};

const archimateDiagram = {
  id: "arch1",
  name: "Business Capability Map",
  kind: "archimate",
  viewpoint_key: "vp-biz",
  description: "",
  card_ids: [],
  group_ids: [],
  card_count: 0,
  created_by_name: "Ada Admin",
  is_favorite: false,
  updated_at: "2025-06-09T10:00:00Z",
};

const viewpoints = [
  {
    key: "vp-biz",
    name: "Business VP",
    icon: "hub",
    description: null,
    layer: "business",
    is_standard: true,
    is_hidden: false,
    sort_order: 0,
    objects: [],
    // Tagged under both: a viewpoint like Product, whose content spans more than its own
    // single-layer badge. The layer-scoped pages must go by this, not `layer`.
    domains: ["business", "application"],
    examples: [],
  },
  {
    key: "vp-tech",
    name: "Tech VP",
    icon: "hub",
    description: null,
    layer: "technology",
    is_standard: true,
    is_hidden: false,
    sort_order: 1,
    objects: [],
    domains: ["technology"],
    examples: [],
  },
];

function setupApi(diagramRows = diagrams) {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url.startsWith("/diagram-groups")) return Promise.resolve([] as never);
    if (url.startsWith("/metamodel/viewpoints")) return Promise.resolve(viewpoints as never);
    const detail = diagramRows.find(row => url === `/diagrams/${row.id}`);
    if (detail) return Promise.resolve({ ...detail, native_can_write: true, content_digest: "revision-one", data: { xml: "stored" } } as never);
    if (url.startsWith("/diagrams")) return Promise.resolve(diagramRows as never);
    if (url.startsWith("/cards")) return Promise.resolve(cards as never);
    return Promise.reject(new Error(`no mock for ${url}`));
  });
}

/** The page reads the signed-in user's permissions to decide whether to offer
 *  the Share / embed action, so it needs an AuthProvider. Defaults to a user
 *  WITHOUT `diagrams.publish` — publishing is an admin-only authority and the
 *  rest of the page must behave identically for everyone else. */
function pageTree(
  permissions: Record<string, boolean> = { "diagrams.view": true },
  initialLayer?: "business" | "application" | "technology",
  id = "u1",
) {
  const user = {
    id,
    email: "u@example.com",
    display_name: "Test User",
    role: "member",
    is_active: true,
    permissions,
  } as unknown as User;
  return (
    <AuthProvider user={user} refreshUser={async () => {}}>
      <MemoryRouter>
        <DiagramsPage initialLayer={initialLayer} />
      </MemoryRouter>
    </AuthProvider>
  );
}
const renderPage = (...args: Parameters<typeof pageTree>) => render(pageTree(...args));

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  setupApi();
  vi.mocked(api.post).mockResolvedValue({} as never);
  vi.mocked(api.delete).mockResolvedValue(undefined as never);
});

describe("DiagramsPage", () => {
  it("ignores a late rename failure after reopening the same Draw.io diagram", async () => {
    setupApi([diagrams[0]]);
    let reject!: (error: Error) => void;
    vi.mocked(api.patch).mockImplementationOnce(() => new Promise((_, fail) => { reject = fail; }));
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    const openRename = async () => {
      await userEvent.click((await screen.findByText("more_vert")).closest("button")!);
      await userEvent.click(await screen.findByRole("menuitem", { name: /Rename/ }));
      return screen.findByDisplayValue(diagrams[0].name);
    };
    fireEvent.keyDown(await openRename(), { key: "Enter" });
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await openRename();

    await act(async () => reject(new Error("Rename failed")));
    expect(within(screen.getByRole("dialog")).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps the Draw.io draft open if renaming fails", async () => {
    setupApi([diagrams[0]]);
    vi.mocked(api.patch).mockRejectedValueOnce(new Error("Rename failed"));
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await screen.findByText(diagrams[0].name);
    await userEvent.click(screen.getByText("more_vert").closest("button")!);
    await userEvent.click(screen.getByRole("menuitem", { name: /Rename/ }));
    const input = await screen.findByDisplayValue(diagrams[0].name);
    await userEvent.clear(input);
    await userEvent.type(input, "Revised{Enter}");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(input).toHaveValue("Revised");
  });

  it("discards native Edit copies immediately when foreground access becomes unconfirmed", async () => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" };
    setupApi([full]);
    renderPage({ "archimatediagrams.business.manage": true }, "business");
    await screen.findByText(full.name);
    await userEvent.click(screen.getByText("more_vert").closest("button")!);
    await userEvent.click(screen.getByRole("menuitem", { name: /Rename/ }));
    expect(await screen.findByDisplayValue(full.name)).toBeInTheDocument();
    expect(screen.getByDisplayValue(full.description)).toBeInTheDocument();
    let reply!: (value: unknown) => void;
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path.startsWith("/diagrams?") ? new Promise((resolve) => { reply = resolve; }) as never : old(path, options));
    fireEvent(document, new Event("visibilitychange"));
    expect(screen.queryByDisplayValue(full.name)).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue(full.description)).not.toBeInTheDocument();
    expect(screen.queryByText("Digital Transformation")).not.toBeInTheDocument();
    await act(async () => reply([{ id: full.id, name: "Restricted diagram", kind: "archimate", native_access: "filtered", viewpoint_key: "vp-biz" }]));
    expect(await screen.findByText("Restricted diagram")).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Edit Diagram" })).not.toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
  });

  it("invalidates an open native menu so it cannot reopen Edit after a filtered result", async () => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" };
    setupApi([full]);
    const view = renderPage({ "archimatediagrams.business.manage": true }, "business");
    await screen.findByText(full.name);
    await userEvent.click(screen.getByText("more_vert").closest("button")!);
    expect(screen.getByRole("menuitem", { name: /Rename/ })).toBeInTheDocument();
    setupApi([{ ...full, native_access: "filtered", name: "Restricted diagram" }]);
    view.rerender(pageTree({ "archimatediagrams.business.view": true }, "business"));
    expect(screen.queryByRole("menuitem", { name: /Rename/ })).not.toBeInTheDocument();
    expect(await screen.findByText("Restricted diagram")).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Rename/ })).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue(full.name)).not.toBeInTheDocument();
  });

  it("ignores a late native share read after access revalidation", async () => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" };
    setupApi([full]);
    let reply!: (value: unknown) => void;
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1" ? new Promise((resolve) => { reply = resolve; }) as never : old(path, options));
    renderPage({ "archimatediagrams.business.manage": true, "diagrams.publish": true }, "business");
    await screen.findByText(full.name);
    await userEvent.click(screen.getByText("more_vert").closest("button")!);
    await userEvent.click(screen.getByText("Share / embed…"));
    setupApi([{ ...full, native_access: "filtered", name: "Restricted diagram" }]);
    fireEvent(document, new Event("visibilitychange"));
    await screen.findByText("Restricted diagram");
    await act(async () => reply({ id: full.id, name: full.name, is_published: false, public_slug: null, access_mode: "public", allowed_email_domains: [] }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(full.name)).not.toBeInTheDocument();
  });

  it("does not refresh from an obsolete native Edit PATCH completion", async () => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" };
    setupApi([full]);
    let reply!: (value: unknown) => void;
    vi.mocked(api.patch).mockImplementation(() => new Promise((resolve) => { reply = resolve; }));
    renderPage({ "archimatediagrams.business.manage": true }, "business");
    await screen.findByText(full.name);
    await userEvent.click(screen.getByText("more_vert").closest("button")!);
    await userEvent.click(screen.getByRole("menuitem", { name: /Rename/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(1));
    setupApi([{ ...full, native_access: "filtered", name: "Restricted diagram" }]);
    fireEvent(document, new Event("visibilitychange"));
    await screen.findByText("Restricted diagram");
    const reads = vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?")).length;
    await act(async () => reply({}));
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?"))).toHaveLength(reads);
    expect(screen.queryByDisplayValue(full.name)).not.toBeInTheDocument();
  });

  it("keeps the new filter request alive after a delayed favorite removal finishes", async () => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", is_favorite: true, viewpoint_key: "vp-biz" };
    setupApi([full]);
    renderPage({ "archimatediagrams.business.manage": true }, "business");
    await screen.findByText(full.name);
    await userEvent.click(screen.getByText("Favorites"));
    await screen.findByText(full.name);
    let remove!: (value: unknown) => void;
    vi.mocked(api.delete).mockImplementation(() => new Promise((resolve) => { remove = resolve; }));
    const card = screen.getByText(full.name).closest(".MuiCard-root")!;
    await userEvent.click(within(card as HTMLElement).getByText("star").closest("button")!);
    let current!: (value: unknown) => void;
    let currentSignal!: AbortSignal;
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => {
      if (path.startsWith("/diagrams?") && path.includes("mine=true")) {
        currentSignal = options!.signal!;
        return new Promise((resolve) => { current = resolve; }) as never;
      }
      return old(path, options);
    });
    await userEvent.click(screen.getByText("Created by me"));
    await waitFor(() => expect(current).toBeDefined());
    const reads = vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?")).length;
    await act(async () => remove(undefined));
    expect(currentSignal.aborted).toBe(false);
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?"))).toHaveLength(reads);
    await act(async () => current([{ ...full, is_favorite: false }]));
    expect(await screen.findByText(full.name)).toBeInTheDocument();
  });
  it.each(["u1", "other-user"])("hides native rows on foreground and identity %s changes and ignores delayed old lists", async (userId) => {
    const full = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz", thumbnail: "data:image/svg+xml;base64,c2VjcmV0" };
    setupApi([full]);
    const view = renderPage({ "archimatediagrams.business.manage": true }, "business");
    expect(await screen.findByText(full.name)).toBeInTheDocument();
    const old = vi.mocked(api.get).getMockImplementation()!;
    const replies: ((value: unknown) => void)[] = [];
    vi.mocked(api.get).mockImplementation((path, options) => path.startsWith("/diagrams?")
      ? new Promise((resolve) => replies.push(resolve)) as never : old(path, options));
    fireEvent(document, new Event("visibilitychange"));
    expect(screen.queryByText(full.name)).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: full.name })).not.toBeInTheDocument();
    expect(screen.queryByText("5")).not.toBeInTheDocument();
    view.rerender(pageTree({ "archimatediagrams.business.view": true }, "business", userId));
    await waitFor(() => expect(replies).toHaveLength(2));
    await act(async () => replies[1]([{ id: "d1", kind: "archimate", native_access: "filtered", name: "Restricted diagram", viewpoint_key: "vp-biz" }]));
    expect(await screen.findByText("Restricted diagram")).toBeInTheDocument();
    await act(async () => replies[0]([full]));
    expect(screen.queryByText(full.name)).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: full.name })).not.toBeInTheDocument();
  });

  it("hides unverified native rows when the gallery scope changes", async () => {
    setupApi([{ ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" }]);
    renderPage({ "archimatediagrams.business.view": true }, "business");
    expect(await screen.findByText(diagrams[0].name)).toBeInTheDocument();
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path.startsWith("/diagrams?") ? new Promise(() => {}) as never : old(path, options));
    await userEvent.click(screen.getByText("Created by me"));
    expect(screen.queryByText(diagrams[0].name)).not.toBeInTheDocument();
  });

  it("keeps a failed filtered detail masked in the dialog and offers an access Retry", async () => {
    setupApi([{ ...diagrams[0], kind: "archimate", native_access: "filtered", name: "Restricted diagram", viewpoint_key: "vp-biz" }]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1" ? Promise.reject(new ApiError("down", 503, null)) : old(path, options));
    renderPage({ "archimatediagrams.business.view": true }, "business");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    expect(await screen.findByText("Could not verify diagram access.")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?"))).toHaveLength(1);
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1" ? Promise.resolve({ kind: "archimate", native_access: "filtered", archimate_version: "3.2", filtered_view: { nodes: [], connections: [] } }) as never : old(path, options));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
  });

  it("requeries the list only once when foreground revalidation restores full dialog access", async () => {
    const row = { ...diagrams[0], kind: "archimate", native_access: "filtered", name: "Restricted diagram", viewpoint_key: "vp-biz" };
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1" ? Promise.resolve({ ...row, archimate_version: "3.2", filtered_view: { nodes: [], connections: [] } }) as never : old(path, options));
    renderPage({ "archimatediagrams.business.view": true }, "business");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    await screen.findByText("No visible content is available in this diagram.");
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1" ? Promise.resolve({ kind: "archimate", native_access: "full" }) as never : old(path, options));
    fireEvent(document, new Event("visibilitychange"));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?"))).toHaveLength(2);
  });
  it.each(["restored", "denied"])("dismisses a stale filtered row on %s detail and refreshes the list", async (outcome) => {
    setupApi([{ ...diagrams[0], kind: "archimate", native_access: "filtered", name: "Restricted diagram", viewpoint_key: "vp-biz" }]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => {
      if (path === "/diagrams/d1") return outcome === "denied" ? Promise.reject(new ApiError("denied", 404, null)) : Promise.resolve({ native_access: "full", kind: "archimate" }) as never;
      return old(path, options);
    });
    renderPage({ "archimatediagrams.business.view": true }, "business");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    await waitFor(() => expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.startsWith("/diagrams?"))).toHaveLength(2));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(mockNavigate).not.toHaveBeenCalled();
  });
  it.each(["business", "application", "technology"] as const)("opens a filtered %s row in a read-only dialog for a Viewer", async (layer) => {
    const row = { ...diagrams[0], kind: "archimate", native_access: "filtered", name: "Restricted diagram", viewpoint_key: layer === "technology" ? "vp-tech" : "vp-biz" };
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? Promise.resolve({ ...row, archimate_version: "3.2", filtered_view: { nodes: [], connections: [] } }) as never
      : old(path, options));
    renderPage({ [`archimatediagrams.${layer}.view`]: true }, layer);
    await userEvent.click(await screen.findByText("Restricted diagram"));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    expect(mockNavigate).not.toHaveBeenCalled();
    expect(api.patch).not.toHaveBeenCalled();
  });
  it("shows page title and diagram count", async () => {
    renderPage();
    expect(screen.getByText("Diagrams")).toBeInTheDocument();
    // Header count chip (also appears as the Ungrouped group count once loaded).
    await waitFor(() => {
      expect(screen.getAllByText("2").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("hides creation and editing for Draw.io viewers", async () => {
    renderPage({ "diagrams.view": true });
    const card = (await screen.findByText("Architecture Overview")).closest(".MuiCard-root") as HTMLElement;
    expect(screen.queryByText("New Diagram")).not.toBeInTheDocument();
    expect(within(card).queryByText("more_vert")).not.toBeInTheDocument();
  });

  it("does not grant native edits to a Draw.io manager with native read-only access", async () => {
    const row = { ...diagrams[0], kind: "archimate", native_access: "full", viewpoint_key: "vp-biz" };
    setupApi([row]);
    renderPage({ "diagrams.manage": true, "archimatediagrams.business.view": true }, "business");
    const card = (await screen.findByText(row.name)).closest(".MuiCard-root") as HTMLElement;
    expect(within(card).queryByText("more_vert")).not.toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
  });

  it("renders New Diagram button", () => {
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    expect(screen.getByText("New Diagram")).toBeInTheDocument();
  });

  it("shows diagram names grouped under Ungrouped", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
      expect(screen.getByText("Data Flow Map")).toBeInTheDocument();
    });
    expect(screen.getByText("Ungrouped")).toBeInTheDocument();
  });

  it("shows the author on the card", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Ada Admin/)).toBeInTheDocument();
    });
  });

  it("renders a card whose thumbnail SVG has non-Latin1 characters", async () => {
    setupApi([
      { ...diagrams[0], thumbnail: '<svg><text>Strategia – über’ año</text></svg>' },
    ]);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
    });
  });

  it("brightens the star and menu buttons' white backing on hover", async () => {
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await waitFor(() => expect(screen.getByText(/Ada Admin/)).toBeInTheDocument());
    const rules = Array.from(document.querySelectorAll("style"))
      .map((el) => el.textContent ?? "")
      .join("");
    const white = createTheme().palette.common.white;
    const card = screen.getAllByText(/Ada Admin/)[0].closest(".MuiCard-root") as HTMLElement;
    for (const icon of ["star", "more_vert"]) {
      const btn = within(card).getByText(icon).closest("button")!;
      const cls = Array.from(btn.classList).find((c) => c.startsWith("css-"));
      expect(rules).toContain(`.${cls}:hover{background-color:${alpha(white, 0.95)};}`);
    }
  });

  it("marks a diagram an AI agent created with the MCP chip, naming the author", async () => {
    setupApi([
      { ...diagrams[0], created_via: "mcp", created_at: "2025-06-01T10:00:00Z" },
      { ...diagrams[1], created_via: "web" },
    ]);
    renderPage();
    const chip = await screen.findByText("MCP");
    const card = chip.closest(".MuiCard-root") as HTMLElement;
    expect(within(card).getByText("Architecture Overview")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-origin]")).toHaveLength(1);
    await userEvent.hover(chip);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Created via MCP by Ada Admin on 2025-06-01T10:00:00Z",
    );
  });

  it("shows empty state when no diagrams", async () => {
    setupApi([]);
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await waitFor(() => {
      expect(screen.getByText("No diagrams yet. Create one to get started.")).toBeInTheDocument();
    });
  });

  it("opens create dialog and creates diagram", async () => {
    vi.mocked(api.post).mockResolvedValue({ id: "new-id" } as never);
    renderPage({ "diagrams.view": true, "diagrams.manage": true });

    await userEvent.click(screen.getByText("New Diagram"));
    expect(screen.getByText("New Diagram", { selector: "h2" })).toBeInTheDocument();

    const nameInput = screen.getByLabelText("Name");
    await userEvent.type(nameInput, "New Test Diagram");

    const dialog = screen.getByRole("dialog");
    const createBtn = within(dialog).getByRole("button", { name: "Create" });
    await userEvent.click(createBtn);

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/diagrams",
        expect.objectContaining({ name: "New Test Diagram" }),
      );
      expect(mockNavigate).toHaveBeenCalledWith("/diagrams/new-id/edit");
    });
  });

  it("navigates to diagram on card click", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
    });
    await userEvent.click(screen.getByText("Architecture Overview"));
    expect(mockNavigate).toHaveBeenCalledWith("/diagrams/d1");
  });

  it("'Created by me' sidebar filter requests mine=true", async () => {
    renderPage();
    await screen.findByText("Architecture Overview");

    await userEvent.click(screen.getByText("Created by me"));

    await waitFor(() => {
      const calls = vi.mocked(api.get).mock.calls.map((c) => c[0] as string);
      expect(calls.some((u) => u.includes("/diagrams") && u.includes("mine=true"))).toBe(true);
    });
  });

  it("typing in the search box issues a search request", async () => {
    renderPage();
    await screen.findByText("Architecture Overview");

    await userEvent.type(screen.getByPlaceholderText(/Search by name/i), "payment");

    await waitFor(() => {
      const calls = vi.mocked(api.get).mock.calls.map((c) => c[0] as string);
      expect(calls.some((u) => u.includes("search=payment"))).toBe(true);
    });
  });

  it("collapses to a rail and expands again via the sidebar chevron", async () => {
    renderPage();
    await screen.findByText("Architecture Overview");
    // Sidebar is shown inline (expanded) on desktop.
    expect(screen.getByText("Created by me")).toBeInTheDocument();

    // Collapse via the header chevron — content disappears, rail remains.
    const collapseBtn = screen.getByText("chevron_left").closest("button") as HTMLElement;
    await userEvent.click(collapseBtn);
    expect(screen.queryByText("Created by me")).not.toBeInTheDocument();

    // Expand again via the rail chevron.
    const expandBtn = screen.getByText("chevron_right").closest("button") as HTMLElement;
    await userEvent.click(expandBtn);
    expect(screen.getByText("Created by me")).toBeInTheDocument();
  });

  it("clicking a card's star favorites the diagram", async () => {
    renderPage();
    await screen.findByText("Architecture Overview");

    // The card star button's text is exactly "star"; the sidebar "Favorites"
    // button also has a star glyph but reads "starFavorites".
    const cardStar = screen
      .getAllByText("star")
      .map((el) => el.closest("button"))
      .find((b) => b && b.textContent === "star");
    expect(cardStar).toBeTruthy();

    await userEvent.click(cardStar as HTMLElement);

    await waitFor(() => {
      const calls = vi.mocked(api.post).mock.calls.map((c) => c[0] as string);
      expect(calls.some((u) => /\/diagrams\/d\d\/favorite/.test(u))).toBe(true);
    });
  });

  it("shows the group immediately after assigning, without a refresh", async () => {
    // One group exists; the diagram starts ungrouped.
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url.startsWith("/diagram-groups"))
        return Promise.resolve([
          {
            id: "s1", name: "Domain A", color: null, sort_order: 0, diagram_count: 0,
            diagram_count_drawio: 0, diagram_count_archimate: 0,
          },
        ] as never);
      if (url.startsWith("/diagrams")) return Promise.resolve(diagrams as never);
      if (url.startsWith("/cards")) return Promise.resolve(cards as never);
      return Promise.reject(new Error(`no mock for ${url}`));
    });
    vi.mocked(api.put).mockResolvedValue({} as never);

    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await screen.findByText("Architecture Overview");
    // "Domain A" appears once (the sidebar entry); no gallery group yet.
    expect(screen.getAllByText("Domain A").length).toBe(1);

    // Open the card menu → "Add to groups…" → assign stub.
    const moreButtons = screen
      .getAllByRole("button")
      .filter((b) => b.querySelector("span")?.textContent === "more_vert");
    await userEvent.click(moreButtons[0]);
    await userEvent.click(screen.getByText("Add to groups…"));
    await userEvent.click(screen.getByText("stub-assign-save"));

    // The group heading now appears in the gallery too (sidebar + group),
    // in place — no page reload.
    await waitFor(() => {
      expect(screen.getAllByText("Domain A").length).toBe(2);
    });
  });

  it("hides Share / embed from a user without diagrams.publish", async () => {
    // Publishing exposes a diagram outside the instance — it must not appear
    // for someone who can merely view or edit diagrams.
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
    });

    const moreButtons = screen
      .getAllByRole("button")
      .filter((b) => b.querySelector("span")?.textContent === "more_vert");
    await userEvent.click(moreButtons[0]);

    expect(screen.queryByText("Share / embed…")).not.toBeInTheDocument();
  });

  it("shows Share / embed to a user with diagrams.publish", async () => {
    renderPage({ "diagrams.view": true, "diagrams.publish": true });
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
    });

    const moreButtons = screen
      .getAllByRole("button")
      .filter((b) => b.querySelector("span")?.textContent === "more_vert");
    await userEvent.click(moreButtons[0]);

    expect(screen.getByText("Share / embed…")).toBeInTheDocument();
    expect(screen.queryByText("Delete")).not.toBeInTheDocument();
    expect(screen.queryByText("Rename / Edit")).not.toBeInTheDocument();
    expect(screen.queryByText("Add to groups…")).not.toBeInTheDocument();
  });

  it("opens delete dialog and deletes from the context menu", async () => {
    renderPage({ "diagrams.view": true, "diagrams.manage": true });
    await waitFor(() => {
      expect(screen.getByText("Architecture Overview")).toBeInTheDocument();
    });

    const moreButtons = screen
      .getAllByRole("button")
      .filter((b) => b.querySelector("span")?.textContent === "more_vert");
    await userEvent.click(moreButtons[0]);
    await userEvent.click(screen.getByText("Delete"));

    expect(screen.getByText("Delete Diagram")).toBeInTheDocument();

    const deleteBtn = screen.getByRole("button", { name: "Delete" });
    await userEvent.click(deleteBtn);

    await waitFor(() => {
      expect(api.delete).toHaveBeenCalledWith("/diagrams/d1");
    });
  });
});

describe("DiagramsPage — ArchiMate type filter", () => {
  it("hides the ArchiMate option for a user with no ArchiMate permission on any layer", async () => {
    renderPage({ "diagrams.view": true });
    await screen.findByText("Architecture Overview");
    expect(screen.queryByText("ArchiMate")).not.toBeInTheDocument();
  });

  it("shows the ArchiMate option, and its layer -> viewpoint cascade, for a user who may view some layer", async () => {
    renderPage({ "diagrams.view": true, "archimatediagrams.business.view": true });
    await screen.findByText("Architecture Overview");

    await userEvent.click(screen.getByText("ArchiMate"));
    await waitFor(() => {
      const calls = vi.mocked(api.get).mock.calls.map((c) => c[0] as string);
      expect(calls.some((u) => u.includes("/diagrams") && u.includes("kind=archimate"))).toBe(
        true,
      );
    });

    // No layer picked yet: just the Layer select, no Viewpoint select.
    expect(screen.queryByLabelText("Viewpoint")).not.toBeInTheDocument();

    await userEvent.click(screen.getByLabelText("Layer"));
    await userEvent.click(await screen.findByRole("option", { name: "Business" }));

    const viewpointSelect = await screen.findByLabelText("Viewpoint");
    await userEvent.click(viewpointSelect);
    expect(await screen.findByRole("option", { name: "Business VP" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Tech VP" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("option", { name: "Business VP" }));
    await waitFor(() => {
      const calls = vi.mocked(api.get).mock.calls.map((c) => c[0] as string);
      expect(calls.some((u) => u.includes("viewpoint_key=vp-biz"))).toBe(true);
    });
  });

  it("opens an ArchiMate diagram in Architecture Studio, not the DrawIO viewer", async () => {
    setupApi([...diagrams, archimateDiagram]);
    renderPage({ "diagrams.view": true, "archimatediagrams.business.view": true });
    await screen.findByText("Business Capability Map");

    await userEvent.click(screen.getByText("Business Capability Map"));
    expect(mockNavigate).toHaveBeenCalledWith("/admin/architectureStudio/arch1");
  });
});

describe("DiagramsPage — layer-scoped entry points (/business-architecture/diagram etc.)", () => {
  const perms = { "diagrams.view": true, "archimatediagrams.application.view": true };

  it("shows a diagram whose viewpoint's domains include this page's layer, even when its own `layer` classification is different", async () => {
    // "vp-biz" (archimateDiagram's viewpoint) is classified layer="business" but tagged
    // domains=["business","application"] -- real content under both. The old code compared
    // `layer` and would have hidden it from the Application page; it must show here.
    setupApi([archimateDiagram]);
    renderPage(perms, "application");
    expect(await screen.findByText("Business Capability Map")).toBeInTheDocument();
  });

  it("hides a diagram whose viewpoint is not tagged under this page's layer", async () => {
    setupApi([{ ...archimateDiagram, id: "arch2", name: "Tech Landscape", viewpoint_key: "vp-tech" }]);
    renderPage(perms, "application");
    await waitFor(() => expect(vi.mocked(api.get)).toHaveBeenCalled());
    expect(screen.queryByText("Tech Landscape")).not.toBeInTheDocument();
  });
});

describe("DiagramsPage — sidebar group counts by diagram type", () => {
  it("shows a separate Draw.io and ArchiMate count per group, not one blended total", async () => {
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url.startsWith("/diagram-groups"))
        return Promise.resolve([
          {
            id: "g1", name: "Mixed", color: null, sort_order: 0, diagram_count: 3,
            diagram_count_drawio: 2, diagram_count_archimate: 1,
          },
        ] as never);
      if (url.startsWith("/diagrams")) return Promise.resolve(diagrams as never);
      if (url.startsWith("/cards")) return Promise.resolve(cards as never);
      return Promise.reject(new Error(`no mock for ${url}`));
    });
    renderPage();
    await screen.findByText("Mixed");
    expect(screen.getByLabelText("Draw.io diagrams: 2")).toBeInTheDocument();
    expect(screen.getByLabelText("ArchiMate diagrams: 1")).toBeInTheDocument();
  });
});


describe("filtered gallery profile", () => {
  const row = { ...diagrams[0], kind: "archimate", native_access: "filtered", archimate_version: "3.2", name: "Restricted diagram", viewpoint_key: "vp-tech" };
  const permissions = { "archimatediagrams.technology.view": true };
  const detail = { ...row, name: "PRIVATE-TITLE-SENTINEL", card_ids: ["HIDDEN-CARD-ID-SENTINEL"], data: { xml: "PRIVATE-XML-SENTINEL" }, filtered_view: { nodes: [], connections: [] } };

  it.each([undefined, null, "unknown", "4.0"])("rejects filtered detail profile %s before rendering", async (version) => {
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? Promise.resolve({ ...detail, archimate_version: version, filtered_view: { nodes: [{ id: "invalid-node", label: "INVALID-PROFILE-NODE", element_type: "Node", x: 0, y: 0, width: 100, height: 50 }], connections: [] } }) as never : old(path, options));
    renderPage(permissions, "technology");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    const dialog = within(await screen.findByRole("dialog"));
    expect(await dialog.findByText("This ArchiMate version is not available yet.")).toBeVisible();
    expect(dialog.queryByText(/ArchiMate (3\.2|4\.0)/)).not.toBeInTheDocument();
    expect(dialog.queryByRole("img")).not.toBeInTheDocument();
    expect(dialog.queryByText("INVALID-PROFILE-NODE")).not.toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
  });

  it("labels only the authorized dialog projection without adding gallery badges or reads", async () => {
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    let answer!: (value: unknown) => void;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? new Promise(resolve => { answer = resolve; }) as never : old(path, options));
    renderPage(permissions, "technology");
    await screen.findByText("Restricted diagram");
    expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Restricted diagram"));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
    await act(async () => answer(detail));
    expect(await within(dialog).findByText("ArchiMate 3.2")).toBeVisible();
    expect(within(dialog).getByRole("heading", { name: /Restricted diagram/ })).toHaveTextContent("ArchiMate 3.2");
    expect(document.body.innerHTML).not.toContain("PRIVATE-TITLE-SENTINEL");
    expect(document.body.innerHTML).not.toContain("PRIVATE-XML-SENTINEL");
    expect(document.body.innerHTML).not.toContain("HIDDEN-CARD-ID-SENTINEL");
    expect(within(dialog).getAllByRole("button")).toHaveLength(1);
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path === "/diagrams/d1")).toHaveLength(1);
    expect(api.patch).not.toHaveBeenCalled();
  });

  it("removes the label immediately on permission recheck and ignores its stale response after close", async () => {
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    let answer!: (value: unknown) => void;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? Promise.resolve(detail) as never : old(path, options));
    const page = renderPage(permissions, "technology");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? new Promise(resolve => { answer = resolve; }) as never : old(path, options));
    page.rerender(pageTree({ "diagrams.view": true }, "technology"));
    expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
    await waitFor(() => expect(answer).toBeDefined());
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    await act(async () => answer(detail));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
  });

  it("does not resurrect a closed dialog from its pending detail response", async () => {
    setupApi([row]);
    const old = vi.mocked(api.get).getMockImplementation()!;
    let answer!: (value: unknown) => void;
    vi.mocked(api.get).mockImplementation((path, options) => path === "/diagrams/d1"
      ? new Promise(resolve => { answer = resolve; }) as never : old(path, options));
    renderPage(permissions, "technology");
    await userEvent.click(await screen.findByText("Restricted diagram"));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    await act(async () => answer(detail));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
  });
});
