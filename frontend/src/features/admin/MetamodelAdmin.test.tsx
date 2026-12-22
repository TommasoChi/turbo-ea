import * as archimateFlag from "@/hooks/useArchimateEnabled";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor, fireEvent, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import MetamodelAdmin from "./MetamodelAdmin";
import { invalidateArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { invalidateArchimateShapeData } from "@/api/enterpriseObjects";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/hooks/AuthContext", () => {
  const user = { id: "admin", permissions: { "*": true } };
  return { useAuthContext: () => ({ user }), useOptionalAuthUser: () => user };
});
vi.mock("@/api/client", async (original) => ({
  ...(await original<typeof import("@/api/client")>()),
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));

vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: vi.fn(),
}));

// Stub complex sub-components. `RelationTypesPanel` is deliberately NOT stubbed
// — the relation-type assertions below are its behaviour now, and running them
// through the real panel is what proves the page still wires it up.
vi.mock("./metamodel", () => ({
  TypeDetailDrawer: ({ open, onDeleted }: { open: boolean; onDeleted?: () => void }) =>
    open ? (
      <div data-testid="type-detail-drawer">
        <button onClick={onDeleted}>stub-type-deleted</button>
      </div>
    ) : null,
  MetamodelGraph: () => <div data-testid="metamodel-graph" />,
}));

vi.mock("./metamodel/RelationTypeValuesDialog", () => ({
  default: () => <div data-testid="relation-type-values-dialog" />,
}));

vi.mock("./metamodel/RelationTranslationDialog", () => ({
  default: () => <div data-testid="relation-translation-dialog" />,
}));

vi.mock("./metamodel/HierarchyLabelsDialog", () => ({
  default: () => <div data-testid="hierarchy-labels-dialog" />,
}));

// Architecture Studio's own fetch/grouping behaviour is covered by
// CardMappingTabContent.test.tsx; here we only prove the tab is wired up.
vi.mock("./metamodel/ArchitectureStudioTab", () => ({
  default: () => <div data-testid="architecture-studio-tab" />,
}));

vi.mock("./metamodel/constants", () => ({
  CARDINALITY_OPTIONS: ["1:1", "1:n", "n:m"],
}));

// The category registry, as the singleton hook serves it. The page reads it
// for the type cards' captions, the create dialog's default and combobox, and
// the Manage categories dialog.
vi.mock("@/hooks/useCardTypeCategories", () => {
  const categories = [
    {
      id: "c1",
      key: "Strategy & Transformation",
      label: "Strategy & Transformation",
      color: "#33cc58",
      sort_order: 0,
      built_in: true,
      translations: {},
    },
    {
      id: "c2",
      key: "Application & Data",
      label: "Application & Data",
      color: "#0f7eb5",
      sort_order: 1,
      built_in: true,
      translations: {},
    },
    {
      id: "c3",
      key: "Security",
      label: "Security Layer",
      color: "#ff0000",
      sort_order: 2,
      built_in: false,
      translations: {},
    },
  ];
  return {
    useCardTypeCategories: () => ({
      categories,
      loaded: true,
      refresh: () => Promise.resolve(),
    }),
    invalidateCardTypeCategories: vi.fn(),
  };
});

vi.mock("@/features/admin/CalculationsAdmin", () => ({
  default: () => <div data-testid="calculations-admin" />,
}));

vi.mock("@/features/admin/TagsAdmin", () => ({
  default: () => <div data-testid="tags-admin" />,
}));

vi.mock("@/features/admin/PrinciplesAdmin", () => ({
  default: () => <div data-testid="principles-admin" />,
}));

vi.mock("@/features/admin/RegulationsAdmin", () => ({
  default: () => <div data-testid="regulations-admin" />,
}));

vi.mock("@/features/admin/ResourceTypesAdmin", () => ({
  default: () => <div data-testid="resource-types-admin" />,
}));

vi.mock("@/components/ColorPicker", () => ({
  default: ({
    value,
    onChange,
    label,
  }: {
    value: string;
    onChange: (value: string) => void;
    label: string;
  }) => (
    <input
      data-testid="color-picker"
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  ),
}));

vi.mock("@/components/KeyInput", () => {
  const KeyInput = (props: { label: string; value: string; onChange: (v: string) => void; [k: string]: unknown }) => (
    <input
      data-testid="key-input"
      aria-label={props.label}
      value={props.value}
      onChange={(e) => props.onChange(e.target.value)}
    />
  );
  return {
    default: KeyInput,
    isValidKey: (key: string) => /^[a-z][a-z0-9_]*$/.test(key),
  };
});

