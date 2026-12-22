import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent, within, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { AuthProvider } from "@/hooks/AuthContext";
import { hookState } from "@/test/hooks";
import i18n from "@/i18n";
import type { User } from "@/types";
import CreateDiagramDialog from "./CreateDiagramDialog";

vi.mock("@/api/client", async (original) => ({ ...(await original<typeof import("@/api/client")>()), api: { get: vi.fn().mockResolvedValue({ items: [] }), post: vi.fn() } }));
import { ApiError } from "@/api/client";
import { getViewpointExampleXml } from "@/api/diagrams";
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useArchimateEnabled", () =>
  import("@/test/hooks").then((m) => m.useArchimateEnabledModule()),
);

const createDiagram = vi.fn().mockResolvedValue({ id: "new-diagram" });
vi.mock("@/api/diagrams", () => ({
  createDiagram: (...args: unknown[]) => createDiagram(...args),
  listViewpointsForTab: vi.fn().mockResolvedValue([
    { key: "organization", name: "Organization", icon: "account_tree", examples: [] },
  ]),
  getSuggestedCards: vi.fn().mockResolvedValue([]),
  getViewpointExampleXml: vi.fn(),
}));

function renderAs(permissions: Record<string, boolean>) {
  const user = { id: "u", display_name: "U", email: "u@t", role: "member", permissions } as unknown as User;
  render(
    <MemoryRouter>
      <AuthProvider user={user} refreshUser={vi.fn()}>
        <CreateDiagramDialog open onClose={vi.fn()} />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("CreateDiagramDialog — ArchiMate kind toggle", () => {
  beforeEach(() => {
    hookState.reset();
    hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
  });

  it("is offered with an ArchiMate manage key on any one layer", () => {
    renderAs({ "diagrams.manage": true, "archimatediagrams.technology.manage": true });
    expect(screen.getByRole("button", { name: /archimate/i })).toBeInTheDocument();
  });

  it("is hidden with only diagrams.* or only a view key", () => {
    renderAs({ "diagrams.manage": true, "archimatediagrams.business.view": true });
    expect(screen.queryByRole("button", { name: /archimate/i })).not.toBeInTheDocument();
  });

  it("is hidden when the ArchiMate module is off", () => {
    hookState.archimate = { archimateEnabled: false, archimateLoaded: true };
    renderAs({ "*": true });
    expect(screen.queryByRole("button", { name: /archimate/i })).not.toBeInTheDocument();
  });
});

describe("CreateDiagramDialog — ArchiMate default name", () => {
  beforeEach(() => {
    hookState.reset();
    hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
    createDiagram.mockReset().mockResolvedValue({ id: "new-diagram" });
  });

  it("defaults the diagram name to the picked viewpoint's name when left blank", async () => {
    const user = userEvent.setup();
    renderAs({ "diagrams.manage": true, "archimatediagrams.technology.manage": true });

    await user.click(screen.getByRole("button", { name: /archimate/i }));
    await user.click(await screen.findByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    await user.click(await screen.findByText(/blank/i));

    await waitFor(() => expect(createDiagram).toHaveBeenCalled());
    expect(createDiagram.mock.calls[0][0]).toMatchObject({ name: "Organization", archimate_version: "3.2" });
  });
});


describe("native profile creation", () => {
  beforeEach(() => {
    hookState.reset();
    hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
    createDiagram.mockReset().mockResolvedValue({ id: "new-diagram" });
  });

  it("sends a native profile only while ArchiMate is selected", async () => {
    const user = userEvent.setup();
    renderAs({ "*": true });
    await user.type(screen.getByLabelText("Name"), "Half typed");
    await user.click(screen.getByRole("button", { name: /archimate/i }));
    expect(screen.getByRole("button", { name: "3.2" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "4.0" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "4.0" }));
    expect(getViewpointExampleXml).not.toHaveBeenCalled();
    await user.click(screen.getByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    await user.click(screen.getByText("Blank"));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
    const nativeBody = createDiagram.mock.calls[0][0];
    expect(nativeBody.archimate_version).toBe("3.2");
    expect(nativeBody.name).toBe("Half typed");
    await user.click(screen.getByRole("button", { name: /draw/i }));
    expect(screen.getByLabelText("Name")).toHaveValue("Half typed");
    expect(screen.queryByText("ArchiMate version")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(2));
    const drawioBody = createDiagram.mock.calls[1][0];
    expect(drawioBody).not.toHaveProperty("archimate_version");
  });

  it("localizes unavailable profiles and retains the name and viewpoint for retry", async () => {
    createDiagram.mockRejectedValueOnce(new ApiError("raw", 409, "archimate_version_unavailable"));
    const user = userEvent.setup();
    renderAs({ "*": true });
    await user.type(screen.getByLabelText("Name"), "Keep me");
    await user.click(screen.getByRole("button", { name: /archimate/i }));
    await user.click(screen.getByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    await user.click(screen.getByText("Blank"));
    expect(await screen.findByText("This ArchiMate version is not available yet.")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Keep me");
    expect(screen.getByLabelText(/viewpoint/i)).toHaveValue("Organization");
    expect(screen.queryByText("archimate_version_unavailable")).not.toBeInTheDocument();
    await user.click(screen.getByText("Blank"));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(2));
  });

  it("ignores a pending native completion after closing and reopening", async () => {
    let release!: (value: { id: string }) => void;
    createDiagram.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    const onCreated = vi.fn();
    const onClose = vi.fn();
    const auth = { permissions: { "*": true } } as unknown as User;
    const ui = (open: boolean) => <MemoryRouter><AuthProvider user={auth} refreshUser={vi.fn()}><CreateDiagramDialog open={open} onClose={onClose} onCreated={onCreated} /></AuthProvider></MemoryRouter>;
    const view = render(ui(true));
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /archimate/i }));
    await user.click(screen.getByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    fireEvent.click(screen.getByText("Blank"));
    fireEvent.click(screen.getByText("Blank"));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    view.rerender(ui(false));
    view.rerender(ui(true));
    await act(async () => release({ id: "obsolete" }));
    expect(onCreated).not.toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("ArchiMate version")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /archimate/i }));
    expect(screen.getByRole("button", { name: "3.2" })).toHaveAttribute("aria-pressed", "true");
  });

  it.each(["identity", "permission"])("ignores a pending native submit after an %s change", async (change) => {
    let release!: (value: { id: string }) => void;
    createDiagram.mockImplementationOnce(() => new Promise((resolve) => { release = resolve; }));
    const onCreated = vi.fn();
    const onClose = vi.fn();
    const first = { id: "first", permissions: { "*": true } } as unknown as User;
    const next = { id: change === "identity" ? "next" : "first", permissions: change === "identity" ? { "*": true } : { "diagrams.manage": true } } as unknown as User;
    const ui = (account: User) => <MemoryRouter><AuthProvider user={account} refreshUser={vi.fn()}><CreateDiagramDialog open onClose={onClose} onCreated={onCreated} /></AuthProvider></MemoryRouter>;
    const view = render(ui(first));
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /archimate/i }));
    await user.click(screen.getByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    await user.click(screen.getByText("Blank"));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
    view.rerender(ui(next));
    await act(async () => release({ id: "obsolete" }));
    expect(onCreated).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

});

