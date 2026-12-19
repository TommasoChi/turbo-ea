/**
 * The shared relation-type manager (#1100 follow-up).
 *
 * The general Metamodel → Relations tab and a card type's own Relations tab are
 * one component now. The cases below pin what each mode owes, and in particular
 * the bug the unification fixes:
 *
 * **A self-referencing relation type is two sides.** The card-type drawer used
 * to derive the side from the type key — `r.source_type_key === cardTypeKey` —
 * which is true at BOTH ends of a self-pair, so such a type rendered once and
 * only ever wrote `source_visible` / `source_mandatory`. The target-side flags
 * were unreachable from anywhere in the product. `expandSides` fixes it, and
 * the first test here is what stops it coming back.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import RelationTypesPanel from "./RelationTypesPanel";

const auth = vi.hoisted(() => ({ allowed: true }));
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => ({ permissions: { "admin.metamodel": auth.allowed } }),
}));
vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));

vi.mock("./RelationTypeValuesDialog", () => ({
  default: ({ open }: { open: boolean }) =>
    open ? <div data-testid="values-dialog" /> : null,
}));

import { api } from "@/api/client";

const ORG = {
  key: "Organization",
  label: "Organization",
  icon: "corporate_fare",
  color: "#2889ff",
  has_hierarchy: true,
} as never;
const APP = {
  key: "Application",
  label: "Application",
  icon: "apps",
  color: "#0f7eb5",
  has_hierarchy: false,
} as never;

/** Organization → Application, an ordinary cross-type relation. */
const ORG_TO_APP = {
  key: "relOrgToApp",
  label: "uses",
  reverse_label: "is used by",
  source_type_key: "Organization",
  target_type_key: "Application",
  cardinality: "n:m",
  built_in: true,
  is_hidden: false,
  attributes_schema: [],
  source_visible: true,
  source_mandatory: false,
  target_visible: true,
  target_mandatory: false,
} as never;

/** Organization → Organization: the self-pair the old code collapsed. */
const ORG_TO_ORG = {
  key: "relOrgToOrg",
  label: "has site",
  reverse_label: "is site of",
  source_type_key: "Organization",
  target_type_key: "Organization",
  cardinality: "1:n",
  built_in: false,
  is_hidden: false,
  attributes_schema: [],
  source_visible: true,
  source_mandatory: false,
  target_visible: false,
  target_mandatory: false,
} as never;

const HIDDEN = {
  ...(ORG_TO_APP as unknown as Record<string, unknown>),
  key: "relHidden",
  label: "retired link",
  is_hidden: true,
} as never;

/** Already has an ArchiMate mapping with the reversed direction set --
 *  opening its edit dialog must show that state, not just let it be set. */
const ORG_TO_APP_REVERSED = {
  ...(ORG_TO_APP as unknown as Record<string, unknown>),
  key: "relOrgToAppReversed",
  label: "already reversed",
  archimate_type: "Serving",
  archimate_access: null,
  archimate_reversed: true,
} as never;

const TYPES = [ORG, APP];

function renderPanel(props: Record<string, unknown> = {}) {
  const onRefresh = vi.fn();
  render(
    <RelationTypesPanel
      types={TYPES}
      relationTypes={[ORG_TO_APP, ORG_TO_ORG]}
      onRefresh={onRefresh}
      {...props}
    />,
  );
  return onRefresh;
}

/** The card containing a given verb. */
function rowFor(verb: string): HTMLElement {
  return screen.getByText(verb).closest(".MuiCard-root") as HTMLElement;
}

beforeEach(() => {
  auth.allowed = true;
  vi.clearAllMocks();
  vi.mocked(api.patch).mockResolvedValue({} as never);
});

