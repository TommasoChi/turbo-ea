import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders, wrapWithProviders } from "@/test/render";
import type { ArchimateSyncChoice, ArchimateSyncOperation, ArchimateSyncPreviewResponse } from "@/types";
import ArchimateSyncPanel from "./ArchimateSyncPanel";
import { useArchimateSync } from "./useArchimateSync";
import { mockApi } from "@/test/apiMock";

vi.mock("@/api/client", () => import("@/test/apiMock").then(module => module.apiClientModule()));

const op = (action: ArchimateSyncOperation["action"], id: string): ArchimateSyncOperation => ({
  operation_id: id,
  subject_id: id,
  action,
  before: { name: "Billing" },
  proposed: { name: "Billing Cloud" },
  selected: false,
  blocked_reason: null,
  requires_choice: false,
  eligible_element_types: [],
  relation_candidates: [],
});
const response: ArchimateSyncPreviewResponse = {
  diagram_id: "d1",
  expected_digest: "digest",
  review_fingerprint: "review",
  operations: [op("refresh_name", "node1"), op("remap_element", "e1"), op("create_relation", "r1")],
  issues: [],
  summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 },
};

describe("native sync panel", () => {
  it("keeps attribute typing focused during delayed previews and confirms only the latest draft", async () => {
    mockApi.reset();
    sessionStorage.clear();
    const operation: ArchimateSyncOperation = { ...op("create_relation", "r1"), proposed: { relation_type_key: "uses" }, relation_candidates: [{ relation_type_key: "uses", label: "uses", source_id: "a", target_id: "c", source_name: "A", target_name: "C", relation_id: null, attributes: {}, attributes_schema: [{ key: "note", label: "Relation note", type: "text" }], meaning: { relationship_type: "Serving", source: "native-a", target: "native-c", access_type: null, is_directed: false } }] };
    const reviewed = { ...response, operations: [{ ...operation, selected: true }] };
    const pending: ((value: ArchimateSyncPreviewResponse) => void)[] = [];
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => {
      if (!(body as { choices: unknown[] }).choices.length) return reviewed;
      return new Promise<ArchimateSyncPreviewResponse>(resolve => { pending.push(resolve); });
    });
    function Editor() {
      const sync = useArchimateSync({ diagramId: "d1", identity: "actor", authorized: true, flush: async () => undefined, snapshot: () => ({ expected_digest: "digest", snapshot_xml: "saved", choices: [] }), applied: vi.fn(), revalidate: async () => undefined });
      return <><button onClick={() => void sync.open()}>Open review</button><ArchimateSyncPanel review={sync.review} choices={sync.choices} busy={["opening", "previewing", "submitting"].includes(sync.phase)} submitting={sync.phase === "submitting"} canConfirm={sync.canConfirm} uncertain={sync.phase === "uncertain"} error={sync.error} onChoose={next => void sync.choose(next)} onConfirm={() => void sync.confirm()} onCancel={sync.cancel} onRetry={() => void sync.retry()} /></>;
    }
    renderWithProviders(<Editor />, { theme: true });
    await userEvent.click(screen.getByRole("button", { name: "Open review" }));
    const input = await screen.findByRole("textbox", { name: "Relation note" });
    await userEvent.type(input, "Read");
    expect(input).toHaveValue("Read");
    expect(input).toHaveFocus();
    expect(input).toBeEnabled();
    expect(pending).toHaveLength(4);
    expect(screen.getByRole("button", { name: "Summary" })).toBeDisabled();
    await act(async () => { pending[0](reviewed); });
    expect(screen.getByRole("button", { name: "Summary" })).toBeDisabled();
    await act(async () => { pending[3]({ ...reviewed, review_fingerprint: "latest" }); });
    expect(screen.getByRole("button", { name: "Summary" })).toBeEnabled();
    const latest = mockApi.callsOf("post").filter(call => call.path.endsWith("/sync/preview")).at(-1);
    expect(latest?.body).toMatchObject({ choices: [{ attributes: { note: "Read" } }] });
  });

  it("edits required multiple-select, cost and percentage using the backend value types", async () => {
    const changed = vi.fn();
    const operation = { ...op("create_relation", "r1"), proposed: { relation_type_key: "uses" }, relation_candidates: [{ relation_type_key: "uses", label: "uses", source_id: "a", target_id: "c", source_name: "A", target_name: "C", relation_id: null, attributes: {}, attributes_schema: [{ key: "regions", label: "Regions", type: "multiple_select", required: true, options: [{ key: "west", label: "West" }] }, { key: "cost", label: "Annual cost", type: "cost", required: true }, { key: "share", label: "Share", type: "percentage", required: true }], meaning: { relationship_type: "Access", source: "native-a", target: "native-c", access_type: "Read", is_directed: false } }] };
    function Editor() {
      const [choices, setChoices] = useState<ArchimateSyncChoice[]>([{ subject_id: "r1", action: "create_relation", relation_type_key: "uses", attributes: { regions: [], cost: 5, share: 15 } }]);
      return <ArchimateSyncPanel review={{ ...response, operations: [operation] }} choices={choices} busy={false} canConfirm={false} uncertain={false} error={null} onChoose={next => { changed(next); setChoices(next); }} onConfirm={vi.fn()} onCancel={vi.fn()} onRetry={vi.fn()} />;
    }
    renderWithProviders(<Editor />, { theme: true });
    await userEvent.click(screen.getByRole("combobox", { name: /Regions/ }));
    await userEvent.click(await screen.findByRole("option", { name: "West" }));
    await userEvent.keyboard("{Escape}");
    fireEvent.change(screen.getByLabelText(/Annual cost/), { target: { value: "1250.75" } });
    fireEvent.change(screen.getByLabelText(/Share/), { target: { value: "12.5" } });
    expect(changed).toHaveBeenLastCalledWith([{ subject_id: "r1", action: "create_relation", relation_type_key: "uses", attributes: { regions: ["west"], cost: 1250.75, share: 12.5 } }]);
    fireEvent.change(screen.getByLabelText(/Annual cost/), { target: { value: "" } });
    expect(changed).toHaveBeenLastCalledWith([{ subject_id: "r1", action: "create_relation", relation_type_key: "uses", attributes: { regions: ["west"], share: 12.5 } }]);
  });
  it.each([false, true])("renders only the reviewed inventory direction (selected=%s)", selected => {
    const operation = { ...op("link_existing", "r1"), before: { relationship_type: "Association", source: "native-a", target: "native-b", access_type: null, is_directed: true }, proposed: { relationship_type: "Association", source: "native-a", target: "native-b", is_directed: false, relation_type_key: "rel_technical_key", source_id: "b", target_id: "a", attributes: { inherited: true } }, blocked_reason: "shared_object", relation_candidates: [{ relation_type_key: "rel_technical_key", label: "serves", source_id: "a", target_id: "b", source_name: "Billing", target_name: "Sales", relation_id: "existing", attributes: { inherited: true }, attributes_schema: [{ key: "inherited", label: "Inherited", type: "boolean" }], meaning: { relationship_type: "Association", source: "native-a", target: "native-b", is_directed: false, access_type: null } }] };
    renderWithProviders(<ArchimateSyncPanel subjectLabels={{ "native-a": "Local billing", "native-b": "Local sales" }} relationLabels={{ rel_technical_key: "Supports" }} review={{ ...response, operations: [operation] }} choices={selected ? [{ subject_id: "r1", action: "link_existing", relation_type_key: "rel_technical_key" }] : []} busy={false} canConfirm={false} uncertain={false} error={null} onChoose={vi.fn()} onConfirm={vi.fn()} onCancel={vi.fn()} onRetry={vi.fn()} />, { theme: true });
    expect(screen.getAllByText(/Local billing.*Local sales/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Directed Association:")[0].closest("p")).toHaveTextContent("Directed Association: Yes");
    expect(screen.getAllByText(/Sales.*Supports.*Billing/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Billing.*Supports.*Sales/)).toBeNull();
    expect(screen.getAllByText("Inherited:")[0].closest("p")).toHaveTextContent("Inherited: Yes");
    expect(screen.getByText(/another view/)).toBeVisible();
    expect(screen.queryByText("shared object")).toBeNull();
    expect(screen.queryByText("rel_technical_key")).toBeNull();
    expect(screen.queryByText('{"inherited":true}')).toBeNull();
  });
  it("allows a selected blocked row to be deselected", async () => {
    const choose = vi.fn();
    renderWithProviders(<ArchimateSyncPanel review={{ ...response, operations: [{ ...op("remap_relationship", "r1"), selected: true, blocked_reason: "shared_object" }] }} choices={[{ subject_id: "r1", action: "remap_relationship" }]} busy={false} canConfirm={false} uncertain={false} error={null} onChoose={choose} onConfirm={vi.fn()} onCancel={vi.fn()} onRetry={vi.fn()} />, { theme: true });
    await userEvent.click(screen.getByRole("checkbox", { name: "Update relationship mapping" }));
    expect(choose).toHaveBeenLastCalledWith([]);
  });
  it("keeps storage failure visible inside the open confirmation with an enabled retry", async () => {
    const props = { review: { ...response, operations: [{ ...op("refresh_name", "node1"), selected: true }] }, choices: [{ subject_id: "node1", action: "refresh_name" as const }], busy: false, canConfirm: true, uncertain: false, onChoose: vi.fn(), onConfirm: vi.fn(), onCancel: vi.fn(), onRetry: vi.fn() };
    const view = renderWithProviders(<ArchimateSyncPanel {...props} error={null} />, { theme: true });
    await userEvent.click(screen.getByRole("button", { name: "Summary" }));
    view.rerender(wrapWithProviders(<ArchimateSyncPanel {...props} error={new Error("quota")} />, { theme: true }));
    expect(within(screen.getByRole("dialog")).getByText(/could not store/)).toBeVisible();
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Confirm" })).toBeEnabled();
  });
  it("resolves authorized attribute labels and sends only the selected candidate's schema fields", () => {
    const operation = {
      ...op("create_relation", "r1"),
      proposed: { relation_type_key: "uses" },
      relation_candidates: [
        {
          relation_type_key: "uses",
          label: "uses",
          source_id: "a",
          target_id: "c",
          source_name: "A",
          target_name: "C",
          relation_id: null,
          attributes: {},
          attributes_schema: [
            {
              key: "access_type",
              label: "Default access",
              translations: { en: "Authorized access" },
              type: "text",
            },
            { key: "inherited", label: "Inherited", type: "boolean" },
          ],
          meaning: {
            relationship_type: "Access",
            source: "native-a",
            target: "native-c",
            access_type: "Read",
            is_directed: false,
          },
        },
      ],
    };
    const choose = vi.fn();
    renderWithProviders(
      <ArchimateSyncPanel
        review={{ ...response, operations: [operation] }}
        choices={[
          {
            subject_id: "r1",
            action: "create_relation",
            relation_type_key: "uses",
            attributes: { secret: 5 },
          },
        ]}
        busy={false}
        canConfirm={false}
        uncertain={false}
        error={null}
        onChoose={choose}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
        onRetry={vi.fn()}
      />,
      { theme: true },
    );
    fireEvent.change(screen.getByLabelText("Authorized access"), { target: { value: "Write" } });
    expect(choose).toHaveBeenLastCalledWith([
      {
        subject_id: "r1",
        action: "create_relation",
        relation_type_key: "uses",
        attributes: { access_type: "Write" },
      },
    ]);
    fireEvent.click(screen.getByRole("checkbox", { name: "Inherited" }));
    expect(choose).toHaveBeenLastCalledWith([
      {
        subject_id: "r1",
        action: "create_relation",
        relation_type_key: "uses",
        attributes: { inherited: true },
      },
    ]);
  });
  it("starts unchecked, exposes three groups and Cancel makes no confirmation", async () => {
    const choose = vi.fn(),
      confirm = vi.fn(),
      cancel = vi.fn();
    renderWithProviders(
      <ArchimateSyncPanel
        review={response}
        choices={[]}
        busy={false}
        canConfirm={false}
        uncertain={false}
        error={null}
        onChoose={choose}
        onConfirm={confirm}
        onCancel={cancel}
        onRetry={vi.fn()}
      />,
      { theme: true },
    );
    expect(screen.getByText("Inventory → diagram")).toBeVisible();
    expect(screen.getByText("Mapping → diagram")).toBeVisible();
    expect(screen.getByText("Diagram → inventory")).toBeVisible();
    for (const checkbox of screen.getAllByRole("checkbox")) expect(checkbox).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Summary" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(cancel).toHaveBeenCalledOnce();
    expect(confirm).not.toHaveBeenCalled();
  });

  it("retains the selected subset on Back and warns that Undo cannot undo inventory writes", async () => {
    const selected = {
      ...response,
      operations: response.operations.map((entry, index) => ({ ...entry, selected: index !== 1 })),
      summary: { selected: 2, blocked: 0, creations: 1, links: 0, diagram_changes: 1 },
    };
    const confirm = vi.fn();
    renderWithProviders(
      <ArchimateSyncPanel
        review={selected}
        choices={[
          { subject_id: "node1", action: "refresh_name" },
          { subject_id: "r1", action: "create_relation" },
        ]}
        busy={false}
        canConfirm
        uncertain={false}
        error={null}
        onChoose={vi.fn()}
        onConfirm={confirm}
        onCancel={vi.fn()}
        onRetry={vi.fn()}
      />,
      { theme: true },
    );
    await userEvent.click(screen.getByRole("button", { name: "Summary" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/Undo.*inventory/)).toBeVisible();
    await userEvent.click(within(dialog).getByRole("button", { name: "Back" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(
      screen.getAllByRole("checkbox").filter((box) => (box as HTMLInputElement).checked),
    ).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Summary" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(confirm).toHaveBeenCalledOnce();
  });

  it("keeps recovery blocking and shows server reasons without allowing blocked submission", () => {
    renderWithProviders(
      <ArchimateSyncPanel
        review={{
          ...response,
          operations: [{ ...op("create_relation", "r1"), blocked_reason: "sync_card_archived" }],
        }}
        choices={[]}
        busy={false}
        canConfirm={false}
        uncertain
        error={new Error("offline")}
        onChoose={vi.fn()}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
        onRetry={vi.fn()}
      />,
      { theme: true },
    );
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByRole("checkbox")).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(screen.getByText(/card has been archived/i)).toBeVisible();
  });
});
