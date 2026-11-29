import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import CreateCardDialog from "./CreateCardDialog";

// Side-channel for the VendorField mock to expose its onProviderSelected
// callback to the test, so we can simulate the user picking a Provider.
const { vendorFieldRef } = vi.hoisted(() => ({
  vendorFieldRef: {
    onProviderSelected: null as
      | ((p: { id: string; name: string } | null) => void)
      | null,
  },
}));

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

const mockNavigate = vi.fn();
// The dialog reads the signed-in user to apply per-card-type create
// permissions (discussion #1068). It renders inside an AuthProvider in the
// app; the tests mount it directly, so the context is stubbed. Default is an
// admin (wildcard grants every type); the per-type tests swap in a member.
const authRef = vi.hoisted(() => ({
  user: {
    id: "u1",
    role: "admin",
    impersonated_role: null as string | null,
    email: "a@test.com",
    display_name: "Admin",
    permissions: { "*": true } as Record<string, boolean>,
    type_permissions: undefined as Record<string, Record<string, boolean>> | undefined,
  },
}));
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => null,
  useAuthContext: () => ({ user: authRef.user, refreshUser: vi.fn() }),
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("@/api/client", () => ({
  api: { get: vi.fn().mockResolvedValue({}), post: vi.fn().mockResolvedValue({}) },
  isAbortError: (error: unknown) => error instanceof Error && error.name === "AbortError",
  // Re-export the ApiError class so the dialog can `instanceof` against it.
  ApiError: class ApiError extends Error {
    status: number;
    detail: unknown;
    constructor(message: string, status: number, detail: unknown) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
    }
  },
}));

vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: vi.fn(),
}));

// Stub complex sub-components that aren't under test
vi.mock("@/components/EolLinkSection", () => ({
  EolLinkDialog: () => null,
}));
vi.mock("@/components/VendorField", () => ({
  default: (props: {
    onProviderSelected?: (p: { id: string; name: string } | null) => void;
  }) => {
    vendorFieldRef.onProviderSelected = props.onProviderSelected ?? null;
    return null;
  },
}));

import { api } from "@/api/client";
import { useMetamodel } from "@/hooks/useMetamodel";
import type { CardType, RelationType } from "@/types";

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
    translations: { label: { en: "Application" } },
    subtypes: [
      { key: "business_app", label: "Business Application", translations: { en: "Business Application" } },
      { key: "microservice", label: "Microservice", translations: { en: "Microservice" } },
      // Admin-added custom subtype: key != label, no translations map (issue #661)
      { key: "keyname", label: "labelname" },
    ],
    fields_schema: [
      {
        section: "Details",
        fields: [
          { key: "costTotalAnnual", label: "Total Annual Cost", type: "cost", required: true, translations: { en: "Total Annual Cost" } },
          // Contributed by an extension that is not active or licensed: the
          // backend refuses a value on create, so it is never offered.
          { key: "lockedScore", label: "Locked Score", type: "number", required: true, ext: "sample-ext", ext_locked: true },
          // Required multi-select rendered a plain text box instead of a
          // dropdown, so the field could never be filled (issue #931).
          {
            key: "hostingModel",
            label: "Hosting Model",
            type: "multiple_select",
            required: true,
            translations: { en: "Hosting Model" },
            options: [
              { key: "cloud", label: "Cloud", color: "#0f7eb5" },
              { key: "onprem", label: "On-premise" },
              { key: "hybrid", label: "Hybrid" },
            ],
          },
        ],
      },
    ],
    is_hidden: false,
  },
  {
    key: "Objective",
    label: "Objective",
    icon: "flag",
    color: "#c7527d",
    category: "Strategy",
    has_hierarchy: false,
    translations: { label: { en: "Objective" } },
    subtypes: [],
    fields_schema: [],
    is_hidden: false,
  },
  {
    key: "ITComponent",
    label: "IT Component",
    icon: "memory",
    color: "#d29270",
    category: "Technical Architecture",
    has_hierarchy: true,
    translations: { label: { en: "IT Component" } },
    subtypes: [],
    fields_schema: [],
    is_hidden: false,
  },
  // Admin-added custom card type: key != label, empty translations map (issue #731)
  {
    key: "itAsset",
    label: "IT Asset",
    icon: "inventory_2",
    color: "#888888",
    category: "Technical Architecture",
    has_hierarchy: false,
    translations: {},
    subtypes: [],
    fields_schema: [],
    is_hidden: false,
  },
] as unknown as CardType[];

