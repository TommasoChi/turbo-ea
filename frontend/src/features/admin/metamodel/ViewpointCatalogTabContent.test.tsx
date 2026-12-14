import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthProvider } from "@/hooks/AuthContext";
import type { User } from "@/types";
import ViewpointCatalogTabContent from "./ViewpointCatalogTabContent";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
  apiErrorMessage: (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback),
}));
import { ApiError, api } from "@/api/client";

const ADMIN_USER = { id: "u1", permissions: { "*": true } } as unknown as User;

/** Renders with a signed-in admin so the per-row action buttons aren't disabled. */
function renderAsAdmin() {
  return render(
    <AuthProvider user={ADMIN_USER} refreshUser={vi.fn()}>
      <ViewpointCatalogTabContent />
    </AuthProvider>,
  );
}

const ORGANIZATION = {
  key: "organization", name: "Organization", icon: "account_tree", layer: "business",
  is_standard: true, is_hidden: false, objects: ["BusinessActor"], domains: ["business"],
};
const LAYERED = {
  key: "layered", name: "Layered", icon: "layers", layer: "other",
  is_standard: true, is_hidden: false, objects: ["BusinessActor", "ApplicationComponent", "Node"],
  domains: ["business", "application", "technology"],
};

describe("ViewpointCatalogTabContent", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset().mockResolvedValue([ORGANIZATION]);
    vi.mocked(api.post).mockReset();
    vi.mocked(api.patch).mockReset();
    vi.mocked(api.delete).mockReset();
  });

  it("keeps all viewpoint actions inside a locally scrollable table", async () => {
    renderAsAdmin();
    const row = (await screen.findByText("Organization")).closest("tr")!;
    expect(screen.getByRole("table").parentElement).toHaveStyle({ overflowX: "auto", width: "100%", containerType: "inline-size" });
    expect(within(row).getByRole("button", { name: "Hidden" })).toBeEnabled();
    expect(within(row).getByRole("button", { name: "Delete" })).toBeEnabled();
  });

  it("lists viewpoints with their layer badge and object count", async () => {
    render(<ViewpointCatalogTabContent />);
    expect(await screen.findByText("Organization")).toBeInTheDocument();
    // The layer chip renders the translated layer name (`layers.business` in
    // en/archimate.json is "Business"), not the raw backend value -- same
    // localization every sibling layer `Select` in this feature uses. The
    // domain chip renders the same word for this fixture's domains, hence 2.
    expect(screen.getAllByText("Business")).toHaveLength(2);
  });

  it("shows the viewpoint's domain(s), derived server-side, as a chip per domain", async () => {
    vi.mocked(api.get).mockResolvedValue([ORGANIZATION, LAYERED]);
    render(<ViewpointCatalogTabContent />);
    const orgRow = (await screen.findByText("Organization")).closest("tr")!;
    // "Business" appears twice in this row: the Layer chip and the Domain chip.
    expect(within(orgRow).getAllByText("Business")).toHaveLength(2);
    expect(within(orgRow).queryByText("Application & Data")).toBeNull();
    expect(within(orgRow).queryByText("Technology")).toBeNull();

    const layeredRow = screen.getByText("Layered").closest("tr")!;
    expect(within(layeredRow).getByText("Business")).toBeInTheDocument();
    expect(within(layeredRow).getByText("Application & Data")).toBeInTheDocument();
    expect(within(layeredRow).getByText("Technology")).toBeInTheDocument();
  });

  it("opens the edit dialog for a new Viewpoint from the New Viewpoint button", async () => {
    const user = userEvent.setup();
    renderAsAdmin();
    await screen.findByText("Organization");
    await user.click(screen.getByRole("button", { name: /New Viewpoint/i }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("opens the edit dialog for an existing Viewpoint when its name is clicked", async () => {
    const user = userEvent.setup();
    render(<ViewpointCatalogTabContent />);
    await user.click(await screen.findByText("Organization"));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Edit Viewpoint");
    expect(within(dialog).getByDisplayValue("Organization")).toBeInTheDocument();
  });

  it("toggles a Viewpoint's hidden state and refetches the list", async () => {
    vi.mocked(api.patch).mockResolvedValue({ ...ORGANIZATION, is_hidden: true });
    const user = userEvent.setup();
    renderAsAdmin();
    await screen.findByText("Organization");
    const callsBefore = vi.mocked(api.get).mock.calls.length;
    await user.click(screen.getByRole("button", { name: /^Hidden$/i }));
    expect(api.patch).toHaveBeenCalledWith("/metamodel/viewpoints/organization?archimate_version=3.2", { is_hidden: true });
    await waitFor(() => expect(vi.mocked(api.get).mock.calls.length).toBeGreaterThan(callsBefore));
  });

  it("deletes a Viewpoint after confirmation and refetches the list", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(api.delete).mockResolvedValue({ status: "deleted", key: "organization" });
    const user = userEvent.setup();
    renderAsAdmin();
    await screen.findByText("Organization");
    const callsBefore = vi.mocked(api.get).mock.calls.length;
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(confirmSpy).toHaveBeenCalled();
    expect(api.delete).toHaveBeenCalledWith("/metamodel/viewpoints/organization?archimate_version=3.2");
    await waitFor(() => expect(vi.mocked(api.get).mock.calls.length).toBeGreaterThan(callsBefore));
    confirmSpy.mockRestore();
  });

  it("does nothing when delete is cancelled at the confirm prompt", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    const user = userEvent.setup();
    renderAsAdmin();
    await screen.findByText("Organization");
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(api.delete).not.toHaveBeenCalled();
    confirmSpy.mockRestore();
  });

  it("shows a dismissable error alert when the delete call fails", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(api.delete).mockRejectedValue(new Error("cannot delete: in use"));
    const user = userEvent.setup();
    renderAsAdmin();
    await screen.findByText("Organization");
    await user.click(screen.getByRole("button", { name: /Delete/i }));
    expect(await screen.findByText("cannot delete: in use")).toBeInTheDocument();
    confirmSpy.mockRestore();
  });
  it("shows a localized version failure and retries the active catalogue", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new ApiError("unavailable", 422, "archimate_version_unavailable")).mockResolvedValue([ORGANIZATION]);
    renderAsAdmin();
    expect(await screen.findByRole("alert")).toHaveTextContent("This ArchiMate version is not available");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Organization")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps metadata and newly uploaded examples through catalogue refreshes", async () => {
    const user = userEvent.setup();
    let reads = 0;
    let refresh!: (rows: unknown[]) => void;
    vi.mocked(api.get).mockImplementation((path) => path.includes("enterprise-objects") ? Promise.resolve([{ key: "Node", name: "Node" }]) : reads++ === 0 ? Promise.resolve([ORGANIZATION]) : new Promise((resolve) => { refresh = resolve; }));
    vi.mocked(api.post).mockResolvedValue({ id: "added" });
    renderAsAdmin();
    await user.click(await screen.findByText("Organization"));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Name"), " draft");
    await user.click(within(dialog).getByRole("combobox", { name: "Add object" }));
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(within(dialog).getByRole("button", { name: /Add$/ }));
    await waitFor(() => expect(within(dialog).getByLabelText("Name")).toHaveValue("Organization draft"));
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect(within(dialog).getByText("Node")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Example name"), "New example");
    vi.mocked(api.post).mockResolvedValue({ id: "example", name: "New example" });
    const file = new File(["<xml/>"], "example.xml", { type: "text/xml" });
    Object.defineProperty(file, "text", { value: async () => "<xml/>" });
    await user.upload(screen.getByTestId("viewpoint-example-file"), file);
    expect(await within(dialog).findByText("New example")).toBeInTheDocument();
    await act(async () => refresh([ORGANIZATION]));
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect(within(dialog).getByText("New example")).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Name")).toHaveValue("Organization draft");
  });

  it("retains the created key when refreshing an initially empty catalogue", async () => {
    const user = userEvent.setup();
    let reads = 0;
    let refresh!: (rows: unknown[]) => void;
    vi.mocked(api.get).mockImplementation((path) => path.includes("enterprise-objects") || reads++ === 0 ? Promise.resolve([]) : new Promise((resolve) => { refresh = resolve; }));
    vi.mocked(api.post).mockResolvedValue({ ...ORGANIZATION, key: "custom", name: "Custom" });
    renderAsAdmin();
    await user.click(await screen.findByRole("button", { name: /New Viewpoint/ }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Key"), "custom");
    await user.type(within(dialog).getByLabelText("Name"), "Custom");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(within(dialog).getByLabelText("Key")).toBeDisabled());
    await act(async () => refresh([]));
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect(within(dialog).getByLabelText("Key")).toHaveValue("custom");
    expect(within(dialog).getByLabelText("Name")).toHaveValue("Custom");
  });

  it("closes the old identity dialog and ignores its late mutation refresh", async () => {
    const user = userEvent.setup();
    let finish!: (value: unknown) => void;
    vi.mocked(api.patch).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const view = renderAsAdmin();
    await user.click(await screen.findByText("Organization"));
    await user.type(screen.getByLabelText("Name"), " draft");
    await user.click(screen.getByRole("button", { name: "Save" }));
    vi.mocked(api.get).mockResolvedValue([LAYERED]);
    view.rerender(<AuthProvider user={{ ...ADMIN_USER, id: "u2" }} refreshUser={vi.fn()}><ViewpointCatalogTabContent /></AuthProvider>);
    expect(await screen.findByText("Layered")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const count = vi.mocked(api.get).mock.calls.length;
    await act(async () => finish(ORGANIZATION));
    expect(api.get).toHaveBeenCalledTimes(count);
    expect(screen.getByText("Layered")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("uses a viewpoint catalogue fallback for an ordinary read failure", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("offline"));
    renderAsAdmin();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the viewpoint catalogue.");
  });

  it("removes a deleted viewpoint immediately and keeps it unavailable after refresh failure", async () => {
    const user = userEvent.setup();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    let rejectRefresh!: (failure: Error) => void;
    vi.mocked(api.get).mockResolvedValueOnce([{ ...ORGANIZATION, is_standard: false }, LAYERED]).mockReturnValueOnce(new Promise((_, reject) => { rejectRefresh = reject; }));
    vi.mocked(api.delete).mockResolvedValue({ status: "deleted", key: "organization" });
    renderAsAdmin();
    const row = (await screen.findByText("Organization")).closest("tr")!;
    await user.click(within(row).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Organization" })).not.toBeInTheDocument());
    expect(screen.getByText("Layered")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    await act(async () => rejectRefresh(new Error("offline")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the viewpoint catalogue.");
    expect(screen.queryByText("Organization")).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Delete" })).toHaveLength(1);
    expect(api.delete).toHaveBeenCalledTimes(1);
    confirmSpy.mockRestore();
  });

  it("keeps a soft-deleted built-in viewpoint restorable through failed refreshes", async () => {
    const user = userEvent.setup();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    let rejectRefresh!: (failure: Error) => void;
    vi.mocked(api.get).mockRejectedValue(new Error("offline"))
      .mockResolvedValueOnce([ORGANIZATION])
      .mockReturnValueOnce(new Promise((_, reject) => { rejectRefresh = reject; }));
    vi.mocked(api.delete).mockResolvedValue({ status: "hidden", key: "organization" });
    renderAsAdmin();
    const row = (await screen.findByText("Organization")).closest("tr")!;
    await user.click(within(row).getByRole("button", { name: "Delete" }));
    expect(await within(row).findByRole("button", { name: "Restore" })).toBeInTheDocument();
    expect(within(row).getByText("Hidden")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    await act(async () => rejectRefresh(new Error("offline")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the viewpoint catalogue.");
    expect(within(row).getByRole("button", { name: "Restore" })).toBeInTheDocument();
    vi.mocked(api.patch).mockResolvedValue({ ...ORGANIZATION, is_hidden: false });
    await user.click(within(row).getByRole("button", { name: "Restore" }));
    expect(await within(row).findByRole("button", { name: "Hidden" })).toBeInTheDocument();
    expect(within(row).queryByText("Hidden")).not.toBeInTheDocument();
    expect(within(row).queryByRole("button", { name: "Restore" })).not.toBeInTheDocument();
    confirmSpy.mockRestore();
  });

});
