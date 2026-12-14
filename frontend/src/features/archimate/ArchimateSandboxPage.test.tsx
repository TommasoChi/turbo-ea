import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useParams } from "react-router";
import { ApiError } from "@/api/client";
import i18n from "@/i18n";
import { mockApi } from "@/test/apiMock";
import { hookState } from "@/test/hooks";
import { makeUser, renderWithProviders, wrapWithProviders } from "@/test/render";
import ArchimateSandboxPage from "./ArchimateSandboxPage";
import { ARCHIMATE_FORMAT } from "./exchange/exchangeModel";
import { readExchange } from "./exchange/readExchange";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useDateFormat", () => import("@/test/hooks").then((m) => m.useDateFormatModule()));

const t = (key: string, opts?: Record<string, unknown>) => i18n.t(`archimate:${key}`, opts) as string;

const ROWS = [
  { id: "d1", name: "Landscape", updated_at: "2026-05-01T12:00:00Z" },
  { id: "d2", name: "Target", updated_at: "2026-06-02T12:00:00Z" },
];

/** The diagram name of a list row (its ListItemText primary line). */
const rowName = (row: HTMLElement) => row.querySelector(".MuiListItemText-primary")!.textContent ?? "";

function Editor() {
  return <div>editor:{useParams().id}</div>;
}

function renderPage() {
  return renderWithProviders(<ArchimateSandboxPage />, {
    route: "/admin/architectureStudio",
    routes: [
      { path: "/admin/architectureStudio" },
      { path: "/admin/architectureStudio/:id", element: <Editor /> },
    ],
  });
}

const VIEWPOINTS = [
  { key: "organization", name: "Organization", icon: "hub", examples: [] },
];

beforeEach(() => {
  mockApi.reset();
  hookState.reset();
  mockApi.on("get", "/diagrams?kind=archimate", ROWS);
  // ArchimateViewpointPicker (tab=null) lists via the unscoped `listViewpoints()` call.
  mockApi.on("get", "/metamodel/viewpoints?archimate_version=3.2", VIEWPOINTS);
  // ArchimateViewpointPicker's Linked Cards field needs the metamodel for its type icons/labels.
  mockApi.on("get", "/metamodel/types", []);
  mockApi.on("get", "/metamodel/relation-types", []);
});