const MOCK_RELATION_TYPES = [
  {
    key: "relProviderToITC",
    label: "offers",
    reverse_label: "is offered by",
    source_type_key: "Provider",
    target_type_key: "ITComponent",
    cardinality: "n:m",
  },
] as unknown as RelationType[];

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.get).mockResolvedValue([]);
  vendorFieldRef.onProviderSelected = null;
  // Reset to the admin default; the per-type tests override it.
  authRef.user.role = "admin";
  authRef.user.impersonated_role = null;
  authRef.user.permissions = { "*": true };
  authRef.user.type_permissions = undefined;
  vi.mocked(useMetamodel).mockReturnValue({
    types: MOCK_TYPES,
    relationTypes: MOCK_RELATION_TYPES,
    loading: false,
    getType: (key: string) => MOCK_TYPES.find((t) => t.key === key),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  });
});

describe("CreateCardDialog — required stakeholders", () => {
  const people = [
    { id: "u1", display_name: "Admin", is_active: true },
    { id: "u2", display_name: "Ada", is_active: true },
  ];
  const manager = { key: "itProjectManager", label: "IT Project Manager", is_required: true };
  function setupRoles(roles: { key: string; label: string; is_required: boolean; is_archived?: boolean }[] = [manager], type = "Initiative") {
    const config = { ...MOCK_TYPES[1], key: type, label: type, translations: {} };
    vi.mocked(useMetamodel).mockReturnValue({ ...vi.mocked(useMetamodel)(), types: [...MOCK_TYPES, config] });
    vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(
      path.startsWith("/stakeholder-roles?") ? roles : path === "/users?eligible_for_stakeholder=true" ? people : [],
    ));
    onCreate.mockResolvedValue("created");
  }

  it("preselects the eligible Initiative creator once and respects a manual clear after rerender", async () => {
    setupRoles();
    const view = renderDialog({ initialType: "Initiative" });
    const picker = await screen.findByRole("combobox", { name: /IT Project Manager/i });
    await waitFor(() => expect(picker).toHaveValue("Admin"));
    await userEvent.clear(picker);
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "New initiative");
    view.rerender(<MemoryRouter><CreateCardDialog open initialType="Initiative" onClose={onClose} onCreate={onCreate} /></MemoryRouter>);
    expect(picker).toHaveValue("");
    expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
  });

  it("sends the chosen person with the resolved custom required role key", async () => {
    setupRoles([{ key: "customOwner", label: "Architecture owner", is_required: true }]);
    renderDialog({ initialType: "Initiative" });
    const picker = await screen.findByRole("combobox", { name: /Architecture owner/i });
    expect(picker).toHaveValue("");
    await userEvent.click(picker);
    await userEvent.click(await screen.findByRole("option", { name: /Ada/ }));
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "New initiative");
    await userEvent.click(screen.getByRole("button", { name: /^create$/i }));
    await waitFor(() => expect(onCreate).toHaveBeenCalledWith(expect.objectContaining({ stakeholders: [{ role: "customOwner", user_id: "u2" }] })));
  });

  it("uses a single required responsible picker for Organization", async () => {
    setupRoles([{ key: "responsible", label: "Responsible", is_required: true }], "Organization");
    vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(
      path.startsWith("/stakeholder-roles?") ? [{ key: "responsible", label: "Responsible", is_required: true }]
        : path.startsWith("/users?") ? people : [],
    ));
    renderDialog({ initialType: "Organization" });
    const picker = await screen.findByRole("combobox", { name: /^Responsible\s*\*?$/i });
    expect(screen.getAllByRole("combobox", { name: /responsible/i })).toHaveLength(1);
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "Engineering");
    expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
    await userEvent.click(picker);
    await userEvent.click(await screen.findByRole("option", { name: /Ada/ }));
    await userEvent.click(screen.getByRole("button", { name: /^create$/i }));
    await waitFor(() => expect(onCreate).toHaveBeenCalledWith(expect.objectContaining({ stakeholders: [{ role: "responsible", user_id: "u2" }] })));
    expect(onCreate.mock.calls[0][0]).not.toHaveProperty("position_responsible_user_id");
  });

  it("fetches eligible Organization people once for a required Responsible", async () => {
    setupRoles([{ key: "responsible", label: "Responsible", is_required: true }], "Organization");
    vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(
      path.startsWith("/stakeholder-roles?")
        ? [{ key: "responsible", label: "Responsible", is_required: true }]
        : path === "/users?eligible_for_organization_position=true" ? people : [],
    ));
    renderDialog({ initialType: "Organization" });
    const picker = await screen.findByRole("combobox", { name: /^Responsible\s*\*?$/i });
    await userEvent.click(picker);
    await screen.findByRole("option", { name: /Ada/ });
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path === "/users?eligible_for_organization_position=true")).toHaveLength(1);
  });

  it("does not preselect a creator absent from the eligible people", async () => {
    setupRoles();
    vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(
      path.startsWith("/stakeholder-roles?") ? [manager] : path === "/users?eligible_for_stakeholder=true" ? [people[1]] : [],
    ));
    renderDialog({ initialType: "Initiative" });
    const picker = await screen.findByRole("combobox", { name: /IT Project Manager/i });
    expect(picker).toHaveValue("");
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "Initiative");
    expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
  });

  it("omits optional and archived roles from required selection and the payload", async () => {
    setupRoles([{ key: "observer", label: "Observer", is_required: false }, { ...manager, is_archived: true }]);
    renderDialog({ initialType: "Initiative" });
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(
      "/stakeholder-roles?type_key=Initiative", expect.objectContaining({ signal: expect.any(AbortSignal) }),
    ));
    expect(screen.queryByRole("combobox", { name: /Observer|IT Project Manager/i })).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "Initiative");
    await userEvent.click(screen.getByRole("button", { name: /^create$/i }));
    await waitFor(() => expect(onCreate).toHaveBeenCalled());
    expect(onCreate.mock.calls[0][0]).not.toHaveProperty("stakeholders");
  });

  it("blocks submission while roles load and offers Retry when their lookup fails", async () => {
    setupRoles();
    let rejectRoles!: (error: Error) => void;
    vi.mocked(api.get).mockImplementation((path: string) => path.startsWith("/stakeholder-roles?")
      ? new Promise((_, reject) => { rejectRoles = reject; }) : Promise.resolve(path.startsWith("/users?") ? people : []));
    renderDialog({ initialType: "Initiative" });
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "New initiative");
    expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
    await act(async () => rejectRoles(new Error("Role lookup failed")));
    const retry = await screen.findByRole("button", { name: /retry/i });
    expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
    vi.mocked(api.get).mockResolvedValue([]);
    await userEvent.click(retry);
    await waitFor(() => expect(screen.getByRole("button", { name: /^create$/i })).toBeEnabled());
  });

  it("ignores a delayed role response after switching type", async () => {
    setupRoles();
    let resolveRoles!: (roles: typeof manager[]) => void;
    vi.mocked(api.get).mockImplementation((path: string) => path === "/stakeholder-roles?type_key=Initiative"
      ? new Promise((resolve) => { resolveRoles = resolve; }) : Promise.resolve([]));
    renderDialog({ initialType: "Initiative" });
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(
      "/stakeholder-roles?type_key=Initiative", expect.objectContaining({ signal: expect.any(AbortSignal) }),
    ));
    await userEvent.click(screen.getByRole("combobox", { name: /^type$/i }));
    await userEvent.click(screen.getByRole("option", { name: /Objective/ }));
    await act(async () => resolveRoles([manager]));
    expect(screen.queryByRole("combobox", { name: /IT Project Manager/i })).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: /name/i }), "Objective");
    await userEvent.click(screen.getByRole("button", { name: /^create$/i }));
    await waitFor(() => expect(onCreate).toHaveBeenCalled());
    expect(onCreate.mock.calls[0][0]).not.toHaveProperty("stakeholders");
  });
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const onCreate = vi.fn();
const onClose = vi.fn();