describe("RelationTypesPanel — self-referencing types (the #1100 follow-up fix)", () => {
  it("renders a self-pair as TWO rows when scoped to the card type", async () => {
    renderPanel({ scopeTypeKey: "Organization" });
    // Both directions of the Organization→Organization type, each under its
    // own verb. Before the fix only the forward one existed.
    expect(await screen.findByText("has site")).toBeInTheDocument();
    expect(screen.getByText("is site of")).toBeInTheDocument();
  });

  it("writes source_visible from the outgoing row and target_visible from the incoming one", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });

    // Outgoing side ("has site") → source_visible.
    const outgoing = rowFor("has site");
    await user.click(within(outgoing).getAllByRole("checkbox")[0]);
    await waitFor(() => {
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToOrg", {
        source_visible: false,
      });
    });

    vi.mocked(api.patch).mockClear();

    // Incoming side ("is site of") → target_visible. This field had no UI at all
    // before the sides were split.
    const incoming = rowFor("is site of");
    await user.click(within(incoming).getAllByRole("checkbox")[0]);
    await waitFor(() => {
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToOrg", {
        target_visible: true,
      });
    });
  });

  it("reflects each side's own stored flags", async () => {
    renderPanel({ scopeTypeKey: "Organization" });
    // source_visible: true, target_visible: false — the two rows must not
    // mirror one another.
    const outgoing = within(rowFor("has site")).getAllByRole("checkbox")[0];
    const incoming = within(rowFor("is site of")).getAllByRole("checkbox")[0];
    expect(outgoing).toBeChecked();
    expect(incoming).not.toBeChecked();
  });
});

describe("RelationTypesPanel — scoping", () => {
  it("shows only the relation types touching the scoped card type", async () => {
    render(
      <RelationTypesPanel
        types={TYPES}
        relationTypes={[ORG_TO_APP, ORG_TO_ORG]}
        onRefresh={vi.fn()}
        scopeTypeKey="Application"
      />,
    );
    // Application is the target of relOrgToApp, so it reads the reverse verb…
    expect(await screen.findByText("is used by")).toBeInTheDocument();
    // …and the Organization self-pair does not touch Application at all.
    expect(screen.queryByText("has site")).not.toBeInTheDocument();
  });

  it("shows both endpoints and both sides' flags when unscoped", async () => {
    renderPanel();
    expect(await screen.findByText("uses")).toBeInTheDocument();
    // Five switches on the cross-type row: visible + mandatory per side, then
    // the one Track lifecycle switch for the whole type.
    const switches = within(rowFor("uses")).getAllByRole("checkbox");
    expect(switches).toHaveLength(5);
    expect(within(rowFor("uses")).getAllByRole("checkbox", { name: "Track lifecycle" })).toEqual([
      switches[4],
    ]);
  });

  it("pre-fills the scoped type as the source of a new relation", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });
    await user.click(screen.getByRole("button", { name: /new relation/i }));
    // The source Select shows the card type under view rather than being empty.
    const selects = await screen.findAllByRole("combobox");
    expect(within(selects[0]).getByText("Organization")).toBeInTheDocument();
  });
});

describe("RelationTypesPanel — hidden relation types", () => {
  it("hides them until the switch is on, then badges them", async () => {
    const user = userEvent.setup();
    render(
      <RelationTypesPanel
        types={TYPES}
        relationTypes={[ORG_TO_APP, HIDDEN]}
        onRefresh={vi.fn()}
        scopeTypeKey="Organization"
      />,
    );
    // The drawer used to render hidden types indistinguishably from live ones.
    expect(screen.queryByText("retired link")).not.toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /show hidden/i }));
    expect(await screen.findByText("retired link")).toBeInTheDocument();
    expect(within(rowFor("retired link")).getByText("Hidden")).toBeInTheDocument();
  });
});

describe("RelationTypesPanel — full editing reaches the card-type tab", () => {
  it("offers edit, relation values and delete when scoped", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ instance_count: 0 } as never);
    renderPanel({ scopeTypeKey: "Organization" });

    const row = rowFor("uses");
    // All three were general-tab-only before the panel was shared.
    await user.click(within(row).getByRole("button", { name: /manage relation values/i }));
    expect(await screen.findByTestId("values-dialog")).toBeInTheDocument();
  });

  it("opens the edit dialog seeded with the relation's verbs", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });

    await user.click(within(rowFor("uses")).getByRole("button", { name: /^edit$/i }));
    expect(await screen.findByDisplayValue("uses")).toBeInTheDocument();
    expect(screen.getByDisplayValue("is used by")).toBeInTheDocument();
  });
});