import { api } from "@/api/client";
import { useMetamodel } from "@/hooks/useMetamodel";

// ---------------------------------------------------------------------------
// Test data
// ---------------------------------------------------------------------------

const MOCK_TYPES = [
  {
    key: "Application",
    label: "Application",
    icon: "apps",
    color: "#0f7eb5",
    category: "Application & Data",
    has_hierarchy: true,
    subtypes: [{ key: "business_app", label: "Business Application" }],
    fields_schema: [
      { section: "Details", fields: [{ key: "costTotalAnnual", label: "Cost", type: "cost" }] },
    ],
    built_in: true,
    is_hidden: false,
    sort_order: 0,
  },
  {
    key: "Objective",
    label: "Objective",
    icon: "flag",
    color: "#c7527d",
    category: "Strategy & Transformation",
    has_hierarchy: false,
    subtypes: [],
    fields_schema: [],
    built_in: true,
    is_hidden: false,
    sort_order: 1,
  },
];

const MOCK_RELATION_TYPES = [
  {
    key: "app_to_objective",
    label: "supports",
    reverse_label: "is supported by",
    source_type_key: "Application",
    target_type_key: "Objective",
    cardinality: "n:m",
    built_in: true,
    is_hidden: false,
    attributes_schema: [],
  },
];

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  invalidateArchimateEnabled(false);
  invalidateArchimateShapeData();

  vi.mocked(useMetamodel).mockReturnValue({
    types: MOCK_TYPES,
    relationTypes: MOCK_RELATION_TYPES,
    loading: false,
    getType: (key: string) => MOCK_TYPES.find((t) => t.key === key),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  });

  vi.mocked(api.get).mockImplementation((path: string) => {
    if (path.includes("/metamodel/types")) return Promise.resolve(MOCK_TYPES);
    if (path.includes("/metamodel/relation-types")) return Promise.resolve(MOCK_RELATION_TYPES);
    return Promise.resolve({});
  });
});

function serveNativeTypeCreate(path: string) {
  if (path.includes("enterprise-objects")) return Promise.resolve([{ key: "DataObject", name: "Data Object", is_standard: true, is_locked: false, is_hidden: false }]);
  if (path.includes("archimate-ldv/scopes")) return Promise.resolve([]);
  if (path.includes("/metamodel/types")) return Promise.resolve(MOCK_TYPES);
  if (path.includes("/metamodel/relation-types")) return Promise.resolve(MOCK_RELATION_TYPES);
  return Promise.resolve({});
}