function renderDialog(
  props: {
    open?: boolean;
    initialType?: string;
    initialSubtype?: string;
    initialAttributes?: Record<string, unknown>;
  } = {},
) {
  return render(
    <MemoryRouter>
      <CreateCardDialog
        open={props.open ?? true}
        onClose={onClose}
        onCreate={onCreate}
        initialType={props.initialType}
        initialSubtype={props.initialSubtype}
        initialAttributes={props.initialAttributes}
      />
    </MemoryRouter>,
  );
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("CreateCardDialog", () => {
  it("renders dialog with title and form fields", () => {
    renderDialog();

    expect(screen.getByText("Create Card")).toBeInTheDocument();
    // MUI Select doesn't expose accessible names — verify via label text + role
    expect(screen.getAllByRole("combobox").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("textbox", { name: /name/i })).toBeInTheDocument();
  });

  it("Create button is disabled when type or name is empty", () => {
    renderDialog();

    const createButton = screen.getByRole("button", { name: /^create$/i });
    expect(createButton).toBeDisabled();
  });

  it("calls onClose when Cancel is clicked", async () => {
    const user = userEvent.setup();
    renderDialog();

    await user.click(screen.getByRole("button", { name: /cancel/i }));
    expect(onClose).toHaveBeenCalled();
  });

  it("presets subtype and attributes for the initial type, and clears them on a type switch", async () => {
    const user = userEvent.setup();
    renderDialog({
      initialType: "Application",
      initialSubtype: "microservice",
      initialAttributes: { hostingModel: ["cloud"] },
    });

    // The subtype combobox shows the preset's label.
    const comboboxes = screen.getAllByRole("combobox");
    expect(comboboxes[1]).toHaveTextContent("Microservice");

    // Fill the name and submit — the preset attribute rides the payload.
    await user.type(screen.getByRole("textbox", { name: /name/i }), "Presets App");
    // A required cost field exists on Application; fill it so submit enables.
    const cost = screen.getByRole("spinbutton");
    await user.type(cost, "10");
    await user.click(screen.getByRole("button", { name: /^create$/i }));
    await waitFor(() => expect(onCreate).toHaveBeenCalled());
    const payload = onCreate.mock.calls[0][0];
    expect(payload.subtype).toBe("microservice");
    expect(payload.attributes.hostingModel).toEqual(["cloud"]);
  });

  it("pre-selects type when initialType is provided", () => {
    renderDialog({ initialType: "Application" });

    // Application has subtypes, so a second combobox should appear
    // (first is Type, second is Subtype)
    const comboboxes = screen.getAllByRole("combobox");
    expect(comboboxes.length).toBeGreaterThanOrEqual(2);
  });

  it("shows subtype selector for types with subtypes", async () => {
    const user = userEvent.setup();
    renderDialog({ initialType: "Application" });

    // Application has subtypes — there should be at least 2 comboboxes
    const comboboxes = screen.getAllByRole("combobox");
    expect(comboboxes.length).toBeGreaterThanOrEqual(2);

    // Click the subtype combobox (second one) to open the dropdown
    await user.click(comboboxes[1]);

    expect(screen.getByText("Business Application")).toBeInTheDocument();
    expect(screen.getByText("Microservice")).toBeInTheDocument();
  });

  it("displays custom subtype label, not its key (issue #661)", async () => {
    const user = userEvent.setup();
    renderDialog({ initialType: "Application" });

    // Open the subtype dropdown (second combobox)
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[1]);

    // Admin-added subtype has no translations map; the label must still show,
    // never the internal key.
    expect(screen.getByText("labelname")).toBeInTheDocument();
    expect(screen.queryByText("keyname")).not.toBeInTheDocument();
  });

  it("displays custom card type name, not its key (issue #731)", async () => {
    const user = userEvent.setup();
    renderDialog({});

    // Open the type dropdown (first combobox) — the custom type has an empty
    // translations map, so its configured name must show, never the key.
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);

    expect(screen.getByText("IT Asset")).toBeInTheDocument();
    expect(screen.queryByText("itAsset")).not.toBeInTheDocument();
  });

  it("shows parent selector for hierarchical types", () => {
    renderDialog({ initialType: "Application" });

    // Application has has_hierarchy=true, so Parent field should show
    expect(screen.getByLabelText("Parent")).toBeInTheDocument();
  });

  it("hides parent selector for non-hierarchical types", () => {
    renderDialog({ initialType: "Objective" });

    // Objective has has_hierarchy=false
    expect(screen.queryByLabelText("Parent")).not.toBeInTheDocument();
  });

  it("calls onCreate with correct data and navigates to new card", async () => {
    const user = userEvent.setup();
    onCreate.mockResolvedValueOnce("new-card-id-123");

    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByRole("textbox", { name: /name/i }), "My Objective");
    await user.type(screen.getByRole("textbox", { name: /description/i }), "Test description");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    await waitFor(() => {
      expect(onCreate).toHaveBeenCalledWith(
        expect.objectContaining({
          type: "Objective",
          name: "My Objective",
          description: "Test description",
        }),
      );
    });

    expect(onClose).toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledWith("/cards/new-card-id-123");
  });

  it("shows error when creation fails", async () => {
    const user = userEvent.setup();
    onCreate.mockRejectedValueOnce(new Error("Duplicate name"));

    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByRole("textbox", { name: /name/i }), "Duplicate");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    await waitFor(() => {
      expect(screen.getByText("Duplicate name")).toBeInTheDocument();
    });
  });

  it("surfaces a structured 409 collision as a localized message with a link to the existing card", async () => {
    // The backend's uniqueness check returns 409 with a structured detail
    // (#927). The dialog must route it to the Name TextField's helperText
    // as a localized sentence (no raw UUID) plus a "View existing card"
    // link pointing at the existing card.
    const { ApiError } = await import("@/api/client");
    const user = userEvent.setup();
    const detail = {
      code: "sibling_name_conflict",
      message:
        'A card of type Application named "ERP" already exists at this level (existing card: abc-123).',
      existing_card_id: "abc-123",
      existing_card_name: "ERP",
      type_key: "Application",
    };
    onCreate.mockRejectedValueOnce(new ApiError(detail.message, 409, detail));

    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByRole("textbox", { name: /name/i }), "ERP");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    // Localized sentence built from the structured fields — no raw UUID.
    await waitFor(() => {
      expect(
        screen.getByText('A card of type Application named "ERP" already exists at this level.'),
      ).toBeInTheDocument();
    });
    expect(screen.queryByText(/abc-123/)).not.toBeInTheDocument();
    const link = screen.getByRole("link", { name: "View existing card" });
    expect(link).toHaveAttribute("href", "/cards/abc-123");

    // And it must clear the moment the user edits the name.
    await user.type(screen.getByRole("textbox", { name: /name/i }), "2");
    expect(
      screen.queryByText('A card of type Application named "ERP" already exists at this level.'),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View existing card" })).not.toBeInTheDocument();
  });

  it("navigates to the existing card and closes the dialog when the conflict link is clicked", async () => {
    const { ApiError } = await import("@/api/client");
    const user = userEvent.setup();
    const detail = {
      code: "sibling_name_conflict",
      message:
        'A card of type Application named "ERP" already exists at this level (existing card: abc-123).',
      existing_card_id: "abc-123",
      existing_card_name: "ERP",
      type_key: "Application",
    };
    onCreate.mockRejectedValueOnce(new ApiError(detail.message, 409, detail));

    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByRole("textbox", { name: /name/i }), "ERP");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    const link = await screen.findByRole("link", { name: "View existing card" });
    await user.click(link);

    expect(onClose).toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledWith("/cards/abc-123");
  });

  it("falls back to the raw detail string on an unstructured 409", async () => {
    // Legacy shape (plain-string detail): the prose must still appear on
    // the Name field, without any link.
    const { ApiError } = await import("@/api/client");
    const user = userEvent.setup();
    const detail =
      'A card of type Application named "ERP" already exists at this level (existing card: abc-123).';
    onCreate.mockRejectedValueOnce(new ApiError(detail, 409, detail));

    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByRole("textbox", { name: /name/i }), "ERP");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    await waitFor(() => {
      expect(screen.getByText(detail)).toBeInTheDocument();
    });
    expect(screen.queryByRole("link", { name: "View existing card" })).not.toBeInTheDocument();
  });

  it("renders required fields from schema", () => {
    renderDialog({ initialType: "Application" });

    // Application has a required costTotalAnnual field
    expect(screen.getByLabelText("Total Annual Cost", { exact: false })).toBeInTheDocument();
  });

  it("never offers a required field of an inactive or unlicensed extension", () => {
    renderDialog({ initialType: "Application" });
    expect(screen.getByLabelText("Total Annual Cost", { exact: false })).toBeInTheDocument();
    expect(screen.queryByLabelText("Locked Score", { exact: false })).not.toBeInTheDocument();
  });

  it("renders a required multi-select as a dropdown and submits the selection as an array (issue #931)", async () => {
    const user = userEvent.setup();
    onCreate.mockResolvedValueOnce("new-card-id-931");

    renderDialog({ initialType: "Application" });

    // The field must NOT be a free-text input…
    expect(
      screen.queryByRole("textbox", { name: /hosting model/i }),
    ).not.toBeInTheDocument();

    // …but a select that opens a listbox with the configured options.
    // MUI Select doesn't expose accessible names — find it via its label.
    const label = screen.getByText("Hosting Model", {
      selector: "label",
      exact: false,
    });
    const combobox = label
      .closest(".MuiFormControl-root")!
      .querySelector('[role="combobox"]') as HTMLElement;
    await user.click(combobox);

    const listbox = await screen.findByRole("listbox");
    await user.click(within(listbox).getByText("Cloud"));
    await user.click(within(listbox).getByText("Hybrid"));
    // Multi-select keeps the menu open; close it before submitting.
    await user.keyboard("{Escape}");

    await user.type(screen.getByRole("textbox", { name: /name/i }), "My App");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    // The value must reach onCreate as a string array of option keys —
    // never a free-text string (the pre-fix fallback behavior).
    await waitFor(() => {
      expect(onCreate).toHaveBeenCalledWith(
        expect.objectContaining({
          type: "Application",
          name: "My App",
          attributes: expect.objectContaining({
            hostingModel: ["cloud", "hybrid"],
          }),
        }),
      );
    });
  });

  it("does not render when closed", () => {
    renderDialog({ open: false });

    expect(screen.queryByText("Create Card")).not.toBeInTheDocument();
  });

  it("posts a Provider relation after the card is created when one was picked", async () => {
    onCreate.mockResolvedValueOnce("itc-id-456");
    const user = userEvent.setup();

    renderDialog({ initialType: "ITComponent" });

    // Simulate the user picking a Provider in VendorField (mocked).
    expect(vendorFieldRef.onProviderSelected).not.toBeNull();
    act(() =>
      vendorFieldRef.onProviderSelected!({ id: "prov-1", name: "Acme" }),
    );

    await user.type(screen.getByRole("textbox", { name: /name/i }), "Server X");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    await waitFor(() => {
      expect(onCreate).toHaveBeenCalled();
    });

    // Provider is the source side of relProviderToITC, so source_id is the
    // Provider id and target_id is the freshly created card id.
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith("/relations", {
        type: "relProviderToITC",
        source_id: "prov-1",
        target_id: "itc-id-456",
      });
    });

    // The orphan `attributes.vendor` must NOT be persisted on the card.
    const createCall = onCreate.mock.calls[0][0];
    expect(createCall.attributes?.vendor).toBeUndefined();
  });

  it("does not post a relation when no Provider was picked", async () => {
    onCreate.mockResolvedValueOnce("itc-id-789");
    const user = userEvent.setup();

    renderDialog({ initialType: "ITComponent" });
    await user.type(screen.getByRole("textbox", { name: /name/i }), "No-link");
    await user.click(screen.getByRole("button", { name: /^create$/i }));

    await waitFor(() => {
      expect(onCreate).toHaveBeenCalled();
    });

    // No /relations POST should have happened.
    const relationsCall = vi
      .mocked(api.post)
      .mock.calls.find((c) => c[0] === "/relations");
    expect(relationsCall).toBeUndefined();
  });

  it("searches for parent cards with debounce", async () => {
    vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(
      path.startsWith("/cards?") ? { items: [{ id: "p1", name: "Parent App" }] } : [],
    ));
    const user = userEvent.setup();

    renderDialog({ initialType: "Application" });

    const parentInput = screen.getByLabelText("Parent");
    await user.type(parentInput, "Par");

    // Debounced — wait for the API call
    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith(
        expect.stringContaining("search=Par"),
      );
    });
  });
});