describe("RelationTypesPanel — ArchiMate mapping (archimate_type/archimate_access/archimate_reversed)", () => {
  async function openEditDialog(user: ReturnType<typeof userEvent.setup>) {
    renderPanel({ scopeTypeKey: "Organization" });
    await user.click(within(rowFor("uses")).getByRole("button", { name: /^edit$/i }));
    const dialog = await screen.findByRole("dialog");
    // Order in the dialog: cardinality, then ArchiMate relationship type.
    const archimateTypeSelect = within(dialog).getAllByRole("combobox")[1];
    return { dialog, archimateTypeSelect };
  }

  it.each(["post", "patch"] as const)(
    "locks all fields and close actions during a pending relation %s",
    async (method) => {
      const user = userEvent.setup();
      let finish!: () => void;
      vi.mocked(api[method]).mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = () => resolve({});
          }),
      );
      const create = method === "post";
      renderPanel({ scopeTypeKey: "Organization" });
      await user.click(
        create
          ? screen.getByRole("button", { name: /new relation/i })
          : within(rowFor("uses")).getByRole("button", { name: /^edit$/i }),
      );
      const dialog = await screen.findByRole("dialog");
      const form = within(dialog);
      if (create) {
        await user.click(form.getAllByRole("combobox")[1]);
        await user.click(await screen.findByRole("option", { name: /Application/ }));
        await user.type(form.getByRole("textbox", { name: /^Label/ }), "runs");
      }
      await user.click(form.getByRole("button", { name: "4.0" }));
      await user.click(form.getByRole("combobox", { name: "ArchiMate relationship" }));
      await user.click(await screen.findByRole("option", { name: "Access" }));
      await user.click(form.getByRole("button", { name: create ? "Create" : "Save" }));
      await waitFor(() => expect(api[method]).toHaveBeenCalledOnce());
      for (const select of form.getAllByRole("combobox"))
        expect(select).toHaveAttribute("aria-disabled", "true");
      for (const input of [...form.getAllByRole("checkbox"), ...form.getAllByRole("textbox")])
        expect(input).toBeDisabled();
      expect(form.getByRole("button", { name: "Cancel" })).toBeDisabled();
      expect(form.getByRole("button", { name: "3.2" })).toBeDisabled();
      await user.keyboard("{Escape}");
      expect(dialog).toBeVisible();
      finish();
      await waitFor(() => expect(dialog).not.toBeInTheDocument());
    },
  );

  it("creates a reversed 4.0 relationship without changing the native direction", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });
    await user.click(screen.getByRole("button", { name: /new relation/i }));
    const form = within(await screen.findByRole("dialog"));
    await user.click(form.getAllByRole("combobox")[1]);
    await user.click(await screen.findByRole("option", { name: /Application/ }));
    await user.type(form.getByRole("textbox", { name: /^Label/ }), "runs");
    await user.click(form.getByRole("button", { name: "4.0" }));
    await user.click(form.getByRole("combobox", { name: "ArchiMate relationship" }));
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    await user.click(form.getByRole("checkbox", { name: /Runs from the target/ }));
    await user.click(form.getByRole("button", { name: "Create" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledOnce());
    const [path, body] = vi.mocked(api.post).mock.calls[0];
    expect(path).toBe("/metamodel/relation-types");
    expect(body).toMatchObject({ archimate_relationship: "serving", archimate_inverse: true });
    expect(body).not.toHaveProperty("archimate_type");
    expect(body).not.toHaveProperty("archimate_reversed");
  });

  it("clears the 4.0 relationship and its inversion without clearing the 3.2 mapping", async () => {
    const user = userEvent.setup();
    const draw = {
      archimate_relationship: "serving",
      archimate_inverse: true,
      archimate_access_mode: null,
    };
    renderPanel({ relationTypes: [{ ...Object(ORG_TO_APP_REVERSED), ...draw }] });
    await user.click(within(rowFor("already reversed")).getByRole("button", { name: /^edit$/i }));
    const form = within(await screen.findByRole("dialog"));
    await user.click(form.getByRole("button", { name: "4.0" }));
    expect(form.getByRole("checkbox", { name: /Runs from the target/ })).toBeChecked();
    await user.click(form.getByRole("combobox", { name: "ArchiMate relationship" }));
    await user.click(await screen.findByRole("option", { name: "Not mapped" }));
    await user.click(form.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToAppReversed", {
        archimate_relationship: null,
        archimate_inverse: false,
        expected_mappings: { "4.0": { relation: draw } },
        expected_fields: {},
      }),
    );
  });

  it("requires admin.metamodel for relationship edits", async () => {
    auth.allowed = false;
    renderPanel();
    expect(within(rowFor("uses")).getByRole("button", { name: /^edit$/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /new relation/i })).toBeDisabled();
  });
  it("selects the field on 4.0 conflict, retaining both drafts and simulating CRUD", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);
    const form = within(dialog);
    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    await user.click(form.getByRole("button", { name: "4.0" }));
    await user.click(form.getByRole("combobox", { name: "ArchiMate relationship" }));
    await user.click(await screen.findByRole("option", { name: "Access" }));
    await user.click(form.getByRole("combobox", { name: "Access type" }));
    await user.click(await screen.findByRole("option", { name: /CRUD/ }));
    await user.click(form.getByRole("checkbox", { name: "U" }));
    expect(form.getByText("Organization ↔ Application")).toBeInTheDocument();
    await user.click(form.getByRole("button", { name: "3.2" }));
    vi.mocked(api.patch).mockRejectedValueOnce(
      Object.assign(new Error("mapping_changed: 4.0 relation"), {
        status: 409,
        detail: "mapping_changed: 4.0 relation",
      }),
    );
    await user.click(form.getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(form.getByRole("combobox", { name: "ArchiMate relationship" })).toHaveFocus(),
    );
    expect(form.getByRole("combobox", { name: "Access type" })).toHaveTextContent("CRUD");
    expect(form.getByRole("button", { name: "Reload" })).toBeEnabled();
    await user.click(form.getByRole("button", { name: "3.2" }));
    expect(form.getByRole("combobox", { name: "ArchiMate relationship" })).toHaveTextContent(
      "Serving",
    );
  });
  it.each([false, true])(
    "after leaving native Access, Flow reversal is only active when explicitly selected (%s)",
    async (reverse) => {
      const user = userEvent.setup();
      const native = {
        archimate_type: "Access",
        archimate_reversed: true,
        archimate_access: "Read",
      };
      renderPanel({ relationTypes: [{ ...Object(ORG_TO_APP), ...native }] });
      await user.click(within(rowFor("uses")).getByRole("button", { name: /^edit$/i }));
      const form = within(await screen.findByRole("dialog"));
      await user.click(form.getByRole("combobox", { name: "ArchiMate relationship" }));
      await user.click(await screen.findByRole("option", { name: "Flow" }));
      const inverse = form.getByRole("checkbox", { name: /ArchiMate direction/ });
      expect(inverse).toBeEnabled();
      expect(inverse).not.toBeChecked();
      if (reverse) await user.click(inverse);
      expect(
        form.getByText(reverse ? "Application → Organization" : "Organization → Application"),
      ).toBeInTheDocument();
      await user.click(form.getByRole("button", { name: "Save" }));
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp", {
        archimate_type: "Flow",
        ...(reverse ? { archimate_reversed: true } : {}),
        expected_mappings: { "3.2": { relation: native } },
        expected_fields: {},
      });
    },
  );

  it("keeps dormant native Access inversion out of the preview and saves two profiles together", async () => {
    const user = userEvent.setup();
    const native = { archimate_type: "Access", archimate_reversed: true, archimate_access: "Read" };
    const draw = {
      archimate_relationship: "access",
      archimate_inverse: false,
      archimate_access_mode: "Read",
    };
    renderPanel({ relationTypes: [{ ...Object(ORG_TO_APP), ...native, ...draw }] });
    await user.click(within(rowFor("uses")).getByRole("button", { name: /^edit$/i }));
    const form = within(await screen.findByRole("dialog"));
    const inverse = form.getByRole("checkbox", { name: /ArchiMate direction/ });
    expect(inverse).toBeDisabled();
    expect(inverse).not.toBeChecked();
    expect(form.getByText("Organization ← Application")).toBeInTheDocument();
    await user.click(form.getByRole("combobox", { name: "Access type" }));
    await user.click(await screen.findByRole("option", { name: /CRUD/ }));
    expect(form.getByText(/Simulated CRUD/)).toBeInTheDocument();
    await user.click(form.getByRole("button", { name: "4.0" }));
    await user.click(form.getByRole("checkbox", { name: /Runs from the target/ }));
    expect(form.getByText("Application ← Organization")).toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
    await user.click(form.getByRole("button", { name: /^save$/i }));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToApp",
        expect.objectContaining({
          archimate_access: "crud",
          archimate_inverse: true,
          expected_mappings: { "3.2": { relation: native }, "4.0": { relation: draw } },
        }),
      ),
    );
    expect(vi.mocked(api.patch).mock.calls[0][1]).not.toHaveProperty("archimate_reversed");
  });
  it("has no Access picker and disables inversion until a relationship type is chosen", async () => {
    const user = userEvent.setup();
    const { dialog } = await openEditDialog(user);

    expect(within(dialog).getAllByText("ArchiMate relationship").length).toBeGreaterThan(0);
    expect(within(dialog).queryByText("Access type")).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole("checkbox", { name: /ArchiMate direction is reversed/ }),
    ).toBeDisabled();
  });

  it("shows the access-type picker's label and the None option once a type is chosen", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Access" }));

    expect(within(dialog).getAllByText("Access type").length).toBeGreaterThan(0);
    expect(within(dialog).getByText(/ArchiMate direction is reversed/)).toBeInTheDocument();

    const accessSelect = within(dialog).getAllByRole("combobox")[2];
    await user.click(accessSelect);
    expect(await screen.findAllByRole("option", { name: "None" })).not.toHaveLength(0);
  });

  it("opens already showing the reversed switch checked when archimate_reversed is already true", async () => {
    renderPanel({ relationTypes: [ORG_TO_APP_REVERSED, ORG_TO_ORG] });
    const user = userEvent.setup();
    await user.click(within(rowFor("already reversed")).getByRole("button", { name: /^edit$/i }));
    const dialog = await screen.findByRole("dialog");

    expect(within(dialog).getByRole("checkbox", { name: /ArchiMate direction is reversed/ })).toBeChecked();
  });

  it("sends only the chosen relationship and compares its original tuple", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToApp",
        expect.objectContaining({
          archimate_type: "Serving",
          expected_mappings: {
            "3.2": {
              relation: { archimate_type: null, archimate_access: null, archimate_reversed: false },
            },
          },
        }),
      ),
    );
  });

  it("choosing Access reveals the access-type picker, and saving sends the chosen access type", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Access" }));

    const accessSelect = within(dialog).getAllByRole("combobox")[2];
    await user.click(accessSelect);
    await user.click(await screen.findByRole("option", { name: "Read" }));
    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToApp",
        expect.objectContaining({ archimate_type: "Access", archimate_access: "Read" }),
      ),
    );
  });

  it("switching away from Access clears the stored access type", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Access" }));
    const accessSelect = within(dialog).getAllByRole("combobox")[2];
    await user.click(accessSelect);
    await user.click(await screen.findByRole("option", { name: "Read" }));

    // Switch the relationship type away from Access -- its picker must disappear.
    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    expect(within(dialog).queryByText("Access type")).not.toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp", {
        archimate_type: "Serving",
        expected_fields: {},
        expected_mappings: {
          "3.2": {
            relation: { archimate_type: null, archimate_access: null, archimate_reversed: false },
          },
        },
      }),
    );
  });

  it("toggling the reversed switch sends archimate_reversed: true", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    await user.click(within(dialog).getByRole("checkbox", { name: /ArchiMate direction is reversed/ }));
    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToApp",
        expect.objectContaining({ archimate_reversed: true }),
      ),
    );
  });

  it("choosing None leaves an initially empty mapping unchanged", async () => {
    const user = userEvent.setup();
    const { dialog, archimateTypeSelect } = await openEditDialog(user);

    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "Serving" }));
    await user.click(archimateTypeSelect);
    await user.click(await screen.findByRole("option", { name: "None" }));
    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp", {
        expected_fields: {},
      }),
    );
  });
});