describe("MetamodelAdmin — ArchiMate element of a type", () => {
  beforeEach(() => {
    invalidateArchimateEnabled(true);
    vi.mocked(api.get).mockImplementation(serveNativeTypeCreate);
  });
  it.each([true, false])("keeps Draw.io configuration on create with Studio %s", async (studio) => {
    invalidateArchimateEnabled(studio);
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    const dialog = within(await screen.findByRole("dialog"));
    if (studio) {
      const field = await dialog.findByRole("combobox", { name: "ArchiMate shape" });
      await waitFor(() => expect(field).toBeEnabled());
      await user.type(field, "data obj");
      await user.click(await screen.findByRole("option", { name: "Data Object" }));
    }
    await user.type(dialog.getByTestId("key-input"), "widget");
    await user.type(dialog.getByRole("textbox", { name: "Name" }), "Widget");
    if (studio) await user.click(await dialog.findByRole("button", { name: "4.0" }));
    else expect(dialog.queryByRole("button", { name: "3.2" })).not.toBeInTheDocument();
    const element = await dialog.findByRole("combobox", { name: "ArchiMate element" });
    await user.type(element, "data obj");
    await user.click(await screen.findByRole("option", { name: "Data Object" }));
    expect(api.post).not.toHaveBeenCalled();
    expect(dialog.queryByRole("combobox", { name: "ArchiMate shape" })).not.toBeInTheDocument();
    expect(await dialog.findByRole("textbox", { name: "Name" })).toHaveValue("Widget");
    await user.click(dialog.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(api.post).toHaveBeenCalled());
    const body = vi.mocked(api.post).mock.calls[0][1];
    expect(body).toMatchObject({ key: "widget", label: "Widget" });
    expect(body).toMatchObject({

      archimate_element: "data-object",
    });
    expect(body).not.toHaveProperty("expected_mappings");
    if (studio) expect(body).toHaveProperty("archimate_shape_choice.element_key", "DataObject");
    else {
      expect(body).not.toHaveProperty("archimate_shape_choice");
      expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.includes("enterprise-objects") || path.includes("archimate-ldv"))).toHaveLength(0);
    }
  });
  it("posts the native choice with the new type in one command", async () => {
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    const dialog = await screen.findByRole("dialog");
    const field = await within(dialog).findByRole("combobox", { name: "ArchiMate shape" });
    await waitFor(() => expect(field).toBeEnabled());
    await user.type(field, "data obj");
    await user.click(await screen.findByRole("option", { name: "Data Object" }));
    await user.type(within(dialog).getByTestId("key-input"), "widget");
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Widget");
    await user.click(within(dialog).getByRole("button", { name: "Create" }));
    await waitFor(() => expect(api.post).toHaveBeenCalled());
    expect(api.post).toHaveBeenCalledWith("/metamodel/types", expect.objectContaining({ key: "widget", archimate_shape_choice: { archimate_version: "3.2", subtype_key: null, element_key: "DataObject", expected_default_mapping_id: null } }));
  });
  it("cancels without a write and opens a fresh draft", async () => {
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    let dialog = await screen.findByRole("dialog");
    const field = await within(dialog).findByRole("combobox", { name: "ArchiMate shape" });
    await waitFor(() => expect(field).toBeEnabled());
    await user.type(field, "data");
    await user.click(await screen.findByRole("option", { name: "Data Object" }));
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(api.post).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("combobox", { name: "ArchiMate shape" })).toHaveValue("");
  });
  it("keeps the creation form open on Escape and backdrop while its POST is pending", async () => {
    let finish!: (value: object) => void;
    vi.mocked(api.post).mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByTestId("key-input"), "widget");
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Widget");
    const create = within(dialog).getByRole("button", { name: "Create" });
    await waitFor(() => expect(create).toBeEnabled());
    await user.click(create);
    vi.useFakeTimers();
    try {
      fireEvent.keyDown(dialog, { key: "Escape", code: "Escape" });
      const backdrop = document.querySelector(".MuiDialog-container")!;
      fireEvent.mouseDown(backdrop);
      fireEvent.click(backdrop);
      await act(async () => { vi.runOnlyPendingTimers(); });
      expect(screen.getByRole("dialog")).toBe(dialog);
      expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeDisabled();
    } finally { vi.useRealTimers(); }
    await act(async () => finish({}));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.post).toHaveBeenCalledTimes(1);
  });
  it("creates ordinary fields when shape reads fail, omitting the shape command", async () => {
    const serve = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => path.includes("enterprise-objects") ? Promise.reject(new Error("offline")) : serve(path, options));
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /New Type/i }));
    const dialog = await screen.findByRole("dialog");
    await within(dialog).findByText("ArchiMate mapping defaults could not be loaded.");
    await user.type(within(dialog).getByTestId("key-input"), "widget");
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Widget");
    const create = within(dialog).getByRole("button", { name: "Create" });
    expect(create).toBeEnabled();
    await user.click(create);
    await waitFor(() => expect(api.post).toHaveBeenCalled());
    expect(vi.mocked(api.post).mock.calls[0][1]).not.toHaveProperty("archimate_shape_choice");
  });
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function renderMetamodel(entry = "/admin/metamodel") {
  return render(<MemoryRouter initialEntries={[entry]}><MetamodelAdmin /></MemoryRouter>);
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("MetamodelAdmin", () => {
  it("renders the page title", async () => {
    renderMetamodel();
    expect(screen.getByText("Metamodel Configuration")).toBeInTheDocument();
  });

  it("renders 5 tabs", async () => {
    renderMetamodel();
    expect(screen.getByRole("tab", { name: /card types/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^relations$/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /calculations/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /tags/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /metamodel graph/i })).toBeInTheDocument();
  });

  it("renders card type cards on the Card Types tab", async () => {
    renderMetamodel();

    await waitFor(() => {
      expect(screen.getByText("Application")).toBeInTheDocument();
      expect(screen.getByText("Objective")).toBeInTheDocument();
    });
  });

  it("shows field, subtype, and relation counts for types", async () => {
    renderMetamodel();

    await waitFor(() => {
      expect(screen.getByText("1 field")).toBeInTheDocument(); // Application has 1 field
      expect(screen.getByText("1 subtype")).toBeInTheDocument(); // Application has 1 subtype
      // Both types have 1 relation each (app_to_objective)
      const relationTexts = screen.getAllByText("1 relation");
      expect(relationTexts.length).toBe(2);
    });
  });

  it("shows Built-in chip for built-in types", async () => {
    renderMetamodel();

    await waitFor(() => {
      const chips = screen.getAllByText("Built-in");
      expect(chips.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("shows Hierarchy chip for hierarchical types", async () => {
    renderMetamodel();

    await waitFor(() => {
      expect(screen.getByText("Hierarchy")).toBeInTheDocument();
    });
  });

  it("shows New Type button", async () => {
    renderMetamodel();
    expect(screen.getByRole("button", { name: /new type/i })).toBeInTheDocument();
  });

  it("opens Create Card Type dialog when New Type is clicked", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("button", { name: /new type/i }));

    await waitFor(() => {
      expect(screen.getByText("Create Card Type")).toBeInTheDocument();
    });
  });

  it("names each type's category through the registry", async () => {
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.includes("/metamodel/types"))
        return Promise.resolve([
          { ...MOCK_TYPES[0], category: "Security" },
          { ...MOCK_TYPES[1], category: null },
        ]);
      if (path.includes("/metamodel/relation-types")) return Promise.resolve([]);
      return Promise.resolve({});
    });
    renderMetamodel();
    // A renamed custom category shows its label, not the stored key.
    expect(await screen.findByText("Security Layer")).toBeInTheDocument();
    expect(screen.getByText("Uncategorized")).toBeInTheDocument();
  });

  it("starts a new type in Application & Data, not the first layer, and posts it", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValueOnce({});
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /new type/i }));
    const combo = await screen.findByRole("combobox", { name: "Category" });
    // "Strategy & Transformation" sorts first; the default is still the
    // pre-registry one.
    expect(combo).toHaveValue("Application & Data");

    await user.click(combo);
    await user.click(await screen.findByRole("option", { name: "Security Layer" }));
    await user.type(screen.getByTestId("key-input"), "widget");
    await user.type(screen.getByRole("textbox", { name: "Name" }), "Widget");
    await user.click(screen.getByRole("button", { name: "Create" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.post).mock.calls[0]).toEqual([
      "/metamodel/types",
      expect.objectContaining({ key: "widget", label: "Widget", category: "Security" }),
    ]);
  });

  it("keeps the create dialog open with a translated error on an unknown category", async () => {
    const user = userEvent.setup();
    const { ApiError } = await vi.importActual<typeof import("@/api/client")>("@/api/client");
    vi.mocked(api.post).mockRejectedValueOnce(
      new ApiError("Unknown category", 400, { error: "unknown_category", category: "Gone" }),
    );
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /new type/i }));
    await user.type(screen.getByTestId("key-input"), "widget");
    await user.type(screen.getByRole("textbox", { name: "Name" }), "Widget");
    await user.click(screen.getByRole("button", { name: "Create" }));
    expect(
      await screen.findByText(/The category “Gone” does not exist/),
    ).toBeInTheDocument();
    expect(screen.getByText("Create Card Type")).toBeInTheDocument();
  });

  it("opens the Manage categories dialog from the Card Types tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /manage categories/i }));
    expect(await screen.findByText("Categories (architecture layers)")).toBeInTheDocument();
    expect(screen.getByTestId("category-row-Security")).toBeInTheDocument();
  });

  it("opens the License types dialog from the Card Types tab", async () => {
    const user = userEvent.setup();
    const base = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path: string, ...rest: unknown[]) =>
      path.startsWith("/metamodel/license-metrics")
        ? Promise.resolve([])
        : (base as (p: string, ...r: unknown[]) => Promise<unknown>)(path, ...rest),
    );
    renderMetamodel();
    await user.click(screen.getByRole("button", { name: /license types/i }));
    expect(await screen.findByRole("heading", { name: "License types" })).toBeInTheDocument();
    expect(vi.mocked(api.get)).toHaveBeenCalledWith("/metamodel/license-metrics");
  });

  it("reports a rejected visibility change and leaves the type visible", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockRejectedValueOnce(new Error("denied"));
    renderMetamodel();
    const [hide] = await screen.findAllByRole("button", { name: "Hidden" });
    await user.click(hide);
    expect(await screen.findByRole("alert")).toHaveTextContent("Failed to update visibility");
    expect(hide).toBeInTheDocument();
  });

  it("shows Show hidden types toggle", async () => {
    renderMetamodel();
    expect(screen.getByText("Show hidden types")).toBeInTheDocument();
  });

  it("switches to Relation Types tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /^relations$/i }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /new relation/i })).toBeInTheDocument();
    });
  });

  it("shows relation type entries on Relation Types tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /^relations$/i }));

    await waitFor(() => {
      expect(screen.getByText("supports")).toBeInTheDocument();
      expect(screen.getByText("n:m")).toBeInTheDocument();
    });
  });

  it("places Architecture Studio right after Relations in the tab order", async () => {
    renderMetamodel();
    const tabs = screen.getAllByRole("tab").map((el) => el.textContent);
    expect(tabs.indexOf("Architecture Studio")).toBe(tabs.indexOf("Relations") + 1);
  });

  it("switches to Architecture Studio tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /architecture studio/i }));

    await waitFor(() => {
      expect(screen.getByTestId("architecture-studio-tab")).toBeInTheDocument();
    });
  });

  it("opens Card Mapping directly when a dependency review links to Architecture Studio", async () => {
    renderMetamodel("/admin/metamodel?tab=architectureStudio");
    expect(await screen.findByTestId("architecture-studio-tab")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /architecture studio/i })).toHaveAttribute("aria-selected", "true");
  });

  it("switches to Calculations tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /calculations/i }));

    await waitFor(() => {
      expect(screen.getByTestId("calculations-admin")).toBeInTheDocument();
    });
  });

  it("switches to Tags tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /tags/i }));

    await waitFor(() => {
      expect(screen.getByTestId("tags-admin")).toBeInTheDocument();
    });
  });

  it("switches to Metamodel Graph tab", async () => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: /metamodel graph/i }));

    await waitFor(() => {
      expect(screen.getByTestId("metamodel-graph")).toBeInTheDocument();
    });
  });

  it("lists the Lifecycle phases tab directly before the Metamodel Graph", () => {
    renderMetamodel();
    const names = screen.getAllByRole("tab").map((tab) => tab.textContent);
    expect(names).toEqual([
      "Card Types",
      "Relations",
      "Architecture Studio",
      "Calculations",
      "Tags",
      "Lifecycle phases",
      "Metamodel Graph",
      "EA Principles",
      "Regulations",
      "Resources",
    ]);
  });

  it("switches to the Lifecycle phases tab and renders its panel", async () => {
    const help = { phases: { active: { en: "In productive use and fully supported." } } };
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.includes("/settings/lifecycle-phase-help")) return Promise.resolve(help);
      if (path.includes("/metamodel/types")) return Promise.resolve(MOCK_TYPES);
      if (path.includes("/metamodel/relation-types")) return Promise.resolve(MOCK_RELATION_TYPES);
      return Promise.resolve({});
    });
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name: "Lifecycle phases" }));

    expect(await screen.findByText("Lifecycle phase help")).toBeInTheDocument();
    expect(
      await screen.findByDisplayValue("In productive use and fully supported."),
    ).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith(
      "/settings/lifecycle-phase-help",
      expect.anything(),
    );
    expect(screen.queryByTestId("metamodel-graph")).not.toBeInTheDocument();
  });

  const TAB_CONTENT = [
    "calculations-admin",
    "tags-admin",
    "metamodel-graph",
    "principles-admin",
    "regulations-admin",
    "resource-types-admin",
  ];

  function expectOnlyTabContent(testId: string | null) {
    for (const id of TAB_CONTENT) {
      if (id === testId) expect(screen.getByTestId(id)).toBeInTheDocument();
      else expect(screen.queryByTestId(id)).not.toBeInTheDocument();
    }
    // The Lifecycle phases panel belongs to its own tab only.
    expect(screen.queryByText("Lifecycle phase help")).not.toBeInTheDocument();
  }

  it("renders no other tab's content on the Card Types tab", async () => {
    renderMetamodel();
    await waitFor(() => expect(screen.getByText("Application")).toBeInTheDocument());
    expectOnlyTabContent(null);
  });

  it.each([
    ["Metamodel Graph", "metamodel-graph"],
    ["EA Principles", "principles-admin"],
    ["Regulations", "regulations-admin"],
    ["Resources", "resource-types-admin"],
  ])("renders only the %s tab's content when it is selected", async (name, testId) => {
    const user = userEvent.setup();
    renderMetamodel();

    await user.click(screen.getByRole("tab", { name }));

    await waitFor(() => expect(screen.getByTestId(testId)).toBeInTheDocument());
    expectOnlyTabContent(testId);
  });

  it("closes the type drawer and reloads the metamodel once a type was deleted", async () => {
    renderMetamodel();
    await waitFor(() => expect(screen.getByText("Application")).toBeInTheDocument());
    expect(screen.queryByTestId("type-detail-drawer")).not.toBeInTheDocument();
    const callsBefore = vi.mocked(api.get).mock.calls.length;

    fireEvent.click(screen.getByText("Application"));
    expect(screen.getByTestId("type-detail-drawer")).toBeInTheDocument();

    fireEvent.click(screen.getByText("stub-type-deleted"));
    await waitFor(() => {
      expect(screen.queryByTestId("type-detail-drawer")).not.toBeInTheDocument();
      expect(vi.mocked(api.get).mock.calls.length).toBeGreaterThan(callsBefore);
    });
    expect(api.get).toHaveBeenLastCalledWith(expect.stringContaining("/metamodel/relation-types"), expect.objectContaining({ signal: expect.any(AbortSignal) }));
  });

  it("fetches types and relation types on mount", async () => {
    renderMetamodel();

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith("/metamodel/types?include_hidden=true", expect.objectContaining({ signal: expect.any(AbortSignal) }));
      expect(api.get).toHaveBeenCalledWith("/metamodel/relation-types?include_hidden=true", expect.objectContaining({ signal: expect.any(AbortSignal) }));
    });
  });

  it("shows an error and keeps the dialog open when creating a relation type fails", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockRejectedValueOnce(
      new Error("A relation type from 'Application' to 'Objective' already exists."),
    );
    renderMetamodel();

    // Open the create-relation dialog.
    await user.click(screen.getByRole("tab", { name: /^relations$/i }));
    await user.click(await screen.findByRole("button", { name: /new relation/i }));
    expect(await screen.findByText("Create Relation Type")).toBeInTheDocument();

    // Pick source + target types. MUI renders Select as a combobox with an
    // empty accessible name, so select by position: [source, target, cardinality].
    const sourceSelect = screen.getAllByRole("combobox")[0];
    await user.click(sourceSelect);
    await user.click(await screen.findByRole("option", { name: /application/i }));
    const targetSelect = screen.getAllByRole("combobox")[1];
    await user.click(targetSelect);
    await user.click(await screen.findByRole("option", { name: /objective/i }));

    // Provide a valid (lowercase) key and a label so Create is enabled. Set the
    // key directly (selecting the target auto-fills an uppercase key the mock
    // KeyInput rejects, and the controlled fallback fights clear()+type()).
    fireEvent.change(screen.getByTestId("key-input"), { target: { value: "owns" } });
    await user.type(screen.getByRole("textbox", { name: /label \(verb/i }), "owns");

    await user.click(screen.getByRole("button", { name: /^create$/i }));

    // Error surfaces and the dialog stays open (no silent failure).
    expect(await screen.findByText(/already exists/i)).toBeInTheDocument();
    expect(screen.getByText("Create Relation Type")).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledTimes(1);
  });
});

