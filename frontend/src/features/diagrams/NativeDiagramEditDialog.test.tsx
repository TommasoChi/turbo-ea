import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import { renderWithProviders } from "@/test/render";
import NativeDiagramEditDialog from "./NativeDiagramEditDialog";

vi.mock("@/api/client", async () => ({
  ...(await vi.importActual("@/api/client")),
  api: { get: vi.fn(), patch: vi.fn() },
}));
const full = {
  id: "d1",
  kind: "archimate",
  native_access: "full",
  native_can_write: true,
  content_digest: "revision-one",
  name: "Current title",
  description: "Current description",
  data: { xml: "stored" },
  card_ids: ["derived"],
};
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.get).mockResolvedValue(full);
  vi.mocked(api.patch).mockResolvedValue(full);
});
describe("native gallery editing", () => {
  it("persists an empty description when clearing and reopening the gallery editor", async () => {
    let stored = { ...full };
    vi.mocked(api.get).mockImplementation(async () => stored);
    vi.mocked(api.patch).mockImplementation(async (_path, body) => {
      const description = (body as { description: string | null }).description;
      if (description !== null) stored = { ...stored, description };
      return stored;
    });
    const saved = vi.fn();
    const dialog = <NativeDiagramEditDialog diagramId="d1" onClose={vi.fn()} onSaved={saved} onInvalidate={vi.fn()} />;
    const view = renderWithProviders(dialog, { theme: true });
    await userEvent.clear(await screen.findByRole("textbox", { name: "Description" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api.patch).toHaveBeenLastCalledWith("/diagrams/d1", expect.objectContaining({ description: "" }));
    view.unmount();
    renderWithProviders(dialog, { theme: true });
    expect(await screen.findByRole("textbox", { name: "Description" })).toHaveValue("");
  });

  it("keeps conflict locked when the explicit reconciliation read fails", async () => {
    vi.mocked(api.patch).mockRejectedValueOnce(new ApiError("diagram_changed", 409, null));
    renderWithProviders(<NativeDiagramEditDialog diagramId="d1" onClose={vi.fn()} onSaved={vi.fn()} onInvalidate={vi.fn()} />, { theme: true });
    await screen.findByDisplayValue("Current title");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Review current revision" });
    vi.mocked(api.get).mockRejectedValueOnce(new Error("offline"));
    await userEvent.click(screen.getByRole("button", { name: "Review current revision" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeDisabled());
    expect(await screen.findByRole("button", { name: "Review current revision" })).toBeEnabled();
    expect(api.patch).toHaveBeenCalledTimes(1);
  });
  it("loads full detail and capability, binds metadata to its revision, and derives links on the server", async () => {
    const saved = vi.fn();
    renderWithProviders(
      <NativeDiagramEditDialog
        diagramId="d1"
        onClose={vi.fn()}
        onSaved={saved}
        onInvalidate={vi.fn()}
      />,
      { theme: true },
    );
    const name = await screen.findByDisplayValue("Current title");
    expect(screen.queryByRole("combobox")).toBeNull();
    fireEvent.change(name, { target: { value: "Draft" } });
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api.patch).toHaveBeenCalledWith("/diagrams/d1", {
      name: "Draft",
      description: "Current description",
      expected_digest: "revision-one",
    });
  });
  it("retains the draft on 409 and requires an explicit fresh review before retry", async () => {
    vi.mocked(api.patch).mockRejectedValueOnce(new ApiError("diagram_changed", 409, null));
    renderWithProviders(
      <NativeDiagramEditDialog
        diagramId="d1"
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onInvalidate={vi.fn()}
      />,
      { theme: true },
    );
    fireEvent.change(await screen.findByDisplayValue("Current title"), {
      target: { value: "Keep my draft" },
    });
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByDisplayValue("Keep my draft")).toBeVisible();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(api.patch).toHaveBeenCalledTimes(1);
    vi.mocked(api.get).mockResolvedValue({
      ...full,
      content_digest: "revision-two",
      name: "Server title",
    });
    await userEvent.click(screen.getByRole("button", { name: "Review current revision" }));
    expect(await screen.findByText("Server title")).toBeVisible();
    expect(screen.getByDisplayValue("Keep my draft")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(api.patch).toHaveBeenLastCalledWith(
      "/diagrams/d1",
      expect.objectContaining({ expected_digest: "revision-two", name: "Keep my draft" }),
    );
  });
  it.each(["filtered", "readonly", 403, 404])("closes and invalidates on %s", async (denial) => {
    if (typeof denial === "number")
      vi.mocked(api.get).mockRejectedValue(new ApiError("denied", denial, null));
    else
      vi.mocked(api.get).mockResolvedValue({
        ...full,
        native_access: denial === "filtered" ? "filtered" : "full",
        native_can_write: false,
      });
    const close = vi.fn(),
      invalidate = vi.fn();
    await act(async () => {
      renderWithProviders(
        <NativeDiagramEditDialog
          diagramId="d1"
          onClose={close}
          onSaved={vi.fn()}
          onInvalidate={invalidate}
        />,
        { theme: true },
      );
    });
    await waitFor(() => expect(close).toHaveBeenCalled());
    expect(invalidate).toHaveBeenCalled();
    expect(api.patch).not.toHaveBeenCalled();
  });
});