describe("RelationTypesPanel — the key is visible once the type exists (#1406)", () => {
  // The key is the Excel `rel:<key>` column and the Relations sheet's
  // `relation_type` value, and it is fixed at creation. The edit dialog showed
  // only the verbs, so a user who created a custom type had nowhere to read it.
  it("shows a custom relation type's key, read-only, with where Excel uses it", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });

    await user.click(within(rowFor("has site")).getByRole("button", { name: /^edit$/i }));

    const dialog = await screen.findByRole("dialog");
    const keyCaption = within(dialog).getByText("Key: relOrgToOrg");
    expect(keyCaption.closest("input, textarea")).toBeNull();
    expect(
      within(dialog).getByText(
        "In Excel, this key heads the rel:relOrgToOrg column on the source card type's sheet and is the relation_type value on the Relations sheet.",
      ),
    ).toBeInTheDocument();
    // Shown, not editable: no field holds the key.
    expect(within(dialog).queryByDisplayValue("relOrgToOrg")).toBeNull();
  });
});

describe("RelationTypesPanel — delete confirmation", () => {
  it("states the number of relation instances a delete would remove, in bold", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ instance_count: 7 } as never);
    renderPanel({ scopeTypeKey: "Organization" });

    await user.click(within(rowFor("uses")).getByRole("button", { name: /^delete$/i }));

    const dialog = await screen.findByRole("dialog");
    const alert = await within(dialog).findByRole("alert");
    expect(alert.querySelector("strong")).toHaveTextContent(/^7$/);
    expect(api.get).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp/instance-count");
  });
});