describe("ArchimateSandboxPage", () => {
  it("shows the empty state and the trademark notice", async () => {
    mockApi.on("get", "/diagrams?kind=archimate", []);
    renderPage();
    expect(await screen.findByText(t("sandbox.empty"))).toBeInTheDocument();
    expect(screen.getByText(t("trademark"))).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: t("sandbox.title") })).toBeInTheDocument();
  });

  it("lists the diagrams with their update date and an Open link each", async () => {
    renderPage();
    const first = (await screen.findByText("Landscape")).closest("li") as HTMLElement;
    const second = screen.getByText("Target").closest("li") as HTMLElement;
    expect(within(first).getByText(t("sandbox.updated", { date: "2026-05-01" }))).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: `${t("sandbox.open")} Landscape` })).toHaveAttribute("href", "/admin/architectureStudio/d1");
    expect(within(second).getByRole("link", { name: `${t("sandbox.open")} Target` })).toHaveAttribute("href", "/admin/architectureStudio/d2");
    expect(screen.queryByText(t("sandbox.empty"))).not.toBeInTheDocument();
  });

  it("shows loadFailed and no empty state when the list cannot be loaded", async () => {
    mockApi.fail("get", "/diagrams?kind=archimate", 500);
    renderPage();
    expect(await screen.findByText(t("sandbox.loadFailed"))).toBeInTheDocument();
    expect(screen.queryByText(t("sandbox.empty"))).not.toBeInTheDocument();
  });

  it("posts the exact payload for a new diagram (with its viewpoint) and opens it", async () => {
    mockApi.on("post", "/diagrams", { id: "new1" });
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: t("sandbox.newDiagram") }));
    await user.type(screen.getByLabelText(t("sandbox.name")), "  My view  ");
    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Organization" }));
    await user.click(await screen.findByText("Blank"));

    expect(await screen.findByText("editor:new1")).toBeInTheDocument();
    const [call] = mockApi.callsOf("post", "/diagrams");
    const body = call.body as {
      name: string;
      kind: string;
      viewpoint_key: string;
      data: { format: string; xml: string };
    };
    expect(Object.keys(body).sort()).toEqual(["archimate_version", "data", "kind", "name", "viewpoint_key"]);
    expect(body.name).toBe("My view");
    expect(body.kind).toBe("archimate");
    expect(body).toHaveProperty("archimate_version", "3.2");
    expect(body.viewpoint_key).toBe("organization");
    expect(Object.keys(body.data).sort()).toEqual(["format", "xml"]);
    expect(body.data.format).toBe(ARCHIMATE_FORMAT);
    const model = readExchange(body.data.xml);
    // The blank model's internal name comes from the Viewpoint, not the diagram's own name
    // (the picker has no diagram-name field to build it from -- see ArchimateViewpointPicker.tsx).
    expect(model.name).toBe("Organization");
    expect(model.views.map((v) => v.name)).toEqual(["Organization"]);
    expect(model.elements).toEqual([]);
  });

  it("shows exampleLoadFailed and does not create a diagram when the example XML can't be fetched", async () => {
    mockApi.on("get", "/metamodel/viewpoints?archimate_version=3.2", [
      { key: "organization", name: "Organization", icon: "hub", examples: [{ id: "ex1", name: "Starter" }] },
    ]);
    mockApi.fail("get", "/diagrams/viewpoints-for-tab/organization/examples/ex1?archimate_version=3.2", 500, "boom");
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: t("sandbox.newDiagram") }));
    await user.type(screen.getByLabelText(t("sandbox.name")), "My view");
    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Organization" }));
    await user.click(await screen.findByText("Starter"));

    expect(
      await screen.findByText("Couldn't load that example. Try again, or start from Blank."),
    ).toBeInTheDocument();
    expect(mockApi.callsOf("post", "/diagrams")).toHaveLength(0);
    mockApi.on("get", "/diagrams/viewpoints-for-tab/organization/examples/ex1?archimate_version=3.2", { xml: "<model/>" });
    mockApi.on("post", "/diagrams", { id: "retry" });
    await user.click(screen.getByText("Starter"));
    expect(await screen.findByText("editor:retry")).toBeInTheDocument();
  });

  it("requires a name before a viewpoint pick does anything, then lets it proceed", async () => {
    mockApi.on("post", "/diagrams", { id: "new1" });
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: t("sandbox.newDiagram") }));
    expect(screen.getByText(i18n.t("diagrams:archimatePicker.nameRequired") as string)).toBeInTheDocument();

    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Organization" }));
    await user.click(await screen.findByText("Blank"));
    // No name yet -- the click must be a no-op.
    expect(mockApi.callsOf("post")).toEqual([]);

    await user.type(screen.getByLabelText(t("sandbox.name")), "x");
    expect(screen.queryByText(i18n.t("diagrams:archimatePicker.nameRequired") as string)).not.toBeInTheDocument();
    await user.click(await screen.findByText("Blank"));
    expect(await screen.findByText("editor:new1")).toBeInTheDocument();
  });

  it("shows the server's reason and stays on the page when the create is rejected", async () => {
    mockApi.fail("post", "/diagrams", 422, "name already taken");
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: t("sandbox.newDiagram") }));
    await user.type(screen.getByLabelText(t("sandbox.name")), "Dup");
    await user.click(await screen.findByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Organization" }));
    await user.click(await screen.findByText("Blank"));

    expect(await screen.findByText(t("sandbox.createFailed", { reason: "name already taken" }))).toBeInTheDocument();
    expect(screen.queryByText(/^editor:/)).not.toBeInTheDocument();
    // The typed name is kept so the admin can fix it and retry.
    expect(screen.getByLabelText(t("sandbox.name"))).toHaveValue("Dup");
  });

  it("asks before deleting, then deletes, refreshes the list and confirms", async () => {
    let remaining = [...ROWS];
    mockApi.on("get", "/diagrams?kind=archimate", () => remaining);
    mockApi.on("delete", "/diagrams/d1", () => {
      remaining = remaining.filter((r) => r.id !== "d1");
      return null;
    });
    const { user } = renderPage();
    const row = (await screen.findByText("Landscape")).closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: `${t("sandbox.delete")} ${rowName(row)}` }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(t("sandbox.deleteTitle"))).toBeInTheDocument();
    expect(within(dialog).getByText(t("sandbox.deleteBody", { name: "Landscape" }))).toBeInTheDocument();
    expect(mockApi.callsOf("delete")).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: t("sandbox.delete") }));
    expect(await screen.findByText(t("sandbox.deleted"))).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Landscape")).not.toBeInTheDocument());
    expect(screen.getByText("Target")).toBeInTheDocument();
    expect(mockApi.callsOf("delete").map((c) => c.path)).toEqual(["/diagrams/d1"]);
    expect(mockApi.callsOf("get", "/diagrams?kind=archimate")).toHaveLength(2);
  });

  it("does not delete when the confirmation is cancelled", async () => {
    const { user } = renderPage();
    const row = (await screen.findByText("Landscape")).closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: `${t("sandbox.delete")} ${rowName(row)}` }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: i18n.t("common:actions.cancel") }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(mockApi.callsOf("delete")).toEqual([]);
    expect(screen.getByText("Landscape")).toBeInTheDocument();
  });

  it("keeps the confirmation open and shows the error when the delete fails", async () => {
    mockApi.fail("delete", "/diagrams/d2", 500, "database is down");
    const { user } = renderPage();
    const row = (await screen.findByText("Target")).closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: `${t("sandbox.delete")} ${rowName(row)}` }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: t("sandbox.delete") }));

    expect(await within(dialog).findByText("database is down")).toBeInTheDocument();
    expect(screen.queryByText(t("sandbox.deleted"))).not.toBeInTheDocument();
    expect(screen.getByText("Target")).toBeInTheDocument();
  });

  it("names the diagram in each row's Open and Delete buttons", async () => {
    renderPage();
    await screen.findByText("Landscape");
    expect(screen.getByRole("link", { name: `${t("sandbox.open")} Target` })).toHaveAttribute("href", "/admin/architectureStudio/d2");
    expect(screen.getByRole("button", { name: `${t("sandbox.delete")} Landscape` })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: `${t("sandbox.delete")} Target` })).toBeInTheDocument();
  });

  it("shows a progress indicator until the first list arrives, and no empty state meanwhile", async () => {
    let release: (rows: typeof ROWS) => void = () => {};
    mockApi.on("get", "/diagrams?kind=archimate", () => new Promise<typeof ROWS>((ok) => (release = ok)));
    renderPage();
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.queryByText(t("sandbox.empty"))).not.toBeInTheDocument();
    release(ROWS);
    expect(await screen.findByText("Landscape")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("drops a failed delete's error on Cancel, and when another row's Delete opens the dialog", async () => {
    mockApi.fail("delete", /^\/diagrams\//, 500, "database is down");
    const { user } = renderPage();
    await screen.findByText("Landscape");
    const del = (name: string) => screen.getByRole("button", { name: `${t("sandbox.delete")} ${name}` });

    await user.click(del("Target"));
    let dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: t("sandbox.delete") }));
    expect(await within(dialog).findByText("database is down")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: i18n.t("common:actions.cancel") }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    // Same row again: no stale error.
    await user.click(del("Target"));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByText("database is down")).not.toBeInTheDocument();

    // Fail again, close with Cancel, open ANOTHER row: still no stale error.
    await user.click(within(dialog).getByRole("button", { name: t("sandbox.delete") }));
    expect(await within(dialog).findByText("database is down")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: i18n.t("common:actions.cancel") }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(del("Landscape"));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByText("database is down")).not.toBeInTheDocument();
    expect(within(dialog).getByText(t("sandbox.deleteBody", { name: "Landscape" }))).toBeInTheDocument();
  });

  it("keeps the diagram's name in the confirmation while it fades out", async () => {
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: `${t("sandbox.delete")} Landscape` }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: i18n.t("common:actions.cancel") }));
    // The dialog is still in the DOM (closing transition): its text must not have gone blank.
    expect(screen.getByText(t("sandbox.deleteBody", { name: "Landscape" }))).toBeInTheDocument();
  });

  it("drops the stale rows and shows the load error when the reload after a delete fails", async () => {
    let reads = 0;
    mockApi.on("get", "/diagrams?kind=archimate", () => {
      if (++reads > 1) throw new ApiError("boom", 500, "boom");
      return ROWS;
    });
    mockApi.on("delete", "/diagrams/d1", null);
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: `${t("sandbox.delete")} Landscape` }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: t("sandbox.delete") }));

    expect(await screen.findByText(t("sandbox.loadFailed"))).toBeInTheDocument();
    expect(screen.getByText(t("sandbox.deleted"))).toBeInTheDocument();
    expect(screen.queryByText("Landscape")).not.toBeInTheDocument();
    expect(screen.queryByText("Target")).not.toBeInTheDocument();
    expect(screen.queryByText(t("sandbox.empty"))).not.toBeInTheDocument();
  });

  it("keeps its required name and viewpoint after a localized version failure, then retries", async () => {
    mockApi.fail("post", "/diagrams", 409, "archimate_version_unavailable");
    const { user } = renderPage();
    await screen.findByText("Landscape");
    await user.click(screen.getByRole("button", { name: t("sandbox.newDiagram") }));
    expect(screen.getByRole("button", { name: "3.2" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "4.0" })).toBeDisabled();
    await user.type(screen.getByLabelText(t("sandbox.name")), "Keep me");
    await user.click(screen.getByRole("combobox"));
    await user.click(await screen.findByRole("option", { name: "Organization" }));
    await user.click(screen.getByText("Blank"));
    expect(await screen.findByText("This ArchiMate version is not available yet.")).toBeInTheDocument();
    expect(screen.getByLabelText(t("sandbox.name"))).toHaveValue("Keep me");
    expect(screen.getByRole("combobox")).toHaveValue("Organization");
    mockApi.on("post", "/diagrams", { id: "retry" });
    await user.click(screen.getByText("Blank"));
    expect(await screen.findByText("editor:retry")).toBeInTheDocument();
  });


  it("keeps deletion pending during a permission refresh", async () => {
    let release!: () => void;
    mockApi.on("delete", "/diagrams/d1", () => new Promise<null>((resolve) => {
      release = () => resolve(null);
    }));
    const account = makeUser();
    const view = renderWithProviders(<ArchimateSandboxPage />, { user: account });
    await screen.findByText("Landscape");
    await view.user.click(screen.getByRole("button", { name: `${t("sandbox.delete")} Landscape` }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: t("sandbox.delete") });
    await view.user.click(confirm);
    expect(mockApi.callsOf("delete")).toHaveLength(1);
    view.rerender(wrapWithProviders(<ArchimateSandboxPage />, {
      user: { ...account, permissions: { "archimatediagrams.business.manage": true } },
    }));
    expect(confirm).toBeDisabled();
    fireEvent.click(confirm);
    expect(mockApi.callsOf("delete")).toHaveLength(1);
    await act(async () => release());
    expect(await screen.findByText(t("sandbox.deleted"))).toBeInTheDocument();
  });

});
