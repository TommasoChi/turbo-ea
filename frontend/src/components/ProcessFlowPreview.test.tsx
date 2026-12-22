import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { api } from "@/api/client";
import ProcessFlowPreview from "./ProcessFlowPreview";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));
vi.mock("@/hooks/useAuth", () => ({ useAuth: () => ({ user: null }) }));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: () => ({ getType: () => null }) }));
vi.mock("@/features/bpm/useProcessTypeOptions", () => ({ useProcessTypeOptions: () => [] }));
vi.mock("@/features/bpm/ProcessNavigator", () => ({
  FlowPreviewDialog: ({ node }: { node: { name: string } }) => <div>{node.name}</div>,
}));

it("clears the previous preview when loading the next process fails", async () => {
  vi.mocked(api.get)
    .mockResolvedValueOnce({ id: "a", name: "First process" })
    .mockRejectedValueOnce(new Error("offline"));
  const preview = (id: string) => (
    <MemoryRouter>
      <ProcessFlowPreview open processId={id} onClose={vi.fn()} />
    </MemoryRouter>
  );
  const { rerender } = render(preview("a"));
  expect(await screen.findByText("First process")).toBeInTheDocument();
  rerender(preview("b"));
  await waitFor(() => expect(screen.queryByText("First process")).not.toBeInTheDocument());
  expect(api.get).toHaveBeenLastCalledWith("/cards/b");
});