// ---------------------------------------------------------------------------
// Locale-aware relation verbs (#912)
//
// `translations[property][locale]` SHADOWS the raw `label` / `reverse_label`
// columns everywhere relation verbs render (`relationLabel` in
// useResolveLabel.ts), and every seeded relation type carries an `en` entry.
// Editing only the column therefore renamed nothing a user could see.
// ---------------------------------------------------------------------------

describe("MetamodelAdmin — locale-aware relation verbs (#912)", () => {
  // A relation type whose stored English translation has drifted from the
  // column — exactly the state a pre-fix rename left behind.
  const DRIFTED = [
    {
      ...MOCK_RELATION_TYPES[0],
      label: "enables",
      reverse_label: "is enabled by",
      translations: {
        label: { en: "supports", fr: "soutient" },
        reverse_label: { en: "is supported by", fr: "est soutenu par" },
      },
    },
  ];

  function renderDrifted() {
    vi.mocked(useMetamodel).mockReturnValue({
      types: MOCK_TYPES,
      relationTypes: DRIFTED,
      loading: false,
      getType: (key: string) => MOCK_TYPES.find((t) => t.key === key),
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    });
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.includes("/metamodel/types")) return Promise.resolve(MOCK_TYPES);
      if (path.includes("/metamodel/relation-types")) return Promise.resolve(DRIFTED);
      return Promise.resolve({});
    });
    return renderMetamodel();
  }

  async function openEditDialog(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("tab", { name: /^relations$/i }));
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    expect(await screen.findByText("Edit Relation Type")).toBeInTheDocument();
  }

  it("renders the resolved verb in the list, not the raw column", async () => {
    const user = userEvent.setup();
    renderDrifted();

    await user.click(screen.getByRole("tab", { name: /^relations$/i }));

    expect(await screen.findByText("supports")).toBeInTheDocument();
    expect(screen.queryByText("enables")).not.toBeInTheDocument();
  });

  it("seeds the edit dialog from the current locale's translation", async () => {
    const user = userEvent.setup();
    renderDrifted();
    await openEditDialog(user);

    expect(screen.getByRole("textbox", { name: /^Name/ })).toHaveValue("supports");
    expect(screen.getByRole("textbox", { name: /^Reverse Label/ })).toHaveValue(
      "is supported by",
    );
  });

  it("writes a rename to both the column and translations[locale]", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockResolvedValueOnce({});
    renderDrifted();
    await openEditDialog(user);

    const nameField = screen.getByRole("textbox", { name: /^Name/ });
    await user.clear(nameField);
    await user.type(nameField, "consumes");
    await user.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(1));
    const [path, body] = vi.mocked(api.patch).mock.calls[0] as [
      string,
      { label: string; translations: Record<string, Record<string, string>> },
    ];
    expect(path).toBe("/metamodel/relation-types/app_to_objective");
    expect(body.label).toBe("consumes");
    // The English translation moves with the column; other locales survive.
    expect(body.translations.label).toEqual({ en: "consumes", fr: "soutient" });
    expect(body.translations.reverse_label).toEqual({
      en: "is supported by",
      fr: "est soutenu par",
    });
  });

  it("never sends translations: null (the column is NOT NULL)", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockResolvedValueOnce({});
    renderMetamodel(); // stock mock — no translations at all

    await user.click(screen.getByRole("tab", { name: /^relations$/i }));
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await screen.findByText("Edit Relation Type");
    await user.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(1));
    const body = vi.mocked(api.patch).mock.calls[0][1] as { translations: unknown };
    expect(body.translations).not.toBeNull();
  });
});

