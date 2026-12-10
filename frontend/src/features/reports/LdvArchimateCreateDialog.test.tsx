import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ComponentProps } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import type { ArchimateLdvScope, RelationType, User } from "@/types";
import LdvArchimateCreateDialog from "./LdvArchimateCreateDialog";
import { captureLdvArchimateSnapshot } from "./ldvArchimateSnapshot";

vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { post: vi.fn() },
}));
const scopes: ArchimateLdvScope[] = [
  {
    card_type_key: "Application",
    card_subtype_key: null,
    default_mapping_id: null,
    candidates: [{ mapping_id: "m", element_type: "ApplicationComponent" }],
  },
];
const mappingState = vi.hoisted(() => ({
  scopes: null as ArchimateLdvScope[] | null,
  error: false,
  loading: false,
  retry: vi.fn(),
}));
const authState = vi.hoisted(() => ({ user: { id: "reader", permissions: {} } as User }));
vi.mock("@/hooks/useArchimateLdvScopes", () => ({
  useArchimateLdvScopes: () => ({ ...mappingState, scopes: mappingState.scopes ?? scopes }),
}));
vi.mock("@/hooks/AuthContext", () => ({ useAuthContext: () => ({ user: authState.user }) }));
const onClose = vi.fn();
const onRefresh = vi.fn();
const onCreated = vi.fn();
function show(overrides: Partial<ComponentProps<typeof LdvArchimateCreateDialog>> = {}) {
  const snapshot = captureLdvArchimateSnapshot(
    [{ id: "a", type: "ldvNode", position: { x: 1, y: 2 }, data: {} }],
    [],
    [{ id: "a", name: "My app", type: "Application" }],
    [],
    [],
    {
      host: "card",
      effective_date: "2026-12-10",
      preview_planned: false,
      persist_retired: false,
      timeline_span: null,
    },
  );
  return render(
    <MemoryRouter>
      <LdvArchimateCreateDialog
        snapshot={snapshot}
        viewpoints={[{ key: "all", name: "All", allowed_object_keys: ["ApplicationComponent"] }]}
        defaultName="Landscape"
        onClose={onClose}
        onRefresh={onRefresh}
        onCreated={onCreated}
        {...overrides}
      />
    </MemoryRouter>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  Object.assign(mappingState, { scopes: null, error: false, loading: false });
  authState.user = { id: "reader", permissions: {} } as User;
  vi.mocked(api.post).mockResolvedValue({ id: "created", kind: "archimate" });
});

it("reviews a blank-model snapshot and creates structured rows before opening the native editor", async () => {
  show();
  expect(await screen.findByLabelText("Shape for My app")).toHaveTextContent(
    "Application Component",
  );
  fireEvent.click(screen.getByRole("button", { name: "Create and open" }));
  await waitFor(() => expect(onCreated).toHaveBeenCalledWith("created"));
  expect(api.post).toHaveBeenCalledWith(
    "/archimate/dependency-view/diagrams",
    expect.objectContaining({
      name: "Landscape",
      viewpoint_key: "all",
      submission_uuid: expect.any(String),
      cards: [
        expect.objectContaining({
          id: "a",
          decision: "auto",
          element_type: "ApplicationComponent",
        }),
      ],
      relations: [],
    }),
  );
});

it("retries the identical submission after timeout and creates a new UUID after editing", async () => {
  vi.mocked(api.post).mockRejectedValue(new Error("timeout"));
  show();
  const confirm = await screen.findByRole("button", { name: "Create and open" });
  fireEvent.click(confirm);
  await screen.findByText("Creation failed. Retry uses the same submission.");
  const first = vi.mocked(api.post).mock.calls[0][1];
  fireEvent.click(confirm);
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(2));
  expect(vi.mocked(api.post).mock.calls[1][1]).toBe(first);
  await waitFor(() => expect(confirm).toBeEnabled());
  fireEvent.change(screen.getByLabelText("Diagram name"), { target: { value: "Edited" } });
  fireEvent.click(confirm);
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
  expect(vi.mocked(api.post).mock.calls[2][1]).toMatchObject({ name: "Edited" });
  expect(
    (vi.mocked(api.post).mock.calls[2][1] as { submission_uuid: string }).submission_uuid,
  ).not.toBe((first as { submission_uuid: string }).submission_uuid);
});