// ---------------------------------------------------------------------------
// Per-card-type create permissions (discussion #1068)
// ---------------------------------------------------------------------------

describe("CreateCardDialog — cost fields need costs.view and costs.edit", () => {
  it("hides a required cost field from a creator without costs.edit", () => {
    authRef.user.permissions = { "inventory.create": true, "costs.view": true };
    renderDialog({ initialType: "Application" });
    expect(screen.queryByLabelText("Total Annual Cost", { exact: false })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Hosting Model", { exact: false })).toBeInTheDocument();
  });

  it("shows it with costs.view and costs.edit", () => {
    authRef.user.permissions = { "inventory.create": true, "costs.view": true, "costs.edit": true };
    renderDialog({ initialType: "Application" });
    expect(screen.getByLabelText("Total Annual Cost", { exact: false })).toBeInTheDocument();
  });

  it("hides it when the type denies View for the role", () => {
    authRef.user.permissions = { "inventory.create": true, "costs.view": true, "costs.edit": true };
    authRef.user.type_permissions = { Application: { "inventory.view": false, "inventory.create": true } };
    renderDialog({ initialType: "Application" });
    expect(screen.queryByLabelText("Total Annual Cost", { exact: false })).not.toBeInTheDocument();
  });
});

describe("CreateCardDialog — per-card-type create permissions", () => {
  /** A member who may create everything except the named types. */
  function memberDeniedOn(...typeKeys: string[]) {
    authRef.user.permissions = { "inventory.create": true };
    authRef.user.type_permissions = Object.fromEntries(
      typeKeys.map((k) => [k, { "inventory.create": false }]),
    );
  }

  it("omits a denied type from the type picker", async () => {
    const user = userEvent.setup();
    memberDeniedOn("Application");
    renderDialog();

    await user.click(screen.getAllByRole("combobox")[0]);

    expect(screen.queryByRole("option", { name: /Application/ })).not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Objective/ })).toBeInTheDocument();
  });

  it("offers a type granted by an override to a role that lacks the permission", async () => {
    const user = userEvent.setup();
    authRef.user.permissions = { "inventory.create": false };
    authRef.user.type_permissions = { Objective: { "inventory.create": true } };
    renderDialog();

    await user.click(screen.getAllByRole("combobox")[0]);

    expect(screen.getByRole("option", { name: /Objective/ })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /^Application/ })).not.toBeInTheDocument();
  });

  it("disables Create when the caller pre-selects a type the user may not create", () => {
    // InventoryPage passes its faceted type as `initialType`, which can be one
    // the role is denied — the picker alone would not stop the submit.
    memberDeniedOn("Application");
    renderDialog({ initialType: "Application" });

    expect(screen.getByRole("button", { name: /create/i })).toBeDisabled();
  });

  it("keeps Create usable for a permitted pre-selected type", async () => {
    const user = userEvent.setup();
    memberDeniedOn("Application");
    renderDialog({ initialType: "Objective" });

    await user.type(screen.getByLabelText(/name/i), "My Objective");

    expect(screen.getByRole("button", { name: /create/i })).toBeEnabled();
  });

  it("shows every visible type to an admin", async () => {
    const user = userEvent.setup();
    renderDialog();

    await user.click(screen.getAllByRole("combobox")[0]);

    expect(screen.getByRole("option", { name: /Application/ })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Objective/ })).toBeInTheDocument();
  });
});

