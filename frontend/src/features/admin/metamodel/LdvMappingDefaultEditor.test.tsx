import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import { invalidateArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import type { EnterpriseObject } from "@/types";
import LdvMappingDefaultEditor from "./LdvMappingDefaultEditor";
import { invalidateArchimateEnabled } from "@/hooks/useArchimateEnabled";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn(), put: vi.fn() },
}));
vi.mock("@/hooks/AuthContext", () => ({ useAuthContext: () => ({ user: { id: "admin", permissions: { "*": true } } }) }));
const scope = {
  card_type_key: "Hardware",
  card_subtype_key: null,
  candidates: [
    { mapping_id: "device", element_type: "Device" },
    { mapping_id: "node", element_type: "Node" },
  ],
  default_mapping_id: "device",
};

describe("LdvMappingDefaultEditor", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    invalidateArchimateEnabled(true);
    invalidateArchimateLdvScopes();
    vi.mocked(api.get).mockResolvedValue([scope]);
  });
  it("wraps the default save action rather than extending the preference row", async () => {
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await screen.findByLabelText("Default ArchiMate shape");
    expect(screen.getByRole("button", { name: "Save default" }).parentElement).toHaveStyle({ flexWrap: "wrap" });
  });

  it("sets another candidate atomically without deleting mappings", async () => {
    const user = userEvent.setup();
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "node" });
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("/metamodel/archimate-ldv/default?archimate_version=3.2", {
        card_type_key: "Hardware",
        card_subtype_key: null,
        mapping_id: "node",
        expected_mapping_id: "device",
      }),
    );
  });
  it("clears the all-subtypes preference", async () => {
    const user = userEvent.setup();
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: null });
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "No default" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith(
        "/metamodel/archimate-ldv/default?archimate_version=3.2",
        expect.objectContaining({ mapping_id: null, expected_mapping_id: "device" }),
      ),
    );
  });
  it("shows the concurrent administrator's latest choice before a retry", async () => {
    const user = userEvent.setup();
    vi.mocked(api.put).mockRejectedValueOnce(
      new ApiError("stale", 409, { ...scope, default_mapping_id: "node" }),
    );
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "No default" }));
    vi.mocked(api.get).mockResolvedValue([{ ...scope, default_mapping_id: "node" }]);
    await user.click(screen.getByRole("button", { name: "Save default" }));
    expect(await screen.findByRole("alert")).toHaveClass("MuiAlert-standardWarning");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Another administrator changed this default",
    );
    expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("No default");
    expect(screen.getByRole("button", { name: "Save default" })).toBeEnabled();
    await user.click(screen.getByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Device" }));
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "device" });
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenLastCalledWith(
        "/metamodel/archimate-ldv/default?archimate_version=3.2",
        expect.objectContaining({ mapping_id: "device", expected_mapping_id: "node" }),
      ),
    );
  });
  it("offers retry when the mapping read fails", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("offline"));
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await userEvent.click(await screen.findByRole("button", { name: "Retry" }));
    expect(await screen.findByLabelText("Default ArchiMate shape")).toHaveTextContent("Device");
  });
  it("shows and clears an ineligible default without offering its hidden identity", async () => {
    vi.mocked(api.get).mockResolvedValue([{ ...scope, default_mapping_id: "hidden" }]);
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: null });
    const user = userEvent.setup();
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    const picker = await screen.findByLabelText("Default ArchiMate shape");
    expect(picker).toHaveTextContent("Unavailable default");
    await user.click(picker);
    await user.click(screen.getByRole("option", { name: "No default" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith(
        "/metamodel/archimate-ldv/default?archimate_version=3.2",
        expect.objectContaining({ mapping_id: null, expected_mapping_id: "hidden" }),
      ),
    );
  });
  it("uses refreshed scopes after its own successful save", async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce([scope])
      .mockResolvedValue([{ ...scope, default_mapping_id: "node" }]);
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "node" });
    const user = userEvent.setup();
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Node"),
    );
    vi.mocked(api.get).mockResolvedValue([scope]);
    act(() => invalidateArchimateLdvScopes());
    await waitFor(() =>
      expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Device"),
    );
  });
  it("shows loading until the matching scope arrives, then removes the spinner", async () => {
    let finish!: (value: (typeof scope)[]) => void;
    vi.mocked(api.get).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.queryByLabelText("Default ArchiMate shape")).toBeNull();
    await act(async () => finish([scope]));
    expect(await screen.findByLabelText("Default ArchiMate shape")).toHaveTextContent("Device");
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  it("matches both card type and subtype, renders registry names and saves an initially unset default", async () => {
    const subtypeScope = { ...scope, card_subtype_key: "server", default_mapping_id: null };
    const allScopes = [
      { ...scope, card_type_key: "Other", card_subtype_key: "server" },
      scope,
      subtypeScope,
    ];
    vi.mocked(api.get).mockResolvedValue(allScopes);
    const objects = [
      { key: "Device", name: "Server appliance" },
      { key: "Node", name: "Server instance" },
    ] as EnterpriseObject[];
    const user = userEvent.setup();
    render(
      <LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey="server" objects={objects} />,
    );
    const picker = await screen.findByLabelText("Default ArchiMate shape");
    expect(picker).not.toHaveTextContent("Device");
    expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
    await user.click(picker);
    expect(screen.queryByRole("option", { name: "Unavailable default" })).toBeNull();
    await user.click(screen.getByRole("option", { name: "Server instance" }));
    vi.mocked(api.put).mockResolvedValue({ ...subtypeScope, default_mapping_id: "node" });
    vi.mocked(api.get).mockResolvedValue(
      allScopes.map((item) =>
        item === subtypeScope ? { ...item, default_mapping_id: "node" } : item,
      ),
    );
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("/metamodel/archimate-ldv/default?archimate_version=3.2", {
        card_type_key: "Hardware",
        card_subtype_key: "server",
        mapping_id: "node",
        expected_mapping_id: null,
      }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Server instance"),
    );
    expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
  });

  it.each([
    ["ordinary failure", new Error("offline")],
    [
      "non-conflict API error",
      new ApiError("failed", 500, { ...scope, default_mapping_id: "node" }),
    ],
    ["null detail", new ApiError("failed", 409, null)],
    ["text detail", new ApiError("failed", 409, "conflict")],
    ["non-scope detail", new ApiError("failed", 409, { message: "conflict" })],
  ])("retains the selection and permits a retry after %s", async (_name, failure) => {
    vi.mocked(api.put).mockRejectedValueOnce(failure);
    const user = userEvent.setup();
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The ArchiMate default could not be saved. Try again.");
    expect(alert).toHaveClass("MuiAlert-standardError");
    expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Node");
    await waitFor(() => expect(screen.getByRole("button", { name: "Save default" })).toBeEnabled());
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "node" });
    vi.mocked(api.get).mockResolvedValue([{ ...scope, default_mapping_id: "node" }]);
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled(),
    );
  });

  it("disables selection and duplicate saves while the request is pending", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.put).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const user = userEvent.setup();
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    expect(screen.queryByRole("option", { name: "Unavailable default" })).toBeNull();
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
    expect(screen.getByRole("combobox")).toHaveAttribute("aria-disabled", "true");
    vi.mocked(api.get).mockResolvedValue([{ ...scope, default_mapping_id: "node" }]);
    await act(async () => finish({ ...scope, default_mapping_id: "node" }));
    expect(await screen.findByRole("combobox")).not.toHaveAttribute("aria-disabled", "true");
  });
  it("clears a version rejection when the edited scope changes", async () => {
    vi.mocked(api.put).mockRejectedValueOnce(new ApiError("unavailable", 422, "archimate_version_unavailable"));
    const view = render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await userEvent.click(await screen.findByLabelText("Default ArchiMate shape"));
    await userEvent.click(screen.getByRole("option", { name: "Node" }));
    await userEvent.click(screen.getByRole("button", { name: "Save default" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This ArchiMate version is not available");
    view.rerender(<LdvMappingDefaultEditor cardTypeKey="Other" cardSubtypeKey={null} objects={[]} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

});
