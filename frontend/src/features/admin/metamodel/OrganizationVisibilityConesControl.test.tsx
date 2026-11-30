import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { StrictMode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import OrganizationVisibilityConesControl from "./OrganizationVisibilityConesControl";

const apiMock = vi.hoisted(() => ({ get: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/client", () => ({
  api: apiMock,
  isAbortError: (error: unknown) => error instanceof DOMException && error.name === "AbortError",
}));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({ getType: () => undefined }),
}));

const endpoint = "/settings/organization-visibility-cones";
const firstPage = `${endpoint}?offset=0&limit=25&include_confirmed=true`;
const empty = { enabled: false, roots: [], total: 0 };

beforeEach(() => {
  vi.resetAllMocks();
  apiMock.get.mockResolvedValue(empty);
});

describe("OrganizationVisibilityConesControl", () => {
  it("offers revoke and change actions only for confirmed roots", async () => {
    apiMock.get.mockResolvedValue({
      ...empty,
      roots: [
        { id: "confirmed-root", name: "Head office", confirmed: true },
        { id: "pending-root", name: "Other company", confirmed: false },
      ],
      total: 2,
    });
    render(<OrganizationVisibilityConesControl />);
    expect(
      await screen.findByRole("button", {
        name: "Revoke confirmation for Head office (confirmed-root)",
      }),
    ).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Change root Head office (confirmed-root)" }),
    ).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Confirm root Other company (pending-root)" }),
    ).toBeEnabled();
    expect(apiMock.get).toHaveBeenCalledWith(
      firstPage,
      expect.anything(),
    );
    expect(
      screen.queryByRole("button", { name: "Confirm root Head office (confirmed-root)" }),
    ).not.toBeInTheDocument();
  });

  it("revokes a root only after confirmation and accepts an empty 204 response", async () => {
    const root = { id: "confirmed-root", name: "Head office", confirmed: true };
    apiMock.get.mockResolvedValue({ ...empty, enabled: true, roots: [root], total: 1 });
    apiMock.patch.mockImplementation(async () => {
      apiMock.get.mockResolvedValue({
        ...empty,
        enabled: true,
        roots: [{ ...root, confirmed: false }],
        total: 1,
      });
      return undefined;
    });
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: "Revoke confirmation for Head office (confirmed-root)",
      }),
    );
    let dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Head office \(confirmed-root\)/)).toBeVisible();
    expect(apiMock.patch).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.click(
      screen.getByRole("button", {
        name: "Revoke confirmation for Head office (confirmed-root)",
      }),
    );
    dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Revoke confirmation" }));
    await waitFor(() =>
      expect(apiMock.patch).toHaveBeenCalledWith(`${endpoint}/roots/confirmed-root`, {
        confirmed: false,
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(
      await screen.findByRole("button", { name: "Confirm root Head office (confirmed-root)" }),
    ).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: "Enable visibility cones" })).toBeChecked();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps a root change disabled until another root is selected", async () => {
    apiMock.get.mockResolvedValue({
      ...empty,
      roots: [{ id: "confirmed-root", name: "Head office", confirmed: true }],
      total: 1,
    });
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Change root Head office (confirmed-root)" }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "Change root" })).toBeDisabled();
    expect(within(dialog).getByRole("combobox", { name: "New root" })).toBeVisible();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(apiMock.patch).not.toHaveBeenCalled();
  });

  it("changes the selected same-named root atomically using the chosen UUID", async () => {
    const source = { id: "source", name: "Main", confirmed: true };
    const first = { id: "first-target", name: "Other", confirmed: false };
    const second = { id: "second-target", name: "Other", confirmed: false };
    apiMock.get.mockResolvedValue({ ...empty, roots: [source, first, second], total: 3 });
    apiMock.patch.mockResolvedValue(undefined);
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Change root Main (source)" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.focus(within(dialog).getByRole("combobox", { name: "New root" }));
    const selected = await screen.findByRole("option", { name: "Other (second-target)" });
    expect(screen.getByRole("option", { name: "Other (first-target)" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "Main (source)" })).not.toBeInTheDocument();
    fireEvent.click(selected);
    fireEvent.click(within(dialog).getByRole("button", { name: "Change root" }));
    await waitFor(() =>
      expect(apiMock.patch).toHaveBeenCalledWith(`${endpoint}/roots/source`, {
        confirmed: false,
        replacement_root_id: "second-target",
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(apiMock.patch).toHaveBeenCalledOnce();
  });

  it("searches eligible roots on the server and pages beyond the first 25 candidates", async () => {
    const roots = Array.from({ length: 26 }, (_, index) => ({
      id: `root-${index}`,
      name: `Root ${String(index).padStart(2, "0")}`,
      confirmed: index === 0,
    }));
    apiMock.get.mockImplementation(async (path: string) => {
      const params = new URL(path, "http://localhost").searchParams;
      const matches = params.get("search") ? [roots[25]] : roots;
      const offset = Number(params.get("offset"));
      const limit = Number(params.get("limit"));
      return { ...empty, roots: matches.slice(offset, offset + limit), total: matches.length };
    });
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Change root Root 00 (root-0)" }));
    const dialog = await screen.findByRole("dialog");
    const input = within(dialog).getByRole("combobox", { name: "New root" });
    fireEvent.focus(input);
    const listbox = await screen.findByRole("listbox");
    fireEvent.scroll(listbox, { target: { scrollTop: 300 } });
    expect(await screen.findByRole("option", { name: "Root 25 (root-25)" })).toBeVisible();
    await waitFor(() =>
      expect(
        apiMock.get.mock.calls.some(([path]) => {
          const params = new URL(path, "http://localhost").searchParams;
          return params.get("offset") === "25" && params.get("limit") === "25";
        }),
      ).toBe(true),
    );
    fireEvent.change(input, { target: { value: "Root 25" } });
    await waitFor(() =>
      expect(
        apiMock.get.mock.calls.some(([path]) => {
          const params = new URL(path, "http://localhost").searchParams;
          return params.get("search") === "Root 25" && params.get("include_confirmed") === "true";
        }),
      ).toBe(true),
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  });

  it("blocks root actions across remount until a lost write has been reconciled", async () => {
    const root = { id: "root", name: "Main", confirmed: true };
    let loseResponse!: () => void;
    let finishReconciliation!: (value: object) => void;
    apiMock.get.mockResolvedValue({ ...empty, enabled: true, roots: [root], total: 1 });
    apiMock.patch.mockImplementationOnce(
      () => new Promise((_, reject) => {
        loseResponse = () => reject(new TypeError("Root response lost"));
      }),
    );
    const original = render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Revoke confirmation for Main (root)" }));
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Revoke confirmation" }),
    );
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledOnce());
    original.unmount();
    render(<OrganizationVisibilityConesControl />);
    const reopened = await screen.findByRole("button", { name: "Revoke confirmation for Main (root)" });
    expect(reopened).toBeDisabled();
    apiMock.get.mockImplementationOnce(
      () => new Promise((resolve) => { finishReconciliation = resolve; }),
    );
    await act(async () => loseResponse());
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(3));
    expect(reopened).toBeDisabled();
    await act(async () => finishReconciliation({
      ...empty,
      enabled: true,
      roots: [{ ...root, confirmed: false }],
      total: 1,
    }));
    expect(await screen.findByRole("button", { name: "Confirm root Main (root)" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Change root Main (root)" })).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Enable visibility cones" })).toBeChecked();
    expect(apiMock.patch).toHaveBeenCalledOnce();
  });

  it("retains an unchanged root and the dialog after a failed revocation refresh", async () => {
    const root = { id: "root", name: "Main", confirmed: true };
    apiMock.get.mockResolvedValue({ ...empty, roots: [root], total: 1 });
    apiMock.patch.mockRejectedValue(new Error("Root update refused"));
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Revoke confirmation for Main (root)" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Revoke confirmation" }));
    await within(dialog).findByText("Root update refused");
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect(within(dialog).getByRole("button", { name: "Revoke confirmation" })).toBeEnabled(),
    );
    expect(screen.queryByRole("button", { name: "Confirm root Main (root)" })).not.toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  });

  it("does not offer a replacement retry after a conflict reveals the old root was revoked", async () => {
    const root = { id: "root", name: "Main", confirmed: true };
    const target = { id: "target", name: "Other", confirmed: false };
    apiMock.get.mockResolvedValue({ ...empty, roots: [root, target], total: 2 });
    apiMock.patch.mockImplementation(async () => {
      apiMock.get.mockResolvedValue({
        ...empty,
        roots: [{ ...root, confirmed: false }, target],
        total: 2,
      });
      throw Object.assign(new Error("Root changed elsewhere"), { status: 409 });
    });
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Change root Main (root)" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.focus(within(dialog).getByRole("combobox", { name: "New root" }));
    fireEvent.click(await screen.findByRole("option", { name: "Other (target)" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Change root" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(await screen.findByRole("button", { name: "Confirm root Main (root)" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Confirm root Other (target)" })).toBeEnabled();
    expect(screen.getByText("Root changed elsewhere")).toBeVisible();
    expect(apiMock.patch).toHaveBeenCalledOnce();
  });

  it.each([400, 404])(
    "clears a rejected replacement after HTTP %s until another eligible root is selected",
    async (status) => {
      const source = { id: "source", name: "Main", confirmed: true };
      const rejected = { id: "rejected", name: "Moved company", confirmed: false };
      const eligible = { id: "eligible", name: "Other company", confirmed: false };
      let roots = [source, rejected, eligible];
      apiMock.get.mockImplementation(async () => ({ ...empty, roots, total: roots.length }));
      apiMock.patch.mockImplementationOnce(async () => {
        roots = [source, eligible];
        throw Object.assign(new Error("Replacement is no longer eligible"), { status });
      });
      apiMock.patch.mockImplementationOnce(async () => {
        roots = [{ ...source, confirmed: false }, { ...eligible, confirmed: true }];
        return undefined;
      });
      render(<OrganizationVisibilityConesControl />);
      fireEvent.click(await screen.findByRole("button", { name: "Change root Main (source)" }));
      const dialog = await screen.findByRole("dialog");
      const input = within(dialog).getByRole("combobox", { name: "New root" });
      fireEvent.focus(input);
      fireEvent.click(await screen.findByRole("option", { name: "Moved company (rejected)" }));
      const save = within(dialog).getByRole("button", { name: "Change root" });
      fireEvent.click(save);
      await within(dialog).findByText("Replacement is no longer eligible");
      await waitFor(() => expect(input).toBeEnabled());
      await waitFor(() => expect(input).toHaveValue(""));
      expect(save).toBeDisabled();
      expect(apiMock.patch).toHaveBeenCalledOnce();
      fireEvent.focus(input);
      fireEvent.click(await screen.findByRole("option", { name: "Other company (eligible)" }));
      expect(save).toBeEnabled();
      fireEvent.click(save);
      await waitFor(() =>
        expect(apiMock.patch).toHaveBeenLastCalledWith(`${endpoint}/roots/source`, {
          confirmed: false,
          replacement_root_id: "eligible",
        }),
      );
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    },
  );

  it("retains a replacement after HTTP 503 and permits retry after reconciliation", async () => {
    const source = { id: "source", name: "Main", confirmed: true };
    const target = { id: "target", name: "Other", confirmed: false };
    apiMock.get.mockResolvedValue({ ...empty, roots: [source, target], total: 2 });
    apiMock.patch.mockRejectedValueOnce(Object.assign(new Error("Temporarily unavailable"), { status: 503 }));
    apiMock.patch.mockResolvedValueOnce(undefined);
    render(<OrganizationVisibilityConesControl />);
    fireEvent.click(await screen.findByRole("button", { name: "Change root Main (source)" }));
    const dialog = await screen.findByRole("dialog");
    const input = within(dialog).getByRole("combobox", { name: "New root" });
    fireEvent.focus(input);
    fireEvent.click(await screen.findByRole("option", { name: "Other (target)" }));
    const save = within(dialog).getByRole("button", { name: "Change root" });
    fireEvent.click(save);
    await within(dialog).findByText("Temporarily unavailable");
    await waitFor(() => expect(save).toBeEnabled());
    expect(input).toHaveValue("Other (target)");
    fireEvent.click(save);
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(2));
    expect(apiMock.patch).toHaveBeenLastCalledWith(`${endpoint}/roots/source`, {
      confirmed: false,
      replacement_root_id: "target",
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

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
      expect(apiMock.patch).toHaveBeenCalledWith(`${endpoint}/roots/root-26`, {
        confirmed: true,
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
      expect(apiMock.patch).toHaveBeenCalledWith(`${endpoint}/roots/${secondId}`, {
        confirmed: true,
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