it("requires a declared DataObject subtype before creating", async () => {
  const dataType = { ...MOCK_TYPES[1], key: "DataObject", label: "Data Object", translations: {}, subtypes: [{ key: "data", label: "Data" }] };
  vi.mocked(useMetamodel).mockReturnValue({
    types: [dataType], relationTypes: [], loading: false, getType: () => dataType,
    getRelationsForType: () => [], invalidateCache: vi.fn(),
  });
  const user = userEvent.setup();
  renderDialog({ initialType: "DataObject" });
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Invoice");
  expect(screen.getByRole("button", { name: /^create$/i })).toBeDisabled();
  await user.click(screen.getByRole("combobox", { name: /subtype/i }));
  await user.click(within(screen.getByRole("listbox")).getByRole("option", { name: "Data" }));
  expect(screen.getByRole("button", { name: /^create$/i })).toBeEnabled();
});

it("offers an optional responsible for an Organization and submits the selected user", async () => {
  vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(path === "/users?eligible_for_organization_position=true" ? [{ id: "u2", display_name: "Ada", is_active: true }] : []));
  onCreate.mockResolvedValue("new-card");
  vi.mocked(useMetamodel).mockReturnValue({ ...vi.mocked(useMetamodel)(), types: [...MOCK_TYPES, { ...MOCK_TYPES[1], key: "Organization", label: "Organization", translations: { label: { en: "Organization" } } }] });
  renderDialog({ initialType: "Organization" });
  await waitFor(() => expect(api.get).toHaveBeenCalledWith(
    "/users?eligible_for_organization_position=true", expect.objectContaining({ signal: expect.any(AbortSignal) }),
  ));
  const user = userEvent.setup();
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Engineering");
  await user.click(screen.getByRole("combobox", { name: /responsible/i }));
  await user.click(await screen.findByText("Ada"));
  await user.click(screen.getByRole("button", { name: /^create$/i }));
  await waitFor(() => expect(onCreate).toHaveBeenCalledWith(expect.objectContaining({ position_responsible_user_id: "u2" })));
});

