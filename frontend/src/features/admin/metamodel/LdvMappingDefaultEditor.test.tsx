import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import { invalidateArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import LdvMappingDefaultEditor from "./LdvMappingDefaultEditor";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn(), put: vi.fn() },
}));
vi.mock("@/hooks/AuthContext", () => ({ useAuthContext: () => ({ user: { id: "admin" } }) }));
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
    invalidateArchimateLdvScopes();
    vi.mocked(api.get).mockResolvedValue([scope]);
  });
  it("sets another candidate atomically without deleting mappings", async () => {
    const user = userEvent.setup();
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "node" });
    render(<LdvMappingDefaultEditor cardTypeKey="Hardware" cardSubtypeKey={null} objects={[]} />);
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Node" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("/metamodel/archimate-ldv/default", {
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
        "/metamodel/archimate-ldv/default",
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
    await user.click(screen.getByRole("button", { name: "Save default" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Another administrator changed this default",
    );
    expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Node");
    expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
    await user.click(screen.getByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Device" }));
    vi.mocked(api.put).mockResolvedValue({ ...scope, default_mapping_id: "device" });
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() =>
      expect(api.put).toHaveBeenLastCalledWith(
        "/metamodel/archimate-ldv/default",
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
        "/metamodel/archimate-ldv/default",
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
});