describe("MetamodelAdmin — palette availability", () => {
  it.each([
    { name: "unresolved module flag", archimateLoaded: false, archimateEnabled: false },
    { name: "failed module flag fetch", archimateLoaded: true, archimateEnabled: false },
    { name: "loaded false module flag", archimateLoaded: true, archimateEnabled: false },
  ])("hides presets and shape commands with $name, keeps ordinary colour editing", async (flag) => {
    const spy = vi
      .spyOn(archimateFlag, "useArchimateEnabled")
      .mockReturnValue({ ...flag, invalidateArchimate: vi.fn() });
    try {
      const user = userEvent.setup();
      renderMetamodel();
      await screen.findByText("Application");
      expect(screen.queryByRole("button", { name: /More$/ })).not.toBeInTheDocument();
      expect(screen.queryByText("Apply ArchiMate colours")).not.toBeInTheDocument();
      expect(screen.queryByText("Restore default colours")).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: /New Type/i }));
      const dialog = await screen.findByRole("dialog");
      expect(
        within(dialog).queryByRole("combobox", { name: "ArchiMate shape" }),
      ).not.toBeInTheDocument();
      fireEvent.change(within(dialog).getByTestId("color-picker"), {
        target: { value: "#456789" },
      });
      await user.type(within(dialog).getByTestId("key-input"), "widget");
      await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Widget");
      await user.click(within(dialog).getByRole("button", { name: "Create" }));
      await waitFor(() =>
        expect(api.post).toHaveBeenCalledWith(
          "/metamodel/types",
          expect.objectContaining({ color: "#456789" }),
        ),
      );
      expect(vi.mocked(api.post).mock.calls[0][1]).not.toHaveProperty("archimate_shape_choice");
    } finally {
      spy.mockRestore();
    }
  });
  it.each(["registry", "scopes"])(
    "requires retry after failed %s read instead of offering an empty batch",
    async (failure) => {
      invalidateArchimateEnabled(true);
      vi.mocked(api.get).mockImplementation((path) =>
        path.includes(failure === "registry" ? "enterprise-objects" : "archimate-ldv/scopes")
          ? Promise.reject(new Error("offline"))
          : serveNativeTypeCreate(path),
      );
      const user = userEvent.setup();
      renderMetamodel();
      await user.click(await screen.findByRole("button", { name: /More$/ }));
      await user.click(screen.getByRole("menuitem", { name: "Apply ArchiMate colours" }));
      expect(
        await screen.findByText(
          "Unable to refresh current types and shape mappings. Retry before applying colours.",
        ),
      ).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Apply to 0 types" })).toBeDisabled();
      expect(screen.queryByText("All types already use these colours.")).not.toBeInTheDocument();
      expect(api.patch).not.toHaveBeenCalled();
      expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled();
    },
  );
  it("resolves native type-wide scopes, includes hidden types and skips subtype-only, ambiguous and unmapped rows", async () => {
    invalidateArchimateEnabled(true);
    const types = [
      ...MOCK_TYPES,
      { ...MOCK_TYPES[0], key: "Hidden", label: "Hidden widget", is_hidden: true },
      { ...MOCK_TYPES[0], key: "Ambiguous", label: "Ambiguous widget" },
      { ...MOCK_TYPES[0], key: "NoMapping", label: "No mapping" },
    ];
    const scope = (key: string, subtype: string | null, elements: string[]) => ({
      card_type_key: key,
      card_subtype_key: subtype,
      default_mapping_id: null,
      candidates: elements.map((element_type, index) => ({
        mapping_id: `${key}-${index}`,
        element_type,
      })),
    });
    const scopes = [
      scope("Application", null, ["Equipment"]),
      scope("Hidden", null, ["Location"]),
      scope("Objective", "only-subtype", ["Goal"]),
      scope("Ambiguous", null, ["Device", "Node"]),
    ];
    vi.mocked(api.get).mockImplementation((path) => {
      if (path.includes("/metamodel/types")) return Promise.resolve(types);
      if (path.includes("archimate-ldv/scopes")) return Promise.resolve(scopes);
      return serveNativeTypeCreate(path);
    });
    const user = userEvent.setup();
    renderMetamodel();
    await user.click(await screen.findByRole("button", { name: /More$/ }));
    await user.click(screen.getByRole("menuitem", { name: "Apply ArchiMate colours" }));
    const list = await screen.findByRole("list", { name: "Colour changes" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).getByText("Hidden widget")).toBeInTheDocument();
    expect(within(list).getByText("Hidden")).toBeInTheDocument();
    expect(within(list).getByText("Physical → Technology")).toBeInTheDocument();
    expect(screen.getByText("3 types skipped: no resolved type-wide shape.")).toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.patch).not.toHaveBeenCalled();
  });
});