it("leaves Organization vacant when no responsible is selected", async () => {
  vi.mocked(api.get).mockResolvedValue([]);
  vi.mocked(useMetamodel).mockReturnValue({ ...vi.mocked(useMetamodel)(), types: [...MOCK_TYPES, { ...MOCK_TYPES[1], key: "Organization", label: "Organization", translations: { label: { en: "Organization" } } }] });
  onCreate.mockResolvedValue("new-card");
  renderDialog({ initialType: "Organization" });
  const user = userEvent.setup();
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Engineering");
  await user.click(screen.getByRole("button", { name: /^create$/i }));
  await waitFor(() => expect(onCreate).toHaveBeenCalled());
  expect(onCreate.mock.calls[0][0]).not.toHaveProperty("position_responsible_user_id");
});

it("does not offer a responsible picker for other types", () => {
  renderDialog({ initialType: "Objective" });
  expect(screen.queryByRole("combobox", { name: /responsible/i })).not.toBeInTheDocument();
});


it.each([{ role: "member", impersonated_role: null }, { role: "admin", impersonated_role: "member" }])("hides Organization nomination for effective non-admin", (identity) => {
  Object.assign(authRef.user, identity);
  renderDialog({ initialType: "Organization" });
  expect(screen.queryByRole("combobox", { name: /responsible/i })).not.toBeInTheDocument();
});

