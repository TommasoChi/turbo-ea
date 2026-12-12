import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test/render";
import type { ArchimateSyncOperation, ArchimateSyncPreviewResponse } from "@/types";
import ArchimateSyncPanel from "./ArchimateSyncPanel";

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
          operations: [{ ...op("create_relation", "r1"), blocked_reason: "card_archived" }],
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
    expect(screen.getByText(/card.archived/i)).toBeVisible();
  });
});