describe("RelationTypesPanel — Track lifecycle", () => {
  // The switch decides only whether card detail offers the date editor on
  // relations of the type. It sits in both dialogs and works on a built-in
  // type like any other.
  const TRACKED = {
    ...(ORG_TO_APP as unknown as Record<string, unknown>),
    lifecycle_enabled: true,
  } as never;

  it("is off by default when creating, explained, and sent when turned on", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({} as never);
    const onRefresh = renderPanel({ scopeTypeKey: "Organization" });
    await user.click(screen.getByRole("button", { name: /new relation/i }));

    const dialog = await screen.findByRole("dialog");
    const toggle = within(dialog).getByRole("checkbox", { name: "Track lifecycle" });
    expect(toggle).not.toBeChecked();
    expect(toggle).toHaveAccessibleDescription(
      "Gives each relation of this type its own lifecycle — the same phases as a card — so it can be planned, active or ended independently of the cards it connects.",
    );

    // Pick the target and verb so Create enables.
    const selects = within(dialog).getAllByRole("combobox");
    await user.click(selects[1]);
    await user.click(await screen.findByRole("option", { name: /Application/ }));
    await user.type(within(dialog).getByRole("textbox", { name: /^Label/ }), "runs");
    await user.click(toggle);
    expect(toggle).toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Create" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    expect(api.post).toHaveBeenCalledWith(
      "/metamodel/relation-types",
      expect.objectContaining({
        lifecycle_enabled: true,
        source_type_key: "Organization",
        target_type_key: "Application",
        label: "runs",
        reverse_label: "",
        cardinality: "1:n",
      }),
    );
    expect(onRefresh).toHaveBeenCalled();
  });

  it("sends false on create when left off", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({} as never);
    renderPanel({ scopeTypeKey: "Organization" });
    await user.click(screen.getByRole("button", { name: /new relation/i }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getAllByRole("combobox")[1]);
    await user.click(await screen.findByRole("option", { name: /Application/ }));
    await user.type(within(dialog).getByRole("textbox", { name: /^Label/ }), "runs");
    await user.click(within(dialog).getByRole("button", { name: "Create" }));
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        "/metamodel/relation-types",
        expect.objectContaining({ lifecycle_enabled: false }),
      ),
    );
  });

  it("reflects the stored value on edit of a built-in type and sends the toggled one", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization", relationTypes: [TRACKED, ORG_TO_ORG] });

    await user.click(within(rowFor("uses")).getByRole("button", { name: /^edit$/i }));
    const dialog = await screen.findByRole("dialog");
    const toggle = within(dialog).getByRole("checkbox", { name: "Track lifecycle" });
    expect(toggle).toBeChecked();

    await user.click(toggle);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToApp",
        expect.objectContaining({ lifecycle_enabled: false }),
      ),
    );
  });

  it("sends true on edit when an untracked type is switched on", async () => {
    const user = userEvent.setup();
    renderPanel({ scopeTypeKey: "Organization" });
    await user.click(within(rowFor("has site")).getByRole("button", { name: /^edit$/i }));
    const dialog = await screen.findByRole("dialog");
    const toggle = within(dialog).getByRole("checkbox", { name: "Track lifecycle" });
    // Absent on the stored type reads as off.
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "/metamodel/relation-types/relOrgToOrg",
        expect.objectContaining({ lifecycle_enabled: true }),
      ),
    );
  });
});