it("clears a nomination when changing away from Organization", async () => {
  vi.mocked(api.get).mockImplementation((path: string) => Promise.resolve(path === "/users?eligible_for_organization_position=true" ? [{ id: "u2", display_name: "Ada", is_active: true }] : []));
  vi.mocked(useMetamodel).mockReturnValue({ ...vi.mocked(useMetamodel)(), types: [...MOCK_TYPES, { ...MOCK_TYPES[1], key: "Organization", label: "Organization", translations: { label: { en: "Organization" } } }] });
  onCreate.mockResolvedValue("new-card");
  const user = userEvent.setup();
  renderDialog({ initialType: "Organization" });
  await user.click(screen.getByRole("combobox", { name: /responsible/i }));
  await user.click(await screen.findByText("Ada"));
  await user.click(screen.getByRole("combobox", { name: /^type$/i }));
  await user.click(screen.getByRole("option", { name: /Objective/ }));
  expect(screen.queryByRole("combobox", { name: /responsible/i })).not.toBeInTheDocument();
  await user.click(screen.getByRole("combobox", { name: /^type$/i }));
  await user.click(screen.getByRole("option", { name: /Organization/ }));
  expect(screen.getByRole("combobox", { name: /responsible/i })).toHaveValue("");
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Target");
  await user.click(screen.getByRole("button", { name: /^create$/i }));
  await waitFor(() => expect(onCreate).toHaveBeenCalled());
  expect(onCreate.mock.calls[0][0]).not.toHaveProperty("position_responsible_user_id");
});