it.each([403, 404, 409])(
  "blocks stale or unavailable submissions until refreshed (%s)",
  async (status) => {
    vi.mocked(api.post).mockRejectedValue(new ApiError("private error", status, "review_stale"));
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Create and open" }));
    const refresh = await screen.findByRole("button", { name: "Refresh review" });
    expect(screen.queryByText("private error")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create and open" })).toBeDisabled();
    fireEvent.click(refresh);
    expect(onRefresh).toHaveBeenCalledOnce();
  },
);

it("cancels without submitting", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
  expect(onClose).toHaveBeenCalledOnce();
  expect(api.post).not.toHaveBeenCalled();
});

it("keeps creation disabled without an eligible card and offers authorized users Card Mapping", async () => {
  mappingState.scopes = [];
  authState.user.permissions = { "admin.metamodel": true };
  show();
  expect(await screen.findByText("Choose at least one eligible card shape.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Create and open" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Open Card Mapping" }));
  expect(onClose).toHaveBeenCalledOnce();
  expect(api.post).not.toHaveBeenCalled();
});

function parallelSnapshot() {
  const graph = [
    { id: "a", name: "A", type: "Application" },
    { id: "b", name: "B", type: "Application" },
  ];
  return captureLdvArchimateSnapshot(
    graph.map((card, i) => ({
      id: card.id,
      type: "ldvNode",
      position: { x: 300 * i, y: 0 },
      data: {},
    })),
    [],
    graph,
    [
      { id: "r1", source: "a", target: "b", type: "owns" },
      { id: "r2", source: "a", target: "b", type: "owns" },
    ],
    [{ key: "owns", label: "owns", translations: {} } as RelationType],
    {
      host: "card",
      effective_date: "2026-12-10",
      preview_planned: false,
      persist_retired: false,
      timeline_span: null,
    },
  );
}

it("lists each incident relation once before excluding a card, covers those lines and forbids excluding every card", async () => {
  show({ snapshot: parallelSnapshot() });
  await screen.findByLabelText("Shape for A");
  expect(screen.getAllByRole("checkbox", { name: /owns$/ })).toHaveLength(2);
  fireEvent.mouseDown(screen.getByLabelText("Shape for A"));
  fireEvent.click(await screen.findByRole("option", { name: "Exclude card" }));
  const confirmation = await screen.findByRole("dialog", { name: "Exclude card" });
  expect(within(confirmation).getAllByText("A → B · owns")).toHaveLength(2);
  fireEvent.click(within(confirmation).getByRole("button", { name: "Exclude card" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog", { name: "Exclude card" })).not.toBeInTheDocument(),
  );
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Create and open" })).toBeEnabled();
  fireEvent.mouseDown(screen.getByLabelText("Shape for B"));
  fireEvent.click(await screen.findByRole("option", { name: "Exclude card" }));
  const second = await screen.findByRole("dialog", { name: "Exclude card" });
  fireEvent.click(within(second).getByRole("button", { name: "Exclude card" }));
  await screen.findByText("Choose at least one eligible card shape.");
  expect(await screen.findByRole("button", { name: "Create and open" })).toBeDisabled();
});

it("invalidates previous relation acknowledgements when the viewpoint changes", async () => {
  show({
    snapshot: parallelSnapshot(),
    viewpoints: [
      { key: "one", name: "One", allowed_object_keys: ["ApplicationComponent"] },
      { key: "two", name: "Two", allowed_object_keys: ["ApplicationComponent"] },
    ],
  });
  const boxes = await screen.findAllByRole("checkbox");
  boxes.forEach((box) => fireEvent.click(box));
  expect(screen.getByRole("button", { name: "Create and open" })).toBeEnabled();
  fireEvent.mouseDown(screen.getByLabelText("Viewpoint"));
  fireEvent.click(await screen.findByRole("option", { name: "Two" }));
  expect(screen.getByRole("button", { name: "Create and open" })).toBeDisabled();
  screen.getAllByRole("checkbox").forEach((box) => expect(box).not.toBeChecked());
});

it("drops a late successful response after the review is unmounted", async () => {
  let finish!: (value: { id: string }) => void;
  vi.mocked(api.post).mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const rendered = show();
  fireEvent.click(await screen.findByRole("button", { name: "Create and open" }));
  expect(api.post).toHaveBeenCalledOnce();
  rendered.unmount();
  await act(async () => finish({ id: "late" }));
  expect(onCreated).not.toHaveBeenCalled();
});