describe("independent diagram creation grants", () => {
  beforeEach(() => {
    hookState.reset();
    hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
    createDiagram.mockReset().mockResolvedValue({ id: "created" });
  });

  it("a viewer cannot create a diagram", () => {
    renderAs({ "diagrams.view": true });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(createDiagram).not.toHaveBeenCalled();
  });

  it("a native-only manager starts in Studio and Enter cannot create Draw.io", async () => {
    renderAs({ "archimatediagrams.technology.manage": true });
    expect(screen.queryByRole("combobox", { name: "Notation" })).toBeNull();
    expect(screen.queryByRole("button", { name: /draw/i })).toBeNull();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Name"), "Native only{Enter}");
    expect(createDiagram).not.toHaveBeenCalled();
    await user.click(screen.getByLabelText(/viewpoint/i));
    await user.click(await screen.findByText("Organization"));
    await user.click(screen.getByText("Blank"));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
    expect(createDiagram.mock.calls[0][0]).toMatchObject({ kind: "archimate", archimate_version: "3.2" });
  });
});

const manager = { id: "manager", permissions: { "diagrams.manage": true } } as unknown as User;

function renderDialog() {
  return render(
    <MemoryRouter>
      <AuthProvider user={manager} refreshUser={vi.fn()}><CreateDiagramDialog open onClose={() => {}} navigateOnCreate={false} /></AuthProvider>
    </MemoryRouter>,
  );
}

