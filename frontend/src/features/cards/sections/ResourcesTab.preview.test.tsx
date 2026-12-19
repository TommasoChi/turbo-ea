import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { invalidateFileUploadsEnabled } from "@/hooks/useFileUploadsEnabled";
import { mockApi } from "@/test/apiMock";
import ResourcesTab from "./ResourcesTab";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

afterEach(() => {
  invalidateFileUploadsEnabled(true);
  mockApi.reset();
});

it.each([403, 404])(
  "test_preview_revoked: reopening after a %i never shows prior bytes",
  async (status) => {
    invalidateFileUploadsEnabled(false);
    const path = "/file-attachments/f1/download";
    mockApi.on("get", "/cards/c1/file-attachments", [
      {
        id: "f1",
        card_id: "c1",
        name: "notes.txt",
        mime_type: "text/plain",
        size: 12,
        created_at: "2026-02-01T10:00:00Z",
      },
    ]);
    mockApi.on("get", "/cards/c1/documents", []);
    mockApi.on("get", "/diagrams?card_id=c1&kind=all", []);
    mockApi.on("getRaw", path, { blob: async () => new Blob(["prior secret"]) });
    const { container } = render(
      <MemoryRouter>
        <ResourcesTab fsId="c1" canManageDocuments canManageDiagramLinks={false} />
      </MemoryRouter>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "notes.txt" }));
    expect(await screen.findByTestId("file-preview-text")).toHaveTextContent("prior secret");
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    const uploadEnabled = !!container.querySelector('input[type="file"]');
    expect(screen.queryByRole("button", { name: /replace file|upload file/i })).toBeNull();
    const initial = mockApi.callsOf("getRaw", path).length;
    expect(initial).toBe(1);
    mockApi.fail("getRaw", path, status, "unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(screen.queryByText("prior secret")).toBeNull();
    expect(await screen.findByRole("alert")).toHaveTextContent("The file could not be loaded.");
    const requestsOnReopen = mockApi.callsOf("getRaw", path).length - initial;
    const visiblePriorBytes = !!screen.queryByText("prior secret");
    expect([requestsOnReopen, visiblePriorBytes, uploadEnabled]).toEqual([1, false, false]);
    expect(mockApi.callsOf("getRaw").map((call) => call.path)).toEqual([path, path]);
  },
);