it.each(["/metamodel/types", "/metamodel/relation-types"])("blocks palette after initial %s failure and retries all metamodel reads",async(failure)=>{
 invalidateArchimateEnabled(true);
 let fail=true;
 vi.mocked(api.get).mockImplementation(path=>{
  if(fail&&path.startsWith(failure)) return Promise.reject(new Error("offline"));
  if(path.includes("archimate-ldv/scopes")) return Promise.resolve([{card_type_key:"Application",card_subtype_key:null,default_mapping_id:null,candidates:[{mapping_id:"app",element_type:"DataObject"}]}]);
  return serveNativeTypeCreate(path);
 });
 const user=userEvent.setup();renderMetamodel();
 await user.click(await screen.findByRole("button",{name:/More$/}));
 await user.click(screen.getByRole("menuitem",{name:"Apply ArchiMate colours"}));
 expect(await screen.findByText("Unable to refresh current types and shape mappings. Retry before applying colours.")).toBeInTheDocument();
 expect(screen.queryByText("Nothing to change: every card type already has this colour.")).not.toBeInTheDocument();
 expect(screen.getByRole("button",{name:"Apply to 0 types"})).toBeDisabled();
 fail=false;
 const beforeTypes=vi.mocked(api.get).mock.calls.filter(([path])=>path.startsWith("/metamodel/types")).length;
 const beforeRelations=vi.mocked(api.get).mock.calls.filter(([path])=>path.startsWith("/metamodel/relation-types")).length;
 await user.click(screen.getByRole("button",{name:"Retry"}));
 const list=await screen.findByRole("list",{name:"Colour changes"});
 expect(within(list).getByRole("img", { name: "Application: current colour" })).toHaveAttribute("title", "#0f7eb5");
 expect(vi.mocked(api.get).mock.calls.filter(([path])=>path.startsWith("/metamodel/types"))).toHaveLength(beforeTypes+1);
 expect(vi.mocked(api.get).mock.calls.filter(([path])=>path.startsWith("/metamodel/relation-types"))).toHaveLength(beforeRelations+1);
 expect(screen.getByRole("button",{name:"Apply to 1 type"})).toBeEnabled();
 expect(api.patch).not.toHaveBeenCalled();
});