describe("RelationTypesPanel — Track lifecycle in the list", () => {
  // The switch sits on every row, so an admin dates a relation type's
  // relations without opening its edit dialog. It replaced a read-only chip.
  const HINT =
    "Gives each relation of this type its own lifecycle — the same phases as a card — so it can be planned, active or ended independently of the cards it connects.";
  const TRACKED = {
    ...(ORG_TO_APP as unknown as Record<string, unknown>),
    lifecycle_enabled: true,
  } as never;
  const UNTRACKED = {
    ...(ORG_TO_ORG as unknown as Record<string, unknown>),
    lifecycle_enabled: false,
  } as never;

  const lifecycleSwitch = (verb: string) =>
    within(rowFor(verb)).getByRole("checkbox", { name: "Track lifecycle" });

  it("reflects the stored flag in the Relations tab, absent reading as off", async () => {
    renderPanel({ relationTypes: [TRACKED, ORG_TO_ORG] });
    expect(await screen.findByText("uses")).toBeInTheDocument();
    expect(lifecycleSwitch("uses")).toBeChecked();
    expect(lifecycleSwitch("has site")).not.toBeChecked();
    // The old read-only chip is gone.
    expect(screen.queryByText("Lifecycle")).not.toBeInTheDocument();
  });

  it("reflects the stored flag in a card type's list", async () => {
    renderPanel({ scopeTypeKey: "Application", relationTypes: [TRACKED] });
    expect(await screen.findByText("is used by")).toBeInTheDocument();
    expect(lifecycleSwitch("is used by")).toBeChecked();
  });

  it("switching on PATCHes exactly lifecycle_enabled: true and refreshes", async () => {
    const user = userEvent.setup();
    const onRefresh = renderPanel({ relationTypes: [ORG_TO_APP] });
    await user.click(lifecycleSwitch("uses"));
    await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
    expect(api.patch).toHaveBeenCalledTimes(1);
    expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp", {
      lifecycle_enabled: true,
    });
  });

  it("switching off PATCHes exactly lifecycle_enabled: false and refreshes", async () => {
    const user = userEvent.setup();
    const onRefresh = renderPanel({ scopeTypeKey: "Organization", relationTypes: [TRACKED] });
    await user.click(lifecycleSwitch("uses"));
    await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
    expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToApp", {
      lifecycle_enabled: false,
    });
  });

  it("shows a rejected PATCH in the list's alert and does not refresh", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockRejectedValueOnce(new Error("Not allowed"));
    const onRefresh = renderPanel({ relationTypes: [ORG_TO_APP] });
    await user.click(lifecycleSwitch("uses"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not allowed");
    expect(onRefresh).not.toHaveBeenCalled();
  });

  it("falls back to the generic error for a rejection without a message", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockRejectedValueOnce("boom");
    renderPanel({ relationTypes: [ORG_TO_APP] });
    await user.click(lifecycleSwitch("uses"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
  });

  it("is described by the hint and explains itself on hover", async () => {
    const user = userEvent.setup();
    renderPanel({ relationTypes: [TRACKED] });
    expect(await screen.findByText("uses")).toBeInTheDocument();
    expect(lifecycleSwitch("uses")).toHaveAccessibleDescription(HINT);
    await user.hover(within(rowFor("uses")).getByText("Track lifecycle"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(HINT);
  });

  it("puts the switch after the side flags, so the first switch stays Visible", async () => {
    renderPanel({ scopeTypeKey: "Organization", relationTypes: [UNTRACKED] });
    expect(await screen.findByText("has site")).toBeInTheDocument();
    const switches = within(rowFor("has site")).getAllByRole("checkbox");
    expect(switches).toHaveLength(3);
    expect(switches[2]).toBe(lifecycleSwitch("has site"));
  });

  it("shows the same type-wide value on both rows of a self-pair, each writing the type", async () => {
    const user = userEvent.setup();
    const TRACKED_SELF = {
      ...(ORG_TO_ORG as unknown as Record<string, unknown>),
      lifecycle_enabled: true,
    } as never;
    renderPanel({ scopeTypeKey: "Organization", relationTypes: [TRACKED_SELF] });
    expect(await screen.findByText("is site of")).toBeInTheDocument();
    expect(lifecycleSwitch("has site")).toBeChecked();
    expect(lifecycleSwitch("is site of")).toBeChecked();
    await user.click(lifecycleSwitch("is site of"));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relOrgToOrg", {
        lifecycle_enabled: false,
      }),
    );
  });

  it("is offered on a hidden relation type's row too", async () => {
    const user = userEvent.setup();
    renderPanel({ relationTypes: [HIDDEN] });
    await user.click(screen.getByRole("checkbox", { name: /show hidden/i }));
    expect(await screen.findByText("retired link")).toBeInTheDocument();
    await user.click(lifecycleSwitch("retired link"));
    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith("/metamodel/relation-types/relHidden", {
        lifecycle_enabled: true,
      }),
    );
  });
});