async function create(name: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "Name" }), { target: { value: name } });
  fireEvent.click(screen.getByRole("button", { name: "Create" }));
  await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
  return createDiagram.mock.calls[0][0] as { name: string; data: { notation: string } };
}

beforeEach(() => {
  hookState.reset();
  createDiagram.mockReset().mockResolvedValue({ id: "d-new" });
});


function pickNotation(label: string) {
  fireEvent.mouseDown(screen.getByRole("combobox", { name: "Notation" }));
  fireEvent.click(within(screen.getByRole("listbox")).getByRole("option", { name: label }));
}

describe("CreateDiagramDialog notation", () => {
  it("retains the Draw.io name when creation fails on Enter", async () => {
    createDiagram.mockRejectedValueOnce(new Error("Creation failed"));
    renderDialog();
    const input = screen.getByRole("textbox", { name: "Name" });
    await userEvent.type(input, "Landscape{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Creation failed");
    expect(input).toHaveValue("Landscape");
    expect(screen.getByRole("button", { name: "Create" })).toBeEnabled();
  });

  it("starts on standard and stamps it on the new diagram", async () => {
    renderDialog();
    const select = await screen.findByRole("combobox", { name: "Notation" });
    expect(select).toHaveTextContent("Standard");
    // The choice explains itself under the field.
    const helper = document.getElementById(select.getAttribute("aria-describedby")!.split(" ")[0])!;
    expect(helper.textContent!.length).toBeGreaterThan(0);
    expect(helper.textContent).toBe(i18n.t("diagrams:gallery.notation.helperText"));
    const body = await create("Landscape");
    expect(body).toMatchObject({ name: "Landscape", data: { notation: "standard" } });
  });

  it("writes ArchiMate when the user picks it", async () => {
    renderDialog();
    await screen.findByRole("combobox", { name: "Notation" });
    pickNotation("ArchiMate® 4.0");
    expect(screen.getByRole("combobox", { name: "Notation" })).toHaveTextContent("ArchiMate® 4.0");
    const body = await create("Layered");
    expect(body.data).toEqual({ notation: "archimate" });
  });

  it("keeps what was typed when a notation is picked", async () => {
    renderDialog();
    const name = screen.getByRole("textbox", { name: "Name" });
    fireEvent.change(name, { target: { value: "Half typed" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Description" }), {
      target: { value: "Notes" },
    });
    pickNotation("ArchiMate® 4.0");
    expect(name).toHaveValue("Half typed");
    expect(screen.getByRole("textbox", { name: "Description" })).toHaveValue("Notes");
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(createDiagram).toHaveBeenCalledTimes(1));
    expect(createDiagram.mock.calls[0][0]).toMatchObject({
      name: "Half typed",
      description: "Notes",
      data: { notation: "archimate" },
    });
  });

  it("starts on standard again when it is reopened after ArchiMate was picked", async () => {
    const view = render(
      <MemoryRouter>
        <AuthProvider user={manager} refreshUser={vi.fn()}><CreateDiagramDialog open onClose={() => {}} navigateOnCreate={false} /></AuthProvider>
      </MemoryRouter>,
    );
    await screen.findByRole("combobox", { name: "Notation" });
    pickNotation("ArchiMate® 4.0");
    expect(screen.getByRole("combobox", { name: "Notation" })).toHaveTextContent("ArchiMate® 4.0");
    for (const open of [false, true]) {
      view.rerender(
        <MemoryRouter>
          <AuthProvider user={manager} refreshUser={vi.fn()}><CreateDiagramDialog open={open} onClose={() => {}} navigateOnCreate={false} /></AuthProvider>
        </MemoryRouter>,
      );
    }
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Notation" })).toHaveTextContent("Standard"),
    );
    const body = await create("Again");
    expect(body.data).toEqual({ notation: "standard" });
  });
});
