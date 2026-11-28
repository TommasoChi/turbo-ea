import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { StrictMode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import OrganizationVisibilityConesControl from "./OrganizationVisibilityConesControl";

const apiMock = vi.hoisted(() => ({ get: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/client", () => ({
  api: apiMock,
  isAbortError: (error: unknown) => error instanceof DOMException && error.name === "AbortError",
}));

const endpoint = "/settings/organization-visibility-cones";
const firstPage = `${endpoint}?offset=0&limit=25`;
const empty = { enabled: false, roots: [], total: 0 };

beforeEach(() => {
  vi.resetAllMocks();
  apiMock.get.mockResolvedValue(empty);
});

describe("OrganizationVisibilityConesControl", () => {
  it("reconciles a lost workspace-write response across remount without showing a known false state", async () => {
    let loseResponse!: () => void;
    let finishReconciliation!: (value: typeof empty) => void;
    apiMock.patch.mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          loseResponse = () => reject(new TypeError("Response lost"));
        }),
    );
    const original = render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Enable visibility cones",
      }),
    );
    original.unmount();
    render(<OrganizationVisibilityConesControl />);
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    apiMock.get.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishReconciliation = resolve;
        }),
    );
    await act(async () => loseResponse());
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(3));
    expect(
      screen.queryByRole("checkbox", { name: "Enable visibility cones" }),
    ).not.toBeInTheDocument();
    await act(async () => finishReconciliation({ ...empty, enabled: true }));
    const reconciled = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(reconciled).toBeEnabled());
    expect(reconciled).toBeChecked();
    expect(apiMock.patch).toHaveBeenCalledOnce();
  });

  it("keeps a lost-write state unknown after failed reconciliation until Retry succeeds", async () => {
    apiMock.patch.mockImplementationOnce(async () => {
      apiMock.get.mockRejectedValue(new Error("Reconciliation unavailable"));
      throw new TypeError("Response lost");
    });
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: "Enable visibility cones",
      }),
    );
    await within(dialog).findByText("Response lost");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    const retry = await screen.findByRole("button", { name: "Retry" });
    expect(
      screen.queryByRole("checkbox", { name: "Enable visibility cones" }),
    ).not.toBeInTheDocument();
    expect(apiMock.patch).toHaveBeenCalledOnce();
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    fireEvent.click(retry);
    const reconciled = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(reconciled).toBeEnabled());
    expect(reconciled).toBeChecked();
  });
  it("blocks a remounted panel's switch until the previous workspace write settles", async () => {
    let finishSave!: () => void;
    apiMock.patch.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishSave = () => resolve({ enabled: true });
        }),
    );
    const original = render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Enable visibility cones",
      }),
    );
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledOnce());
    original.unmount();
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    render(<OrganizationVisibilityConesControl />);
    const reopened = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(reopened).toBeChecked());
    expect(reopened).toBeDisabled();
    fireEvent.click(reopened);
    expect(apiMock.patch).toHaveBeenCalledOnce();
    await act(async () => finishSave());
    await waitFor(() => expect(reopened).toBeEnabled());
    apiMock.patch.mockResolvedValue({ enabled: false });
    apiMock.get.mockResolvedValue(empty);
    fireEvent.click(reopened);
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(2));
    expect(apiMock.patch).toHaveBeenLastCalledWith(endpoint, { enabled: false });
    await waitFor(() => expect(reopened).not.toBeChecked());
  });
  it.each([true, false])(
    "retains PATCH-confirmed enabled=%s if its refresh fails",
    async (enabled) => {
      apiMock.get.mockResolvedValue({ ...empty, enabled: !enabled });
      apiMock.patch.mockImplementation(async () => {
        apiMock.get.mockRejectedValue(new Error("Refresh unavailable"));
        return { enabled };
      });
      render(<OrganizationVisibilityConesControl />);
      const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
      await waitFor(() => expect(toggle).toBeEnabled());
      fireEvent.click(toggle);
      if (enabled) {
        fireEvent.click(
          within(await screen.findByRole("dialog")).getByRole("button", {
            name: "Enable visibility cones",
          }),
        );
      }
      await screen.findByText("Refresh unavailable");
      expect(toggle).toHaveProperty("checked", enabled);
    },
  );

  it("does not offer the previous page's roots after the next page fails", async () => {
    apiMock.get.mockResolvedValueOnce({
      ...empty,
      enabled: true,
      roots: [{ id: "root", name: "Previous root" }],
      total: 26,
    });
    apiMock.get.mockRejectedValueOnce(new Error("Page unavailable"));
    render(<OrganizationVisibilityConesControl />);
    await screen.findByText("Previous root");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("Page unavailable");
    expect(
      screen.queryByRole("button", { name: "Confirm root Previous root (root)" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Enable visibility cones" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Previous page" })).toBeEnabled();
    expect(screen.getByText("Page 2 of 2")).toBeVisible();
  });
  it("requires explicit confirmation before enabling and shows the saved state", async () => {
    apiMock.patch.mockImplementation(async () => {
      apiMock.get.mockResolvedValue({ ...empty, enabled: true });
      return { enabled: true };
    });
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    const dialog = await screen.findByRole("dialog");
    expect(apiMock.patch).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Enable visibility cones" }));
    await waitFor(() =>
      expect(apiMock.patch).toHaveBeenCalledWith(endpoint, { enabled: true, reviewed: true }),
    );
    await waitFor(() => expect(toggle).toBeChecked());
  });

  it("cancels the confirmation without changing the switch", async () => {
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }),
    );
    expect(apiMock.patch).not.toHaveBeenCalled();
    expect(toggle).not.toBeChecked();
  });

  it("disables without asking for enable confirmation and reloads the saved value", async () => {
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    apiMock.patch.mockImplementation(async () => {
      apiMock.get.mockResolvedValue(empty);
      return { enabled: false };
    });
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith(endpoint, { enabled: false }));
    await waitFor(() => expect(toggle).not.toBeChecked());
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps a failed enable visible in the confirmation dialog for retry", async () => {
    apiMock.patch.mockRejectedValue(new Error("Enable refused"));
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Enable visibility cones" }));
    await within(dialog).findByText("Enable refused");
    expect(toggle).not.toBeChecked();
    await waitFor(() =>
      expect(within(dialog).getByRole("button", { name: "Enable visibility cones" })).toBeEnabled(),
    );
  });

  it("disables the saved setting and retains it after a failed mutation", async () => {
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    apiMock.patch.mockRejectedValue(new Error("Save refused"));
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    await screen.findByText("Save refused");
    expect(apiMock.patch).toHaveBeenCalledWith(endpoint, { enabled: false });
    expect(toggle).toBeChecked();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("confirms a root and returns to the last remaining page", async () => {
    const root = { id: "root-26", name: "Legacy root" };
    apiMock.get.mockImplementation(async (path: string) =>
      path === firstPage
        ? { ...empty, roots: [{ id: "root-1", name: "First root" }], total: 26 }
        : { ...empty, roots: [root], total: 26 },
    );
    apiMock.patch.mockImplementation(async () => {
      apiMock.get.mockImplementation(async (path: string) =>
        path === firstPage
          ? { ...empty, roots: [{ id: "root-1", name: "First root" }], total: 25 }
          : { ...empty, total: 25 },
      );
      return {};
    });
    render(<OrganizationVisibilityConesControl />);
    await screen.findByText("First root");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("Legacy root");
    fireEvent.click(screen.getByRole("button", { name: "Confirm root Legacy root (root-26)" }));
    await waitFor(() =>
      expect(apiMock.patch).toHaveBeenCalledWith("/cards/root-26", {
        confirm_organization_root: true,
      }),
    );
    await screen.findByText("First root");
    expect(screen.queryByText("Legacy root")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Previous page" })).not.toBeInTheDocument();
  });

  it("shows a root confirmation error and keeps the root available", async () => {
    apiMock.get.mockResolvedValue({
      ...empty,
      roots: [{ id: "root", name: "Legacy root" }],
      total: 1,
    });
    apiMock.patch.mockRejectedValue(new Error("Root changed"));
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Confirm root Legacy root (root)" }));
    await screen.findByText("Root changed");
    expect(screen.getByText("Legacy root")).toBeVisible();
  });

  it("identifies same-named roots by UUID and confirms the selected card", async () => {
    const firstId = "d06be1d7-a6d0-407e-9586-c32eb75f5fe1";
    const secondId = "989ab5d0-e0fb-45b7-92fb-1fd8ad827840";
    apiMock.get.mockResolvedValue({
      ...empty,
      roots: [
        { id: firstId, name: "Alpha" },
        { id: secondId, name: "Alpha" },
      ],
      total: 2,
    });
    apiMock.patch.mockResolvedValue({});
    render(<OrganizationVisibilityConesControl />);
    const second = await screen.findByRole("link", { name: secondId });
    expect(second).toHaveAttribute("href", `/cards/${secondId}`);
    expect(screen.getByRole("link", { name: firstId })).toHaveAttribute(
      "href",
      `/cards/${firstId}`,
    );
    fireEvent.click(screen.getByRole("button", { name: `Confirm root Alpha (${secondId})` }));
    await waitFor(() =>
      expect(apiMock.patch).toHaveBeenCalledWith(`/cards/${secondId}`, {
        confirm_organization_root: true,
      }),
    );
  });

  it("refreshes the remounted panel when an earlier instance's save completes", async () => {
    let finishSave!: () => void;
    apiMock.patch.mockImplementation(
      () =>
        new Promise<{ enabled: boolean }>((resolve) => {
          finishSave = () => resolve({ enabled: true });
        }),
    );
    const original = render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Enable visibility cones",
      }),
    );
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledOnce());
    original.unmount();
    render(<OrganizationVisibilityConesControl />);
    const reopened = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    expect(reopened).toBeDisabled();
    expect(reopened).not.toBeChecked();
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    await act(async () => finishSave());
    await waitFor(() => expect(reopened).toBeChecked());
  });

  it("keeps the confirmed enabled state while paging and after a page error", async () => {
    let failPage!: (error: Error) => void;
    apiMock.get.mockResolvedValueOnce({ ...empty, enabled: true, total: 26 });
    apiMock.get.mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          failPage = reject;
        }),
    );
    render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() => expect(toggle).toBeDisabled());
    expect(toggle).toBeChecked();
    await act(async () => failPage(new Error("Page unavailable")));
    await screen.findByText("Page unavailable");
    expect(toggle).toBeChecked();
    expect(toggle).toBeDisabled();
  });

  it("keeps the PATCH confirmation when a remounted panel's older GET resolves late", async () => {
    let finishSave!: () => void;
    let finishOldRead!: (value: typeof empty) => void;
    apiMock.patch.mockImplementation(
      () =>
        new Promise((resolve) => {
          finishSave = () => resolve({ enabled: true });
        }),
    );
    const original = render(<OrganizationVisibilityConesControl />);
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Enable visibility cones",
      }),
    );
    original.unmount();
    apiMock.get.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishOldRead = resolve;
        }),
    );
    render(<OrganizationVisibilityConesControl />);
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    apiMock.get.mockRejectedValue(new Error("Refresh unavailable"));
    await act(async () => finishSave());
    await screen.findByText("Refresh unavailable");
    const reopened = screen.getByRole("checkbox", { name: "Enable visibility cones" });
    expect(reopened).toBeChecked();
    await act(async () => finishOldRead(empty));
    expect(reopened).toBeChecked();
    expect(screen.getByText("Refresh unavailable")).toBeVisible();
  });

  it("ignores an older response that resolves after a newer response on the same instance", async () => {
    let resolveOld!: (value: typeof empty) => void;
    apiMock.get.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveOld = resolve;
        }),
    );
    apiMock.get.mockResolvedValue({ ...empty, enabled: true });
    render(
      <StrictMode>
        <OrganizationVisibilityConesControl />
      </StrictMode>,
    );
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    const toggle = await screen.findByRole("checkbox", { name: "Enable visibility cones" });
    await waitFor(() => expect(toggle).toBeChecked());
    await act(async () => resolveOld(empty));
    expect(toggle).toBeChecked();
  });

  it("shows load errors and allows a retry", async () => {
    apiMock.get.mockRejectedValueOnce(new Error("Settings unavailable"));
    render(<OrganizationVisibilityConesControl />);
    await screen.findByText("Settings unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() =>
      expect(screen.getByRole("checkbox", { name: "Enable visibility cones" })).toBeEnabled(),
    );
  });
});
