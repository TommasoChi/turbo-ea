import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { invalidateArchimateShapeData } from "@/api/enterpriseObjects";
import { invalidateArchimateEnabled } from "@/hooks/useArchimateEnabled";
import type { CardType, EnterpriseObject, User } from "@/types";
import ArchitectureStudioTab from "./ArchitectureStudioTab";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));
vi.mock("@/hooks/AuthContext", () => ({ useAuthContext: vi.fn(), useOptionalAuthUser: vi.fn() }));

import { api } from "@/api/client";
import { useAuthContext, useOptionalAuthUser } from "@/hooks/AuthContext";

describe("ArchitectureStudioTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    invalidateArchimateShapeData();
    invalidateArchimateEnabled(true);
    vi.mocked(api.get).mockResolvedValue([]);
    const user = { id: "u1", permissions: { "*": true } } as unknown as User;
    vi.mocked(useAuthContext).mockReturnValue({ user, refreshUser: vi.fn() });
    vi.mocked(useOptionalAuthUser).mockReturnValue(user);
  });

  it("renders Card Mapping directly, with no Relations Mapping sub-tab", async () => {
    render(<ArchitectureStudioTab types={[]} />);

    expect(await screen.findByRole("button", { name: /New Architecture Object/ })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Relations Mapping/ })).not.toBeInTheDocument();
  });

  it("switches to the Viewpoint Catalog sub-tab on click", async () => {
    const user = userEvent.setup();
    render(<ArchitectureStudioTab types={[]} />);
    await screen.findByRole("button", { name: /New Architecture Object/ });

    await user.click(screen.getByRole("tab", { name: /Viewpoint Catalog/ }));

    expect(screen.getByRole("tab", { name: /Viewpoint Catalog/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });
  it("keeps the profile across Studio tabs but not after exit", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<ArchitectureStudioTab types={[]} />);
    await screen.findByRole("button", { name: /New Architecture Object/ });
    const count = vi.mocked(api.get).mock.calls.length;
    await user.click(screen.getByRole("button", { name: /4.0/ }));
    expect(api.get).toHaveBeenCalledTimes(count);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /New Architecture Object/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /Viewpoint Catalog/ }));
    expect(screen.getByRole("button", { name: /4.0/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(api.get).toHaveBeenCalledTimes(count);
    unmount();
    render(<ArchitectureStudioTab types={[]} />);
    expect(screen.getByRole("button", { name: /3.2/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps a dirty default while another row reports clean and guards both Studio targets", async () => {
    const user = userEvent.setup();
    const objects = ["Node", "Device"].map((key) => ({ key, name: key, icon: "category", layer: "technology", card_mappings: [{ id: key, card_type_key: "Hardware", card_subtype_key: null }] })) as EnterpriseObject[];
    vi.mocked(api.get).mockImplementation((path) => Promise.resolve(path.includes("enterprise-objects") ? objects : path.includes("archimate-ldv") ? [{ card_type_key: "Hardware", card_subtype_key: null, default_mapping_id: "Node", candidates: [{ mapping_id: "Node", element_type: "Node" }, { mapping_id: "Device", element_type: "Device" }] }] : []));
    render(<ArchitectureStudioTab types={[{ key: "Hardware", label: "Hardware" } as CardType]} />);
    const expand = await screen.findAllByRole("button", { name: /Edit card mappings/i });
    await user.click(expand[0]);
    await user.click(screen.getByRole("button", { name: "Default shape" }));
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Device" }));
    await user.click(expand[1]);
    await user.click(screen.getAllByRole("button", { name: "Default shape" }).find((button) => !button.hasAttribute("disabled"))!);
    await user.click(screen.getByRole("tab", { name: /Viewpoint Catalog/ }));
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    await screen.findByRole("tab", { name: /Card Mapping/ });
    expect(screen.getByRole("tab", { name: /Card Mapping/ })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("button", { name: "4.0" }));
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    await user.click(await screen.findByRole("tab", { name: /Viewpoint Catalog/ }));
    await user.click(screen.getByRole("button", { name: "Discard and switch" }));
    expect(await screen.findByRole("button", { name: /New Viewpoint/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3.2" })).toHaveAttribute("aria-pressed", "true");
  });

  it("focuses the active 4.0 control after keyboard discard of a dirty mapping", async () => {
    const user = userEvent.setup();
    const objects = ["Node", "Device"].map((key) => ({ key, name: key, icon: "category", layer: "technology", card_mappings: [{ id: key, card_type_key: "Hardware", card_subtype_key: null }] })) as EnterpriseObject[];
    vi.mocked(api.get).mockImplementation((path) => Promise.resolve(path.includes("enterprise-objects") ? objects : path.includes("archimate-ldv") ? [{ card_type_key: "Hardware", card_subtype_key: null, default_mapping_id: "Node", candidates: [{ mapping_id: "Node", element_type: "Node" }, { mapping_id: "Device", element_type: "Device" }] }] : []));
    render(<ArchitectureStudioTab types={[{ key: "Hardware", label: "Hardware" } as CardType]} />);
    await user.click((await screen.findAllByRole("button", { name: /Edit card mappings/i }))[0]);
    await user.click(screen.getByRole("button", { name: "Default shape" }));
    await user.click(await screen.findByLabelText("Default ArchiMate shape"));
    await user.click(screen.getByRole("option", { name: "Device" }));
    act(() => screen.getByRole("button", { name: "4.0" }).focus());
    await user.keyboard("{Enter}");
    expect(screen.getByRole("button", { name: "Keep editing" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Discard and switch" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.getByRole("button", { name: "4.0" })).toHaveFocus());
    expect(screen.getByRole("button", { name: "4.0" })).toHaveAttribute("aria-pressed", "true");
  });

  it("discards a late registry response after returning from preview", async () => {
    const user = userEvent.setup();
    let finishA!: (value: EnterpriseObject[]) => void;
    let finishB!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get).mockReturnValueOnce(new Promise((resolve) => { finishA = resolve; }))
      .mockReturnValueOnce(new Promise((resolve) => { finishB = resolve; }));
    render(<ArchitectureStudioTab types={[]} />);
    await user.click(screen.getByRole("button", { name: "4.0" }));
    await user.click(screen.getByRole("button", { name: "3.2" }));
    const row = (key: string) => [{ key, name: key, layer: "technology", icon: "category", card_mappings: [] }] as EnterpriseObject[];
    await act(async () => finishB(row("Fresh")));
    expect(await screen.findByText("Fresh")).toBeInTheDocument();
    await act(async () => finishA(row("Old")));
    expect(screen.queryByText("Old")).not.toBeInTheDocument();
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("allows a tab change before an inactive catalogue read completes", async () => {
    const user = userEvent.setup();
    let finish!: (value: EnterpriseObject[]) => void;
    vi.mocked(api.get).mockReturnValueOnce(new Promise((resolve) => { finish = resolve; })).mockResolvedValue([]);
    render(<ArchitectureStudioTab types={[]} />);
    await user.click(screen.getByRole("tab", { name: /Viewpoint Catalog/ }));
    expect(await screen.findByRole("button", { name: /New Viewpoint/ })).toBeInTheDocument();
    await act(async () => finish([]));
    await waitFor(() => expect(screen.queryByRole("button", { name: /New Architecture Object/ })).not.toBeInTheDocument());
  });

});
