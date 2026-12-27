import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setViewportWidth } from "@/test/matchMedia";
import { useLocation, useNavigate, type NavigateFunction } from "react-router";
import { ApiError } from "@/api/client";
import { createArchimateDependencyDiagram } from "@/api/diagrams";
import i18n from "@/i18n";
import { mockApi } from "@/test/apiMock";
import { MODEL } from "@/test/archimateModel";
import { makeUser, renderWithProviders, wrapWithProviders } from "@/test/render";
import { itSourceScan } from "@/test/sourceScan";
import { installSvgStubs } from "@/test/svgStubs";
import type { CardType } from "@/types";
import ArchimateModeler from "./ArchimateModeler";
import { downloadText } from "./download";
import type { ArchimateEngine } from "./engine/ArchimateEngine";
import { ARCHIMATE_FORMAT, getCardId, type ArchimateModel } from "./exchange/exchangeModel";
import { MAX_EXCHANGE_BYTES, readExchange } from "./exchange/readExchange";
import { writeExchange } from "./exchange/writeExchange";
import { readViewAppearance, withViewAppearance } from "./exchange/viewAppearance";
import { readSyncLink, withSyncLink, CARD_ID_DEFINITION, SYNC_PROPERTY_DEFINITIONS } from "./exchange/exchangeModel";

const syncProbe = vi.hoisted(() => ({ current: null as ReturnType<typeof import("./sync/useArchimateSync").useArchimateSync> | null }));
vi.mock("./sync/useArchimateSync", async importOriginal => {
  const actual = await importOriginal<typeof import("./sync/useArchimateSync")>();
  return { ...actual, useArchimateSync: (...args: Parameters<typeof actual.useArchimateSync>) => {
    const sync = actual.useArchimateSync(...args);
    syncProbe.current = sync;
    return sync;
  } };
});

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("./download", () => ({ downloadText: vi.fn() }));
const CARD_TYPES: CardType[] = [
  { key: "Application", label: "Application", archimate_type: "ApplicationComponent", subtypes: [], fields_schema: [] },
  { key: "ITComponent", label: "IT Component", archimate_type: "Node", subtypes: [], fields_schema: [] },
  {
    key: "DataObject",
    label: "Data Object",
    subtypes: [{ key: "customer_record", label: "Customer record" }],
    fields_schema: [],
  },
] as unknown as CardType[];
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: CARD_TYPES,
    getType: (key: string) => CARD_TYPES.find((t) => t.key === key),
  }),
}));
vi.mock("@/components/CardPicker", () => ({
  default: (p: { types: string[]; onChange: (c: unknown) => void }) => (
    <button onClick={() => p.onChange({ id: "c5", name: "Billing", type: p.types[0] })}>
      pick:{p.types.join(",")}
    </button>
  ),
}));
vi.mock("@/components/CardDetailSidePanel", () => ({
  default: (p: { cardId: string | null; open: boolean; onClose: () => void }) =>
    p.open ? (
      <div role="dialog" aria-label={`card sheet: ${p.cardId}`}>
        <button onClick={p.onClose}>close card sheet</button>
      </div>
    ) : null,
}));

beforeAll(() => {
  installSvgStubs();
  // jsdom's File has no text() (every supported browser does).
  if (!File.prototype.text) {
    File.prototype.text = function (this: File) {
      return new Promise<string>((ok, fail) => {
        const r = new FileReader();
        r.onload = () => ok(String(r.result));
        r.onerror = () => fail(r.error);
        r.readAsText(this);
      });
    };
  }
});

const UNLINKED: ArchimateModel = structuredClone(MODEL);
UNLINKED.elements[0].properties = [];
UNLINKED.propertyDefinitions = [];
const APP_SHAPE = "id-n1";

const doc = (model: ArchimateModel | string = UNLINKED, over: Record<string, unknown> = {}) => ({
  id: "d1",
  kind: "archimate",
  native_access: "full",
  archimate_version: "3.2",
  native_can_write: true,
  content_digest: "revision-one",
  name: "A",
  data: { format: ARCHIMATE_FORMAT, xml: typeof model === "string" ? model : writeExchange(model) },
  card_ids: [],
  ...over,
});

interface Handle {
  engine: ArchimateEngine;
  bridge: {
    openLinkPicker(id: string): void;
    openCreateCard(id: string): void;
    openObjectInfo(key: string, anchorEl: HTMLElement): void;
  };
}
let handle: Handle | null = null;
const engine = () => handle!.engine;
const services = <T,>(name: string) => (engine() as unknown as { diagram: { get(n: string): T } }).diagram.get(name);

/** Exposes the router (navigate + current path) to the tests. */
let nav: { navigate: NavigateFunction; path: string };
function NavProbe() {
  nav = { navigate: useNavigate(), path: useLocation().pathname };
  return null;
}

const tree = (diagramId = "d1", props: Partial<React.ComponentProps<typeof ArchimateModeler>> = {}) => (
  <>
    <NavProbe />
    <ArchimateModeler
      diagramId={diagramId}
      onEngine={(e) => {
        handle = {
          engine: e,
          bridge: (e as unknown as { diagram: { get(n: string): Handle["bridge"] } }).diagram.get("bridge"),
        };
      }}
      {...props}
    />
  </>
);

async function mount(d: unknown = doc(), props: Partial<React.ComponentProps<typeof ArchimateModeler>> = {}) {
  mockApi.on("get", "/diagrams/d1", d);
  const view = renderWithProviders(tree("d1", props), { theme: true });
  await waitFor(() => expect(handle).not.toBeNull());
  return view;
}

const lastPatchBody = () => mockApi.callsOf("patch").at(-1)!.body as { data: { format: string; xml: string }; card_ids: string[] };

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  mockApi.reset();
  localStorage.clear();
  sessionStorage.clear();
  mockApi.on("get", "/relations?card_ids=*", []);
  mockApi.on("patch", "/diagrams/d1", {});
  mockApi.on("get", "/cards?ids=*", { items: [{ id: "c1", name: "CRM" }] });
  // useArchimateBridge fetches the Enterprise Object registry to resolve card<->element
  // mappings. Application <-> ApplicationComponent, ITComponent <-> Node.
  mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", [
    {
      key: "ApplicationComponent",
      name: "Application Component",
      description: "A modular, deployable part of software.",
      icon: "deployed_code",
      color: "#99c7ef",
      card_mappings: [
        { id: "m1", enterprise_object_key: "ApplicationComponent", card_type_key: "Application", card_subtype_key: null },
      ],
    },
    {
      key: "Node",
      name: "Node",
      description: "A computational or physical resource.",
      icon: "dns",
      color: "#ffcc80",
      card_mappings: [
        { id: "m2", enterprise_object_key: "Node", card_type_key: "ITComponent", card_subtype_key: null },
      ],
    },
  ]);
  handle = null;
  vi.mocked(downloadText).mockClear();
});
afterEach(() => vi.useRealTimers());

describe("S6 review fixes", () => {
  it("marks inventory status unknown after refresh failure and exposes a retry", async () => {
    const { container } = await mount(doc(MODEL));
    await waitFor(() => expect(container.textContent).toContain("Pending synchronization"));
    mockApi.fail("get", "/cards?ids=*", 503, "offline");
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", { diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    expect(await screen.findByRole("button", { name: "Retry inventory check" })).toBeVisible();
    expect(container.textContent).toContain("Inventory status unknown. Retry the check.");
  });
  it("previews the original LDV XML bytes and preserves authorized data on a queued display save", async () => {
    const raw = writeExchange(UNLINKED).replace(/\n/g, "");
    expect(raw).not.toBe(writeExchange(readExchange(raw)));
    await mount(doc(raw, { data: { format: ARCHIMATE_FORMAT, xml: raw, display: { density: "comfortable" }, custom_setting: ["retained"] } }));
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => {
      expect((body as { snapshot_xml: string }).snapshot_xml).toBe(raw);
      return { diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } };
    });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    expect(await screen.findByRole("complementary", { name: "Sync" })).toBeVisible();
    expect((mockApi.callsOf("post").find(call => call.path.endsWith("/sync/preview"))!.body as { snapshot_xml: string }).snapshot_xml).toBe(raw);
    expect(screen.queryByText("Synchronization failed. Review again before confirming.")).toBeNull();
    expect(screen.getByRole("button", { name: "Show on card" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(screen.getByRole("button", { name: "Show on card" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Linked card name" }));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    expect(lastPatchBody()).toMatchObject({ data: { display: { density: "comfortable" }, custom_setting: ["retained"] } });
    expect(lastPatchBody().data).not.toHaveProperty("showLinkedName");
    const savedXml = lastPatchBody().data.xml;
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    fireEvent(document, new Event("visibilitychange"));
    await screen.findByText("No visible content is available in this diagram.");
    handle = null;
    mockApi.on("get", "/diagrams/d1", doc(savedXml, { content_digest: "restored", data: { format: ARCHIMATE_FORMAT, xml: savedXml, display: { density: "compact" } } }));
    fireEvent(document, new Event("visibilitychange"));
    await waitFor(() => expect(handle).not.toBeNull());
    act(() => engine().setName(APP_SHAPE, "Restored edit"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(2));
    expect(lastPatchBody()).toMatchObject({ data: { display: { density: "compact" } } });
    expect(lastPatchBody().data).not.toHaveProperty("custom_setting");
  });

  it("never PATCHes a thumbnail that finishes after unmount", async () => {
    const view = await mount();
    let finish!: (value: string) => void;
    vi.spyOn(engine(), "exportSvg").mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    act(() => engine().setName(APP_SHAPE, "Draft"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    view.unmount();
    await act(async () => { finish("late"); });
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("ignores a previous diagram's 409 instead of suspending the current diagram", async () => {
    const view = await mount();
    let fail!: (error: unknown) => void;
    mockApi.on("patch", "/diagrams/d1", () => new Promise((_resolve, reject) => { fail = reject; }));
    act(() => engine().setName(APP_SHAPE, "Old draft"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    mockApi.on("get", "/diagrams/d2", doc(UNLINKED, { id: "d2", name: "Second" }));
    handle = null;
    view.rerender(wrapWithProviders(tree("d2"), { theme: true }));
    await waitFor(() => expect(handle).not.toBeNull());
    const reads = mockApi.callsOf("get", "/diagrams/d2").length;
    await act(async () => { fail(new ApiError("changed", 409, null)); });
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    expect(mockApi.callsOf("get", "/diagrams/d2")).toHaveLength(reads);
  });
});

describe("native sync canonical history", () => {
  it("keeps review labels independent across occurrences with and without a local name", async () => {
    const repeated = structuredClone(MODEL);
    repeated.views[0].nodes.push({ ...repeated.views[0].nodes[0], id: "plain-occurrence", x: 400 });
    const model = withViewAppearance(repeated, { v: 1, views: { "id-view": { nodes: { [APP_SHAPE]: { localName: "First local label" } } } } });
    await mount(doc(model));
    const operations = [APP_SHAPE, "plain-occurrence"].map(id => ({ operation_id: id, subject_id: id, action: "refresh_name", before: {}, proposed: {}, selected: false, blocked_reason: null, requires_choice: false, eligible_element_types: [], relation_candidates: [] }));
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", { diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations, issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    const panel = await screen.findByRole("complementary", { name: "Sync" });
    expect(await within(panel).findByText("CRM <core>")).toBeVisible();
    expect(within(panel).getAllByText("First local label")).toHaveLength(1);
  });

  it.each([
    { status: 403, access: "full" },
    { status: 409, access: "full" },
    { status: 403, access: "denied" },
    { status: 409, access: "filtered" },
  ])("retains the right notice after Apply $status and $access access revalidation", async ({ status, access }) => {
    await mount();
    const before = writeExchange(engine().toModel());
    const operation = { operation_id: "rename", subject_id: APP_SHAPE, action: "refresh_name", before: {}, proposed: { name: "Inventory name" }, selected: false, blocked_reason: null, requires_choice: false, eligible_element_types: [], relation_candidates: [] };
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => ({ diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [{ ...operation, selected: (body as { choices: unknown[] }).choices.length > 0 }], issues: [], summary: { selected: 1, blocked: 0, creations: 0, links: 0, diagram_changes: 1 } }));
    mockApi.on("post", "/archimate/diagrams/d1/sync/apply", () => { throw new ApiError("sync_review_stale", status, { detail: { code: "sync_review_stale" } }); });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Refresh name" }));
    await userEvent.click(await screen.findByRole("button", { name: "Summary" }));
    let finishAccess!: (value: ReturnType<typeof doc>) => void;
    let failAccess!: (error: Error) => void;
    mockApi.on("get", "/diagrams/d1", () => new Promise((resolve, reject) => { finishAccess = resolve; failAccess = reject; }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(finishAccess).toBeDefined());
    await act(async () => {
      if (access === "denied") failAccess(new ApiError("denied", 404, null));
      else finishAccess(access === "filtered" ? doc(UNLINKED, { native_access: "filtered", filtered_view: { nodes: [], connections: [] } }) : doc());
    });
    if (access !== "full") {
      expect(await screen.findByText(access === "filtered" ? "No visible content is available in this diagram." : "The diagram could not be loaded.")).toBeVisible();
      expect(screen.queryByText("Synchronization failed. Review again before confirming.")).toBeNull();
      expect(screen.queryByRole("button", { name: "Sync" })).toBeNull();
      expect(sessionStorage.length).toBe(0);
      expect(mockApi.callsOf("patch")).toHaveLength(0);
      return;
    }
    const failure = await screen.findByText("Synchronization failed. Review again before confirming.");
    expect(failure.closest('[role="alert"]')).toHaveClass("MuiAlert-colorError");
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync" })).toBeEnabled());
    expect(failure).toBeVisible();
    expect(writeExchange(engine().toModel())).toBe(before);
    expect(mockApi.callsOf("get", "/diagrams/d1")).toHaveLength(2);
    expect(sessionStorage.length).toBe(0);
    await act(() => syncProbe.current!.retry());
    expect(mockApi.callsOf("post").filter(call => call.path.endsWith("/sync/apply"))).toHaveLength(1);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it.each([false, true])("reviews a reconnected A→C line without writing the existing A→B row (confirm=%s)", async confirm => {
    const linked = structuredClone(MODEL);
    linked.propertyDefinitions.push(...SYNC_PROPERTY_DEFINITIONS);
    linked.elements[1].properties = [{ ref: CARD_ID_DEFINITION, value: "c3" }];
    linked.elements[2].properties = [{ ref: CARD_ID_DEFINITION, value: "c2" }];
    linked.views[0].nodes.push({ id: "third", elementRef: "id-node", x: 500, y: 120, width: 120, height: 55, parent: null });
    linked.relationships[1] = withSyncLink(linked.relationships[1], { intent: "inventory", relationId: "11111111-1111-4111-8111-111111111111", relationType: "accesses" });
    const original = { id: "11111111-1111-4111-8111-111111111111", type: "accesses", source_id: "c1", target_id: "c2" };
    mockApi.on("get", "/relations?card_ids=*", [original]);
    mockApi.on("get", "/cards?ids=*", { items: ["c1", "c2", "c3"].map(id => ({ id, name: id, type: "Application", status: "ACTIVE" })) });
    await mount(doc(linked));
    mockApi.on("patch", "/diagrams/d1", (_path, body) => ({ content_digest: "reconnected", data: (body as { data: unknown }).data }));
    const registry = services<{ get(id: string): unknown }>("elementRegistry");
    act(() => services<{ reconnectEnd(connection: unknown, target: unknown, position: { x: number; y: number }): void }>("modeling").reconnectEnd(registry.get("id-c1"), registry.get("third"), { x: 500, y: 120 }));
    expect(readSyncLink(engine().toModel().relationships[1])).toBeNull();
    const operation = { operation_id: "new-line", subject_id: "id-rel-access", action: "create_relation", before: { relationship_type: "Access", source: "id-app", target: "id-node", access_type: "ReadWrite", is_directed: false }, proposed: { relationship_type: "Access", source: "id-app", target: "id-node", source_id: "c1", target_id: "c3", relation_type_key: "accesses", attributes: {} }, selected: false, blocked_reason: null, requires_choice: false, eligible_element_types: [], relation_candidates: [{ relation_type_key: "accesses", label: "accesses", source_id: "c1", target_id: "c3", source_name: "A", target_name: "C", relation_id: null, attributes: {}, attributes_schema: [], meaning: { relationship_type: "Access", source: "id-app", target: "id-node", access_type: "ReadWrite", is_directed: false } }] };
    const summary = { selected: 1, blocked: 0, creations: 1, links: 0, diagram_changes: 0 };
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => {
      const request = body as { snapshot_xml: string; choices: { relation_type_key?: string }[] };
      for (const choice of request.choices) expect(choice.relation_type_key).toBe("accesses");
      const line = readExchange(request.snapshot_xml).relationships[1];
      expect(line.target).toBe("id-node");
      expect(readSyncLink(line)).toBeNull();
      return { diagram_id: "d1", expected_digest: "reconnected", review_fingerprint: "review", operations: [{ ...operation, selected: request.choices.length > 0 }], issues: [], summary };
    });
    mockApi.on("post", "/archimate/diagrams/d1/sync/apply", (_path, body) => {
      const canonical = engine().toModel();
      canonical.relationships[1] = withSyncLink(canonical.relationships[1], { intent: "inventory", relationId: "22222222-2222-4222-8222-222222222222", relationType: "accesses" });
      mockApi.on("get", "/diagrams/d1", doc(canonical, { content_digest: "applied" }));
      return { diagram_id: "d1", submission_uuid: (body as { submission_uuid: string }).submission_uuid, replayed: false, data: { xml: writeExchange(canonical) }, content_digest: "applied", operations: [], summary };
    });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    const checkbox = await screen.findByRole("checkbox", { name: "Create relation" });
    if (confirm) {
      await userEvent.click(checkbox);
      await userEvent.click(await screen.findByRole("button", { name: "Summary" }));
      await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(screen.queryByRole("complementary", { name: "Sync" })).toBeNull());
    } else await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(original).toMatchObject({ source_id: "c1", target_id: "c2" });
    expect(mockApi.callsOf("patch").filter(call => call.path.startsWith("/relations"))).toHaveLength(0);
    expect(mockApi.callsOf("delete")).toHaveLength(0);
    expect(mockApi.callsOf("post").filter(call => call.path.endsWith("/sync/apply"))).toHaveLength(confirm ? 1 : 0);
  });
  it("keeps one occurrence pending and autosaves undo/redo with the current server digest", async () => {
    const repeated = structuredClone(MODEL);
    repeated.views[0].nodes.push({ ...repeated.views[0].nodes[0], id: "second-occurrence", x: 400 });
    mockApi.on("get", "/cards?ids=*", { items: [{ id: "c1", name: "Inventory name", status: "ACTIVE" }] });
    const view = await mount(doc(repeated));
    const operation = { operation_id: "rename-one", subject_id: APP_SHAPE, action: "refresh_name", before: { name: "CRM <core>" }, proposed: { name: "Inventory name" }, selected: false, blocked_reason: null, requires_choice: false, eligible_element_types: [], relation_candidates: [] };
    const summary = { selected: 1, blocked: 0, creations: 0, links: 0, diagram_changes: 1 };
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => ({ diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [{ ...operation, selected: (body as { choices: unknown[] }).choices.length > 0 }], issues: [], summary }));
    const canonical = withViewAppearance(engine().toModel(), { v: 1, views: { "id-view": { nodes: { [APP_SHAPE]: { localName: "Inventory name" } } } } });
    const canonicalXml = writeExchange(canonical).replace(/\n/g, "");
    let receiptKey = "", receiptBody = "";
    mockApi.on("post", "/archimate/diagrams/d1/sync/apply", (_path, body) => {
      receiptKey = sessionStorage.key(0)!;
      receiptBody = sessionStorage.getItem(receiptKey)!;
      mockApi.on("get", "/diagrams/d1", doc(canonicalXml, { content_digest: "after-sync" }));
      return { diagram_id: "d1", submission_uuid: (body as { submission_uuid: string }).submission_uuid, replayed: false, data: { xml: canonicalXml }, content_digest: "after-sync", operations: [], summary };
    });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Refresh name" }));
    await userEvent.click(await screen.findByRole("button", { name: "Summary" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(screen.queryByRole("complementary", { name: "Sync" })).toBeNull());
    expect(readViewAppearance(engine().toModel()).views["id-view"].nodes).toEqual({ [APP_SHAPE]: { localName: "Inventory name" } });
    expect(engine().toModel().elements[0].name).toBe("CRM <core>");
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => {
      expect((body as { snapshot_xml: string }).snapshot_xml).toBe(canonicalXml);
      return { diagram_id: "d1", expected_digest: "after-sync", review_fingerprint: "second-review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } };
    });
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync" })).toBeEnabled());
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    await screen.findByRole("complementary", { name: "Sync" });
    expect((mockApi.callsOf("post").filter(call => call.path.endsWith("/sync/preview")).at(-1)!.body as { snapshot_xml: string }).snapshot_xml).toBe(canonicalXml);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    act(() => engine().undo());
    expect(readViewAppearance(engine().toModel()).views["id-view"]?.nodes?.[APP_SHAPE]).toBeUndefined();
    const beforeReplay = writeExchange(engine().toModel());
    sessionStorage.setItem(receiptKey, receiptBody);
    mockApi.on("post", "/archimate/diagrams/d1/sync/apply", (_path, body) => ({ diagram_id: "d1", submission_uuid: (body as { submission_uuid: string }).submission_uuid, replayed: true, data: { xml: canonicalXml }, content_digest: "after-sync", operations: [], summary }));
    await act(() => syncProbe.current!.retry());
    expect(writeExchange(engine().toModel())).toBe(beforeReplay);
    expect(engine().canRedo()).toBe(true);
    mockApi.on("patch", "/diagrams/d1", { content_digest: "after-undo" });
    await advance(3000);
    expect(mockApi.callsOf("patch").at(-1)?.body).toMatchObject({ expected_digest: "after-sync" });
    mockApi.on("patch", "/diagrams/d1", { content_digest: "after-redo" });
    act(() => engine().redo());
    await advance(3000);
    expect(mockApi.callsOf("patch").at(-1)?.body).toMatchObject({ expected_digest: "after-undo" });
    vi.useRealTimers();
    const reopenedXml = lastPatchBody().data.xml;
    view.unmount(); handle = null;
    await mount(doc(reopenedXml, { content_digest: "after-redo" }));
    await waitFor(() => expect(document.querySelector('[data-element-id="second-occurrence"]')?.textContent).toContain("Pending synchronization"));
    expect(document.querySelector('[data-element-id="id-n1"]')?.textContent).toContain("Synchronized with inventory");
    expect(mockApi.callsOf("post").filter(call => call.path === "/relations")).toHaveLength(0);
    expect(mockApi.callsOf("patch").filter(call => call.path.startsWith("/cards/"))).toHaveLength(0);
  });

  it("opts a detached diagram-only line back in through one persistent reversible command", async () => {
    const detached = structuredClone(MODEL);
    detached.elements[2].properties = [{ ref: CARD_ID_DEFINITION, value: "c2" }];
    detached.propertyDefinitions.push(...SYNC_PROPERTY_DEFINITIONS);
    detached.relationships[1] = withSyncLink(detached.relationships[1], { intent: "inventory", relationId: "11111111-1111-4111-8111-111111111111", relationType: "accesses" });
    const first = await mount(doc(detached));
    const detachOperation = { operation_id: "detach", subject_id: "id-rel-access", action: "detach_reference", before: { relationship_type: "Access", source: "id-app", target: "id-data", access_type: "ReadWrite", is_directed: false }, proposed: { intent: "diagram-only" }, selected: false, blocked_reason: null, requires_choice: false, eligible_element_types: [], relation_candidates: [] };
    const summary = { selected: 1, blocked: 0, creations: 0, links: 0, diagram_changes: 1 };
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", (_path, body) => ({ diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "detach-review", operations: [{ ...detachOperation, selected: (body as { choices: unknown[] }).choices.length > 0 }], issues: [], summary }));
    const canonical = engine().toModel();
    canonical.relationships[1] = withSyncLink(canonical.relationships[1], { intent: "diagram-only" });
    const detachedXml = writeExchange(canonical).replace(/\n/g, "");
    mockApi.on("post", "/archimate/diagrams/d1/sync/apply", (_path, body) => {
      mockApi.on("get", "/diagrams/d1", doc(detachedXml, { content_digest: "detached" }));
      return { diagram_id: "d1", submission_uuid: (body as { submission_uuid: string }).submission_uuid, replayed: false, data: { format: ARCHIMATE_FORMAT, xml: detachedXml }, content_digest: "detached", operations: [], summary };
    });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Detach reference" }));
    await userEvent.click(await screen.findByRole("button", { name: "Summary" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(screen.queryByRole("complementary", { name: "Sync" })).toBeNull());
    first.unmount(); handle = null;
    const second = await mount(doc(detachedXml, { content_digest: "detached" }));
    expect(readSyncLink(engine().toModel().relationships[1])).toEqual({ intent: "diagram-only" });
    act(() => services<{ select(element: unknown): void }>("selection").select(services<{ get(id: string): unknown }>("elementRegistry").get("id-c1")));
    await userEvent.click(await screen.findByRole("button", { name: "Include in Sync" }));
    expect(readSyncLink(engine().toModel().relationships[1])).toBeNull();
    act(() => engine().undo());
    expect(readSyncLink(engine().toModel().relationships[1])).toEqual({ intent: "diagram-only" });
    act(() => engine().redo());
    expect(readSyncLink(engine().toModel().relationships[1])).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    const reopened = readExchange(lastPatchBody().data.xml);
    expect(readSyncLink(reopened.relationships[1])).toBeNull();
    second.unmount(); handle = null;
    await mount(doc(lastPatchBody().data.xml, { content_digest: "opted-in" }));
    expect(readSyncLink(engine().toModel().relationships[1])).toBeNull();
    await waitFor(() => expect(document.querySelector('[data-element-id="id-c1"]')?.textContent).toContain("Pending synchronization"));
    expect(mockApi.callsOf("post").filter(call => call.path.endsWith("/sync/apply"))).toHaveLength(1);
    expect(mockApi.callsOf("post").filter(call => call.path === "/relations")).toHaveLength(0);
  });
});

describe("loading", () => {
  it("refreshes independent inventory and viewpoint inputs after canceling a busy Sync read", async () => {
    const viewpoint = { key: "organization", name: "Organization", objects: ["ApplicationComponent"] };
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", viewpoint);
    await mount(doc(MODEL, { viewpoint_key: "organization" }));
    const original = engine();
    mockApi.on("patch", "/diagrams/d1", (_path, body) => {
      const saved = doc((body as { data: { xml: string } }).data.xml, { viewpoint_key: "organization", content_digest: "saved-revision" });
      mockApi.on("get", "/diagrams/d1", saved);
      return saved;
    });
    act(() => engine().setName(APP_SHAPE, "Saved local name"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText("Saved", { exact: true })).toBeVisible());
    act(() => {
      services<{ select(element: unknown): void }>("selection").select(services<{ get(id: string): unknown }>("elementRegistry").get(APP_SHAPE));
      engine().zoomBy(-1);
    });
    const viewport = services<{ viewbox(): unknown }>("canvas").viewbox();
    let finishOld!: (value: unknown) => void;
    mockApi.on("get", "/cards?ids=*", () => new Promise(resolve => { finishOld = resolve; }));
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", { diagram_id: "d1", expected_digest: "saved-revision", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } });
    await userEvent.click(screen.getByRole("button", { name: "Sync" }));
    await screen.findByRole("complementary", { name: "Sync" });
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Sync" })).toBeDisabled();
    mockApi.on("get", "/cards?ids=*", { items: [{ id: "c1", name: "External renamed card", archived_at: "2026-12-13T10:00:00Z", status: "ARCHIVED", type: "Application" }] });
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", { ...viewpoint, name: "Updated viewpoint", objects: ["Node"] });
    const visibility = vi.spyOn(document, "visibilityState", "get");
    visibility.mockReturnValue("hidden");
    fireEvent(document, new Event("visibilitychange"));
    visibility.mockReturnValue("visible");
    fireEvent(document, new Event("visibilitychange"));
    visibility.mockRestore();
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync" })).toBeEnabled());
    await waitFor(() => expect(document.querySelector('[data-action="create.ApplicationComponent"]')).toBeNull());
    expect(mockApi.callsOf("get", "/metamodel/viewpoints/organization?archimate_version=3.2")).toHaveLength(2);
    await waitFor(() => expect(services<{ cardName(id: string): string }>("bridge").cardName("c1")).toBe("External renamed card"));
    expect(document.querySelector('[data-element-id="id-n1"]')?.textContent).toContain(i18n.t("archimate:sync.status.unavailable"));
    expect(document.querySelector('[data-action="create.Node"]')).not.toBeNull();
    expect(document.querySelector('[data-action="create.ApplicationComponent"]')).toBeNull();
    expect(engine() === original).toBe(true);
    expect(engine().selection()).toEqual([APP_SHAPE]);
    expect(services<{ viewbox(): unknown }>("canvas").viewbox()).toEqual(viewport);
    expect(screen.getByRole("button", { name: "Undo" })).toBeEnabled();
    await act(async () => { finishOld({ items: [{ id: "c1", name: "Obsolete response", status: "ACTIVE" }] }); });
    expect(services<{ cardName(id: string): string }>("bridge").cardName("c1")).toBe("External renamed card");
    expect(screen.getByRole("button", { name: "Sync" })).toBeEnabled();
    act(() => engine().setAppearance([APP_SHAPE], { font: "Georgia" }));
    expect(engine().itemInfo(APP_SHAPE)?.appearance?.font).toBe("Georgia");
  });

  it.each(["full", "filtered", "denied"])("ignores a stale viewpoint refresh after a newer %s access result", async access => {
    const viewpoint = { key: "organization", name: "Organization", objects: ["ApplicationComponent"] };
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", viewpoint);
    await mount(doc(MODEL, { viewpoint_key: "organization" }));
    const original = engine();
    let finishOld!: (value: unknown) => void;
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", () => new Promise(resolve => { finishOld = resolve; }));
    fireEvent(document, new Event("visibilitychange"));
    await waitFor(() => expect(finishOld).toBeDefined());
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", { ...viewpoint, name: "Newest viewpoint", objects: ["Node"] });
    if (access === "filtered") mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", filtered_view: { nodes: [], connections: [] } });
    if (access === "denied") mockApi.fail("get", "/diagrams/d1", 403);
    fireEvent(document, new Event("visibilitychange"));
    const notice = { full: "Newest viewpoint", filtered: "No visible content is available in this diagram.", denied: "The diagram could not be loaded." };
    await screen.findByText(notice[access as keyof typeof notice]);
    await act(async () => { finishOld({ ...viewpoint, name: "Obsolete private viewpoint" }); });
    expect(screen.queryByText("Obsolete private viewpoint")).toBeNull();
    if (access === "full") {
      expect(engine() === original).toBe(true);
      expect(document.querySelector('[data-action="create.ApplicationComponent"]')).toBeNull();
    } else expect(screen.queryByRole("button", { name: "Sync" })).toBeNull();
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("retains the saved engine, viewport, selection and undo after returning to the tab", async () => {
    await mount();
    const original = engine();
    mockApi.on("patch", "/diagrams/d1", (_path, body) => {
      const saved = doc((body as { data: { xml: string } }).data.xml, { content_digest: "saved-revision" });
      mockApi.on("get", "/diagrams/d1", saved);
      return saved;
    });
    act(() => engine().setName(APP_SHAPE, "Saved edit"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText("Saved", { exact: true })).toBeVisible());
    act(() => {
      services<{ select(element: unknown): void }>("selection").select(services<{ get(id: string): unknown }>("elementRegistry").get(APP_SHAPE));
      engine().zoomBy(-1);
    });
    const viewport = services<{ viewbox(): unknown }>("canvas").viewbox();
    fireEvent(document, new Event("visibilitychange"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeVisible());
    expect(engine() === original).toBe(true);
    expect(engine().selection()).toEqual([APP_SHAPE]);
    expect(services<{ viewbox(): unknown }>("canvas").viewbox()).toEqual(viewport);
    expect(screen.getByRole("button", { name: "Undo" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(engine().toModel().elements[0].name).toBe(UNLINKED.elements[0].name);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
  });

  it.each(["selected", "review"])("does not refresh synchronization status for unrelated UI commits with %s", async context => {
    setViewportWidth(1280);
    const view = await mount();
    if (context === "selected") act(() => services<{ select(element: unknown): void }>("selection").select(services<{ get(id: string): unknown }>("elementRegistry").get(APP_SHAPE)));
    else {
      mockApi.on("post", "/archimate/diagrams/d1/sync/preview", { diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } });
      await userEvent.click(screen.getByRole("button", { name: "Sync" }));
      await screen.findByRole("complementary", { name: "Sync" });
    }
    await act(async () => undefined);
    const status = vi.spyOn(engine(), "setSyncStatus");
    const snapshot = vi.spyOn(engine(), "toModel");
    if (context === "review") {
      view.rerender(wrapWithProviders(tree("d1", { onBack: vi.fn() }), { theme: true }));
      expect(screen.getByRole("button", { name: "Back" })).toBeVisible();
      expect(snapshot).not.toHaveBeenCalled();
      expect(status).not.toHaveBeenCalled();
      return;
    }
    await userEvent.click(screen.getByRole("button", { name: "Keyboard shortcuts" }));
    expect(screen.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeVisible();
    expect(status).not.toHaveBeenCalled();
    expect(snapshot).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(status).not.toHaveBeenCalled();
    if (context === "selected") {
      act(() => engine().setName(APP_SHAPE, "Status edit"));
      expect(status).toHaveBeenCalledOnce();
    }
  });

  it("cannot let a same-digest full read erase an in-flight save denial", async () => {
    await mount();
    let reject!: (error: unknown) => void;
    mockApi.on("patch", "/diagrams/d1", () => new Promise((_resolve, fail) => { reject = fail; }));
    act(() => engine().setName(APP_SHAPE, "Keep draft"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    fireEvent(document, new Event("visibilitychange"));
    await act(async () => { reject(new ApiError("denied", 404, null)); });
    expect(await screen.findByText("Saving was denied. Your edits are preserved. Recheck access before trying again.")).toBeVisible();
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(engine().toModel().elements[0].name).toBe("Keep draft");
  });
  it("drains metadata and dirty XML before opening an unchecked frozen sync review", async () => {
    await mount();
    const preview = { diagram_id: "d1", expected_digest: "revision-two", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } };
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", preview);
    mockApi.on("patch", "/diagrams/d1", { content_digest: "revision-two" });
    const name = screen.getByRole("textbox", { name: "Name" });
    fireEvent.change(name, { target: { value: "New title" } });
    fireEvent.blur(name);
    act(() => engine().setName(APP_SHAPE, "Draft node"));
    await userEvent.click(screen.getByRole("button", { name: /Sync/i }));
    expect(await screen.findByRole("complementary", { name: "Sync" })).toBeVisible();
    const calls = mockApi.callsOf("post").filter(call => call.path.includes("/sync/preview"));
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toMatchObject({ expected_digest: "revision-two", choices: [] });
    expect((calls[0].body as { snapshot_xml: string }).snapshot_xml).toContain("Draft node");
    expect(mockApi.callsOf("patch").every(call => !call.path.startsWith("/cards/"))).toBe(true);
    expect(screen.getByRole("button", { name: "Undo" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("complementary", { name: "Sync" })).toBeNull();
  });

  it("does not send a stale snapshot after metadata changes during thumbnail rendering", async () => {
    await mount();
    let finish!: (value: string) => void;
    vi.spyOn(engine(), "exportSvg").mockImplementationOnce(() => new Promise(resolve => { finish = resolve; })).mockResolvedValue("svg");
    act(() => engine().setName(APP_SHAPE, "old"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    const name = screen.getByRole("textbox", { name: "Name" });
    fireEvent.change(name, { target: { value: "Latest name" } }); fireEvent.blur(name);
    await act(async () => { finish("obsolete"); });
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    expect(mockApi.callsOf("patch")[0].body).toMatchObject({ name: "Latest name", data: { thumbnail: "svg" } });
  });
  it.each([403, 404])("does not automatically retry a denied %s PATCH after a full same-digest read", async (status) => {
    await mount();
    vi.useFakeTimers();
    mockApi.fail("patch", "/diagrams/d1", status);
    act(() => engine().setName(APP_SHAPE, "Preserved local edit"));
    await advance(3000);
    await advance(12000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(engine().toModel().elements[0].name).toBe("Preserved local edit");
  });

  it.each([false, undefined])("keeps full view access separate from write capability %s", async (capability) => {
    mockApi.on("get", "/diagrams/d1", doc(UNLINKED, { native_can_write: capability }));
    renderWithProviders(tree(), { theme: true });
    expect(await screen.findByText("Editing is not permitted with your current access.")).toBeInTheDocument();
    expect(handle).toBeNull();
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("requires explicit recovery after a denied write and preserves the local document", async () => {
    await mount();
    mockApi.fail("patch", "/diagrams/d1", 403);
    act(() => engine().setName(APP_SHAPE, "Recoverable edit"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saving was denied. Your edits are preserved. Recheck access before trying again.")).toBeInTheDocument();
    mockApi.on("patch", "/diagrams/d1", {});
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    fireEvent.click(await screen.findByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(2));
    expect(readExchange(lastPatchBody().data.xml).elements[0].name).toBe("Recoverable edit");
  });

  it("keeps autosave suspended after explicit recovery until a manual save succeeds", async () => {
    await mount();
    vi.useFakeTimers();
    mockApi.fail("patch", "/diagrams/d1", 404);
    act(() => engine().setName(APP_SHAPE, "Local link rejected"));
    await advance(3000);
    mockApi.on("patch", "/diagrams/d1", {});
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await advance(0);
    act(() => engine().setName(APP_SHAPE, "Corrected local document"));
    await advance(15000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await advance(0);
    expect(mockApi.callsOf("patch")).toHaveLength(2);
    act(() => engine().setName(APP_SHAPE, "Next authorized edit"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(3);
  });

  it("discards the previous user's dirty document before loading another user's full response", async () => {
    const view = await mount();
    act(() => engine().setName(APP_SHAPE, "Previous user's edit"));
    view.rerender(wrapWithProviders(tree(), { theme: true, user: makeUser({ id: "other-user" }) }));
    await waitFor(() => expect(engine().toModel().elements[0].name).not.toBe("Previous user's edit"));
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it.each(["success", "error"])("ignores a stale validation %s across masking and restoration", async (outcome) => {
    await mount();
    let finish!: (value: unknown) => void;
    let fail!: (error: Error) => void;
    mockApi.on("post", "/archimate/validate", () => new Promise((resolve, reject) => { finish = resolve; fail = reject; }));
    fireEvent.click(screen.getByRole("button", { name: "Check the model" }));
    fireEvent(document, new Event("visibilitychange"));
    await screen.findByRole("button", { name: "Save" });
    await act(async () => outcome === "success" ? finish({ issues: [{ code: "private_issue", message: "Old protected validation" }] }) : fail(new Error("Old protected validation")));
    expect(screen.queryByText("Old protected validation")).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Model check" })).not.toBeInTheDocument();
  });

  it.each(["success", "error"])("ignores a stale file read %s across masking and restoration", async (outcome) => {
    await mount();
    let finish!: (value: string) => void;
    let fail!: (error: Error) => void;
    const file = new File(["pending"], "pending.xml", { type: "text/xml" });
    Object.defineProperty(file, "text", { value: () => new Promise<string>((resolve, reject) => { finish = resolve; fail = reject; }) });
    fireEvent.change(screen.getByTestId("archimate-import-input"), { target: { files: [file] } });
    fireEvent(document, new Event("visibilitychange"));
    await screen.findByRole("button", { name: "Save" });
    await act(async () => outcome === "success" ? finish(writeExchange(UNLINKED)) : fail(new Error("Old protected file")));
    expect(screen.queryByRole("dialog", { name: "Replace the diagram?" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Old protected file/)).not.toBeInTheDocument();
  });

  it("unmounts external dialogs while access is unconfirmed", async () => {
    mockApi.on("post", "/archimate/validate", { issues: [{ code: "private_issue", message: "Private validation" }] });
    await mount();
    fireEvent.click(screen.getByRole("button", { name: "Check the model" }));
    expect(await screen.findByRole("dialog", { name: "Model check" })).toBeInTheDocument();
    mockApi.on("get", "/diagrams/d1", () => new Promise(() => {}));
    fireEvent(document, new Event("visibilitychange"));
    expect(screen.queryByText("Private validation")).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Model check" })).not.toBeInTheDocument();
  });
  it("resumes dirty saves after a same-revision recheck supersedes a stalled thumbnail", async () => {
    await mount();
    let svg!: (value: string) => void;
    vi.spyOn(engine(), "exportSvg").mockImplementationOnce(() => new Promise((resolve) => { svg = resolve; }));
    act(() => engine().setName(APP_SHAPE, "Local edit"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByRole("button", { name: "Save" })).toBeVisible();
    await act(async () => svg("<svg/>"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    expect(lastPatchBody()).toHaveProperty("expected_digest", "revision-one");
    expect(readExchange(lastPatchBody().data.xml).elements[0].name).toBe("Local edit");
  });
  it("revalidates once when the same user's effective permissions change", async () => {
    const view = await mount();
    const before = mockApi.callsOf("get", "/diagrams/d1").length;
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    view.rerender(wrapWithProviders(tree(), { theme: true, user: makeUser({ type_permissions: { Application: { "inventory.view": false } } }) }));
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    expect(mockApi.callsOf("get", "/diagrams/d1")).toHaveLength(before + 1);
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(downloadText).not.toHaveBeenCalled();
  });

  it("rechecks a native denial before permitting any further edit or export", async () => {
    await mount();
    mockApi.fail("patch", "/diagrams/d1", 404);
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    act(() => engine().setName(APP_SHAPE, "Unsaved"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(downloadText).not.toHaveBeenCalled();
    mockApi.on("get", "/diagrams/d1", doc(UNLINKED, { content_digest: "restored" }));
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByRole("button", { name: "Save" })).toBeVisible();
    expect(engine().toModel().elements[0].name).not.toBe("Unsaved");
  });

  it("does not submit a full document whose thumbnail completed after restriction", async () => {
    await mount();
    let svg!: (value: string) => void;
    vi.spyOn(engine(), "exportSvg").mockImplementation(() => new Promise((resolve) => { svg = resolve; }));
    act(() => engine().setName(APP_SHAPE, "Unsaved"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    await act(async () => svg("<svg/>"));
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });
  it("branches before mounting the engine for a restricted document", async () => {
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    renderWithProviders(tree(), { theme: true });
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    expect(handle).toBeNull();
    expect(mockApi.callsOf("patch")).toHaveLength(0);
    expect(downloadText).not.toHaveBeenCalled();
  });

  it("masks a mounted dirty model during access revalidation and blocks a changed revision", async () => {
    await mount();
    act(() => engine().setName(APP_SHAPE, "Local edit"));
    let answer!: (value: unknown) => void;
    mockApi.on("get", "/diagrams/d1", () => new Promise((resolve) => { answer = resolve; }));
    fireEvent(document, new Event("visibilitychange"));
    expect(screen.getByText("Checking diagram access…")).toBeInTheDocument();
    await act(async () => answer(doc(UNLINKED, { content_digest: "revision-two" })));
    expect(await screen.findByText("This diagram changed while you were editing. Reload to continue.")).toBeInTheDocument();
    expect(engine().toModel().elements[0].name).toBe("Local edit");
    await new Promise((resolve) => setTimeout(resolve, 3100));
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("ignores an older full response after a newer filtered access result", async () => {
    await mount();
    let answer!: (value: unknown) => void;
    mockApi.on("get", "/diagrams/d1", () => new Promise((resolve) => { answer = resolve; }));
    fireEvent(document, new Event("visibilitychange"));
    mockApi.on("get", "/diagrams/d1", { id: "d1", kind: "archimate", archimate_version: "3.2", native_access: "filtered", name: "Restricted diagram", filtered_view: { nodes: [], connections: [] } });
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByText("No visible content is available in this diagram.")).toBeInTheDocument();
    await act(async () => answer(doc()));
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("keeps protected content masked on a network error and retries the access read", async () => {
    await mount();
    mockApi.fail("get", "/diagrams/d1", 503);
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByText("Could not verify diagram access.")).toBeInTheDocument();
    mockApi.on("get", "/diagrams/d1", doc());
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Save" })).toBeVisible();
  });
  it("puts the diagram title and inventory controls above the canvas toolbar", async () => {
    const back = vi.fn();
    await mount(doc(), { onBack: back });
    const header = screen.getByRole("heading", { name: "A", level: 1 }).closest("header")!;
    const actions = within(header).getAllByRole("button");
    expect(actions.map((button) => button.textContent)).toEqual([
      expect.stringContaining("arrow_back"), expect.stringContaining("Card colors"),
      expect.stringContaining("Show on card"), expect.stringContaining("Sync"),
    ]);
    fireEvent.click(actions[0]);
    expect(back).toHaveBeenCalledOnce();
    expect(within(screen.getByRole("toolbar")).getByRole("button", { name: "Fit to screen" })).toBeInTheDocument();
    const grid = within(screen.getByRole("toolbar")).getByRole("button", { name: "Dot grid" });
    expect(grid).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(grid);
    expect(grid).toHaveAttribute("aria-pressed", "false");
  });

  it("restores the dot grid choice independently for each diagram without saving the drawing", async () => {
    const first = await mount();
    fireEvent.click(screen.getByRole("button", { name: "Dot grid" }));
    first.unmount();

    mockApi.on("get", "/diagrams/d2", { ...doc(), id: "d2", name: "B" });
    const other = renderWithProviders(tree("d2"), { theme: true });
    expect(await screen.findByRole("button", { name: "Dot grid" })).toHaveAttribute("aria-pressed", "true");
    other.unmount();

    await mount();
    expect(await screen.findByRole("button", { name: "Dot grid" })).toHaveAttribute("aria-pressed", "false");
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it("queues display changes while refreshing the card name without updating the linked card", async () => {
    const { container } = await mount(doc(MODEL));
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Show on card" }));
    await user.click(screen.getByRole("menuitem", { name: "Linked card name" }));
    await user.keyboard("{Escape}");
    mockApi.on("get", "/cards?ids=*", { items: [{ id: "c1", name: "New inventory name" }] });
    mockApi.on("post", "/archimate/diagrams/d1/sync/preview", { diagram_id: "d1", expected_digest: "revision-one", review_fingerprint: "review", operations: [], issues: [], summary: { selected: 0, blocked: 0, creations: 0, links: 0, diagram_changes: 0 } });
    fireEvent.click(screen.getByRole("button", { name: "Sync" }));
    expect(await screen.findByText("Linked cards refreshed.")).toBeVisible();
    expect(screen.getByText("Linked cards refreshed.").closest('[role="alert"]')).toHaveClass("MuiAlert-colorSuccess");
    expect(container.querySelector(".archimate-linked-name")).toHaveTextContent("New inventory");
    expect(container.querySelector(".archimate-name")).toHaveTextContent("CRM");
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(mockApi.callsOf("patch").filter(call => call.path.startsWith("/cards/"))).toHaveLength(0);
  });

  it("shows the not-ArchiMate alert and no editor for another kind of diagram", async () => {
    mockApi.on("get", "/diagrams/d1", doc(UNLINKED, { kind: "drawio" }));
    const { container } = renderWithProviders(<ArchimateModeler diagramId="d1" />);
    expect(await screen.findByText("This is not an ArchiMate diagram.")).toBeInTheDocument();
    expect(container.querySelector(".djs-container")).toBeNull();
  });

  it("shows the translated import error with the ref, never a blank canvas", async () => {
    const xml = writeExchange(UNLINKED).replace("</model>", "<elements/></model>").replace('identifier="id-app"', 'identifier="id-node"');
    mockApi.on("get", "/diagrams/d1", doc(xml));
    const { container } = renderWithProviders(<ArchimateModeler diagramId="d1" />);
    expect(
      await screen.findByText("The file could not be imported: The identifier “id-node” is used twice."),
    ).toBeInTheDocument();
    expect(container.querySelector(".djs-container")).toBeNull();
  });

  it("explains a DOCTYPE in the stored xml", async () => {
    mockApi.on("get", "/diagrams/d1", doc('<!DOCTYPE x [<!ENTITY a "b">]><model/>'));
    renderWithProviders(<ArchimateModeler diagramId="d1" />);
    expect(
      await screen.findByText(
        "The file could not be imported: The file contains a DOCTYPE or entity declaration, which is not allowed.",
      ),
    ).toBeInTheDocument();
  });

  it("shows loadFailed with a Retry that loads the diagram", async () => {
    mockApi.fail("get", "/diagrams/d1", 500, "boom");
    renderWithProviders(<ArchimateModeler diagramId="d1" />);
    expect(await screen.findByText("The diagram could not be loaded.")).toBeInTheDocument();
    mockApi.on("get", "/diagrams/d1", doc());
    const { default: userEvent } = await import("@testing-library/user-event");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(document.querySelector(".djs-container")).not.toBeNull());
    expect(screen.queryByText("The diagram could not be loaded.")).toBeNull();
  });

  it("warns that organizations are not kept", async () => {
    const xml = writeExchange(UNLINKED).replace("</model>", "<organizations><label xml:lang=\"en\">F</label></organizations></model>");
    await mount(doc(xml));
    expect(screen.getByText("The file contains folders (organizations); they are not kept.")).toBeInTheDocument();
  });

  it("does not warn when there are no organizations, and shows the trademark", async () => {
    await mount();
    expect(screen.queryByText(/organizations/)).toBeNull();
    expect(screen.getByText(/ArchiMate® is a registered trademark of The Open Group/)).toBeInTheDocument();
  });

  it("resolves the names of the linked cards for the bridge", async () => {
    await mount(doc(MODEL));
    await waitFor(() => expect(mockApi.callsOf("get", "/cards?ids=*")).toHaveLength(1));
    expect(mockApi.callsOf("get", "/cards?ids=*")[0].path).toBe("/cards?ids=c1");
  });

  it("fetches the diagram's viewpoint to filter the palette", async () => {
    mockApi.on("get", "/metamodel/viewpoints/organization?archimate_version=3.2", {
      key: "organization",
      name: "Organization",
      icon: "account_tree",
      description: null,
      layer: "business",
      is_standard: true,
      is_hidden: false,
      sort_order: 1,
      objects: ["ApplicationComponent"],
      examples: [],
    });
    await mount(doc(UNLINKED, { viewpoint_key: "organization" }));
    await waitFor(() =>
      expect(mockApi.callsOf("get", "/metamodel/viewpoints/organization?archimate_version=3.2")).toHaveLength(1),
    );
    await waitFor(() => expect(screen.getByText("Organization")).toBeInTheDocument());
  });

  it("fails open to an unfiltered palette when the viewpoint can't be fetched", async () => {
    mockApi.fail("get", "/metamodel/viewpoints/organization?archimate_version=3.2", 500, "boom");
    const { container } = await mount(doc(UNLINKED, { viewpoint_key: "organization" }));
    await waitFor(() =>
      expect(mockApi.callsOf("get", "/metamodel/viewpoints/organization?archimate_version=3.2")).toHaveLength(1),
    );
    expect(container.querySelector(".djs-container")).not.toBeNull();
  });

  it("does not build the engine (no canvas, no onEngine) until the Enterprise Object registry settles, and builds it exactly once -- regression: a registry that arrived AFTER the engine was already built used to force a silent rebuild that discarded any edit made in that window", async () => {
    let release!: (objects: unknown[]) => void;
    mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", () => new Promise((r) => (release = r)));
    let builds = 0;
    mockApi.on("get", "/diagrams/d1", doc());
    renderWithProviders(<ArchimateModeler diagramId="d1" onEngine={() => { builds += 1; }} />, { theme: true });
    // The diagram model itself has had plenty of time to load; the registry has not.
    await new Promise((r) => setTimeout(r, 30));
    expect(document.querySelector(".djs-container")).toBeNull();
    expect(builds).toBe(0);
    await act(async () => {
      release([]);
      await Promise.resolve();
    });
    await waitFor(() => expect(document.querySelector(".djs-container")).not.toBeNull());
    expect(builds).toBe(1);
    // Give any stray microtask a chance to run, then confirm no second build followed.
    await new Promise((r) => setTimeout(r, 30));
    expect(builds).toBe(1);
  });
});

describe("card names", () => {
  it("tells the user when the linked cards' names could not be loaded", async () => {
    mockApi.fail("get", "/cards?ids=*", 500, "names down");
    await mount(doc(MODEL));
    expect(await screen.findByText("names down")).toBeInTheDocument();
  });
});

describe("autosave", () => {
  it.each([false, true])("never resends an old thumbnail after a later export fails (response data=%s)", async echoData => {
    await mount(doc(UNLINKED, { data: { format: ARCHIMATE_FORMAT, xml: writeExchange(UNLINKED), thumbnail: "thumbnail-A", custom_setting: "keep" } }));
    const render = vi.spyOn(engine(), "exportSvg").mockResolvedValueOnce("thumbnail-B").mockRejectedValueOnce(new Error("render failed"));
    let revision = 0;
    mockApi.on("patch", "/diagrams/d1", (_path, body) => ({ content_digest: `saved-${++revision}`, ...(echoData ? { data: (body as { data: unknown }).data } : {}) }));
    act(() => engine().setName(APP_SHAPE, "First saved edit"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/^Saved$/));
    expect(lastPatchBody().data).toMatchObject({ thumbnail: "thumbnail-B", custom_setting: "keep" });
    act(() => services<{ removeShape(shape: unknown): void }>("modeling").removeShape(services<{ get(id: string): unknown }>("elementRegistry").get(APP_SHAPE)));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/^Saved$/));
    expect(render).toHaveBeenCalledTimes(2);
    expect(mockApi.callsOf("patch")).toHaveLength(2);
    expect(lastPatchBody()).toHaveProperty("expected_digest", "saved-1");
    expect(lastPatchBody().data).not.toHaveProperty("thumbnail");
    expect(lastPatchBody().data).toMatchObject({ custom_setting: "keep" });
    expect(readExchange(lastPatchBody().data.xml).views[0].nodes.some(node => node.id === APP_SHAPE)).toBe(false);
  });

  it("saves 3 s after a change with exactly the documented body, then shows Saved (API round trip)", async () => {
    await mount();
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
    vi.useFakeTimers();
    act(() => engine().setCardId(APP_SHAPE, "c1"));
    expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
    await advance(2999);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
    await advance(1);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(Object.keys(lastPatchBody()).sort()).toEqual(["card_ids", "data", "expected_digest"]);
    expect(lastPatchBody()).toHaveProperty("expected_digest", "revision-one");
    expect(lastPatchBody().data.format).toBe(ARCHIMATE_FORMAT);
    expect(Object.keys(lastPatchBody().data).sort()).toEqual(["format", "thumbnail", "xml"]);
    const saved = readExchange(lastPatchBody().data.xml);
    expect(getCardId(saved.elements.find((e) => e.id === "id-app")!)).toBe("c1");
    expect(lastPatchBody().card_ids).toEqual(["c1"]);
    expect(mockApi.callsOf("patch")[0].path).toBe("/diagrams/d1");
    vi.useRealTimers();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved"));
  });

  it("still saves the diagram when the thumbnail export itself fails", async () => {
    await mount();
    vi.spyOn(engine(), "exportSvg").mockRejectedValue(new Error("no svg"));
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(Object.keys(lastPatchBody().data).sort()).toEqual(["format", "xml"]);
    vi.useRealTimers();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved"));
  });

  it("restarts the timer on every change", async () => {
    await mount();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(2000);
    act(() => engine().setName(APP_SHAPE, "Y"));
    await advance(2999);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
    await advance(1);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
  });

  it("saves at once from the Save button and shows the saving state meanwhile", async () => {
    let release!: () => void;
    mockApi.on("patch", "/diagrams/d1", () => new Promise((r) => (release = () => r({}))));
    const { user } = await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("Saving…");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await act(async () => release());
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved"));
  });

  it("never overlaps saves: a change during a save stays dirty and re-arms the timer after it", async () => {
    let release!: () => void;
    mockApi.on("patch", "/diagrams/d1", () => new Promise((r) => (release = () => r({}))));
    await mount();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    act(() => engine().setName(APP_SHAPE, "Y")); // during the save
    await advance(10_000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    await act(async () => release());
    expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(2);
    expect(readExchange(lastPatchBody().data.xml).elements.find((e) => e.id === "id-app")!.name).toBe("Y");
    await act(async () => release());
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
  });
});

describe("silent save failure", () => {
  it("keeps a failed unchanged draft for explicit Retry without polling PATCH", async () => {
    await mount();
    mockApi.fail("patch", "/diagrams/d1", 503, "offline");
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "Draft"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    await advance(30_000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
  });
  it("shows a persistent error with the server's issues, stays unsaved, and Retry saves", async () => {
    mockApi.fail("patch", "/diagrams/d1", 422, {
      message: "Invalid ArchiMate model",
      issues: [{ code: "relationship_not_allowed", ref: "r1" }],
    });
    const { user } = await mount();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(3000);
    vi.useRealTimers();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "The diagram could not be saved: Invalid ArchiMate model: relationship_not_allowed (r1)",
    );
    expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
    // Persistent: it is still there later.
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.getByRole("alert")).toBeInTheDocument();

    mockApi.on("patch", "/diagrams/d1", {});
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
    expect(mockApi.callsOf("patch")).toHaveLength(2);
  });

  it("a later change still re-arms the autosave after a failure", async () => {
    mockApi.on("patch", "/diagrams/d1", () => {
      throw new ApiError("x", 500, "down");
    });
    await mount();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(3000);
    expect(screen.getByRole("alert")).toHaveTextContent("The diagram could not be saved: down");
    act(() => engine().setName(APP_SHAPE, "Y"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(2);
  });

  it("handles a non-API failure (the error's message)", async () => {
    mockApi.on("patch", "/diagrams/d1", () => {
      throw new Error("offline");
    });
    const { user } = await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The diagram could not be saved: offline");
  });
});

describe("beforeunload", () => {
  const listenerCount = (spy: ReturnType<typeof vi.spyOn>) => spy.mock.calls.filter((c) => c[0] === "beforeunload").length;

  it("is registered exactly while dirty, and removed once saved", async () => {
    const add = vi.spyOn(window, "addEventListener");
    const remove = vi.spyOn(window, "removeEventListener");
    const { user } = await mount();
    expect(listenerCount(add)).toBe(0);
    act(() => engine().setName(APP_SHAPE, "X"));
    expect(listenerCount(add)).toBe(1);
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(listenerCount(remove)).toBe(1));
    const after = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
    add.mockRestore();
    remove.mockRestore();
  });

  it("is removed on unmount while still dirty", async () => {
    const remove = vi.spyOn(window, "removeEventListener");
    const view = await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    view.unmount();
    expect(listenerCount(remove)).toBe(1);
    remove.mockRestore();
  });
});

describe("unmount", () => {
  it("destroys the engine and cancels the pending autosave, without asking to leave", async () => {
    const confirm = vi.spyOn(window, "confirm");
    const view = await mount();
    const destroy = vi.spyOn(engine(), "destroy");
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    view.unmount();
    expect(destroy).toHaveBeenCalledTimes(1);
    await advance(10_000);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
    expect(confirm).not.toHaveBeenCalled();
    confirm.mockRestore();
  });
});

describe("unsaved-changes guard", () => {
  const CONFIRM = "You have unsaved changes. Leave without saving?";
  afterEach(() => vi.restoreAllMocks());

  it("asks before an in-app navigation while dirty, and declining keeps the page", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    act(() => nav.navigate("/elsewhere"));
    expect(confirm).toHaveBeenCalledWith(CONFIRM);
    expect(nav.path).toBe("/");
    expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
  });

  it("lets the navigation through once the user accepts", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    act(() => nav.navigate("/elsewhere"));
    expect(nav.path).toBe("/elsewhere");
  });

  it("does not ask while clean, including after a successful save", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = await mount();
    act(() => nav.navigate("/a"));
    expect(nav.path).toBe("/a");
    act(() => engine().setName(APP_SHAPE, "X"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved"));
    act(() => nav.navigate("/b"));
    expect(nav.path).toBe("/b");
    expect(confirm).not.toHaveBeenCalled();
  });

  it("is still active while a failed-save alert is showing", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    mockApi.fail("patch", "/diagrams/d1", 500, "down");
    const { user } = await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("down");
    act(() => nav.navigate("/elsewhere"));
    expect(confirm).toHaveBeenCalledWith(CONFIRM);
    expect(nav.path).toBe("/");
  });
});

describe("language switch", () => {
  afterEach(() => i18n.changeLanguage("en"));

  it("keeps the engine, the unsaved edit and the undo history", async () => {
    await mount();
    const first = engine();
    act(() => first.setName(APP_SHAPE, "Edited"));
    expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
    await act(async () => {
      await i18n.changeLanguage("it");
    });
    expect(screen.getByRole("status")).not.toHaveTextContent("Unsaved changes"); // translated
    expect(engine()).toBe(first); // onEngine was not called again
    expect(first.toModel().elements.find((e) => e.id === "id-app")!.name).toBe("Edited");
    expect(first.canUndo()).toBe(true);
    expect(document.querySelectorAll(".djs-container")).toHaveLength(1);
  });
});

describe("switching diagram", () => {
  it("a save still in flight for the old diagram does not freeze the new one", async () => {
    let release!: () => void;
    mockApi.on("patch", "/diagrams/d1", () => new Promise((r) => (release = () => r({}))));
    mockApi.on("get", "/diagrams/d2", doc(UNLINKED, { id: "d2", name: "B" }));
    mockApi.on("patch", "/diagrams/d2", {});
    const { user, rerender } = await mount();
    act(() => engine().setName(APP_SHAPE, "X"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("status")).toHaveTextContent("Saving…");
    handle = null;
    rerender(wrapWithProviders(tree("d2"), { theme: true }));
    await waitFor(() => expect(handle).not.toBeNull());
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    await act(async () => release()); // the old save finishes late
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "Y"));
    await advance(3000);
    expect(mockApi.callsOf("patch", "/diagrams/d2")).toHaveLength(1);
    expect(readExchange((mockApi.callsOf("patch", "/diagrams/d2")[0].body as { data: { xml: string } }).data.xml)
      .elements.find((e) => e.id === "id-app")!.name).toBe("Y");
    expect(mockApi.callsOf("patch", "/diagrams/d1")).toHaveLength(1);
  });

  it("a late card-name failure of the old diagram shows nothing on the new one", async () => {
    let fail!: () => void;
    mockApi.on("get", "/cards?ids=*", () => new Promise((_, rej) => (fail = () => rej(new Error("late")))));
    mockApi.on("get", "/diagrams/d2", doc(UNLINKED, { id: "d2", name: "B" }));
    const { rerender } = await mount(doc(MODEL));
    handle = null;
    rerender(wrapWithProviders(tree("d2"), { theme: true }));
    await waitFor(() => expect(handle).not.toBeNull());
    await act(async () => fail());
    expect(screen.queryByText("late")).toBeNull();
  });

  it("starts clean: no stale dirty state, error, timer or guard for the new diagram", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    mockApi.fail("patch", "/diagrams/d1", 500, "down");
    mockApi.on("get", "/diagrams/d2", doc(UNLINKED, { id: "d2", name: "B" }));
    const view = await mount();
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "X"));
    await advance(3000); // fails: the error alert and the dirty state are up
    expect(screen.getByRole("alert")).toBeInTheDocument();
    act(() => engine().setName(APP_SHAPE, "Y")); // re-arms a timer for d1
    const patches = mockApi.callsOf("patch").length;
    handle = null;
    view.rerender(wrapWithProviders(tree("d2"), { theme: true }));
    await advance(0);
    await advance(0);
    expect(handle).not.toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
    await advance(10_000);
    expect(mockApi.callsOf("patch")).toHaveLength(patches); // the old timer never fires
    act(() => nav.navigate("/elsewhere"));
    expect(confirm).not.toHaveBeenCalled();
    expect(nav.path).toBe("/elsewhere");
    confirm.mockRestore();
  });
});

describe("toolbar", () => {
  it("gives every button a translated accessible name", async () => {
    await mount(doc(), { onBack: vi.fn() });
    const toolbar = screen.getAllByRole("button").filter((b) => !b.closest(".djs-container"));
    const names = toolbar.map((b) => b.getAttribute("aria-label") ?? b.textContent);
    expect(names.every((n) => !!n && n.trim() !== "")).toBe(true);
    for (const label of [
      "Back", "Undo", "Redo", "Zoom in", "Zoom out", "Fit to screen", "Save", "Check the model",
      "Export as Exchange file", "Export as SVG", "Import an Exchange file", "Keyboard shortcuts",
    ]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }
  });

  it("goes back", async () => {
    const onBack = vi.fn();
    const { user } = await mount(doc(), { onBack });
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it("has no back button without onBack", async () => {
    await mount();
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  });

  it("enables undo/redo from the command stack and drives it", async () => {
    const { user } = await mount();
    const undo = screen.getByRole("button", { name: "Undo" });
    const redo = screen.getByRole("button", { name: "Redo" });
    expect(undo).toBeDisabled();
    expect(redo).toBeDisabled();
    act(() => engine().setName(APP_SHAPE, "X"));
    expect(undo).toBeEnabled();
    expect(redo).toBeDisabled();
    await user.click(undo);
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("CRM <core>");
    expect(undo).toBeDisabled();
    expect(redo).toBeEnabled();
    await user.click(redo);
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("X");
  });

  it("zooms and fits through the engine", async () => {
    const { user } = await mount();
    const zoomBy = vi.spyOn(engine(), "zoomBy");
    const zoomFit = vi.spyOn(engine(), "zoomFit");
    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    await user.click(screen.getByRole("button", { name: "Fit to screen" }));
    expect(zoomBy.mock.calls).toEqual([[1], [-1]]);
    expect(zoomFit).toHaveBeenCalledTimes(1);
  });

  it("checks the model on the server and lists the issues", async () => {
    mockApi.on("post", "/archimate/validate", {
      valid: false,
      issues: [{ code: "relationship_not_allowed", message: "m", ref: "r1" }],
    });
    const { user } = await mount();
    await user.click(screen.getByRole("button", { name: "Check the model" }));
    const dialog = await screen.findByRole("dialog", { name: "Model check" });
    expect(within(dialog).getByText("1 problem found")).toBeInTheDocument();
    expect(within(dialog).getByText(/does not allow the relationship r1/)).toBeInTheDocument();
    const body = mockApi.callsOf("post", "/archimate/validate")[0].body as { xml: string };
    expect(Object.keys(body)).toEqual(["xml"]);
    expect(readExchange(body.xml).name).toBe(UNLINKED.name);
  });

  it("says when the model is fine, and shows a failed check", async () => {
    mockApi.on("post", "/archimate/validate", { valid: true, issues: [] });
    const { user } = await mount();
    await user.click(screen.getByRole("button", { name: "Check the model" }));
    expect(await screen.findByText("No problems found.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));
    mockApi.fail("post", "/archimate/validate", 500, "validator down");
    await user.click(screen.getByRole("button", { name: "Check the model" }));
    expect(await screen.findByText("validator down")).toBeInTheDocument();
  });

  it("exports the Exchange file and the SVG under the diagram's name", async () => {
    const { user } = await mount();
    await user.click(screen.getByRole("button", { name: "Export as Exchange file" }));
    expect(downloadText).toHaveBeenCalledTimes(1);
    const [file, text, mime] = vi.mocked(downloadText).mock.calls[0];
    expect([file, mime]).toEqual(["A.xml", "application/xml"]);
    expect(text).toBe(writeExchange(engine().toModel()));

    vi.spyOn(engine(), "exportSvg").mockResolvedValue("<svg/>");
    await user.click(screen.getByRole("button", { name: "Export as SVG" }));
    await waitFor(() => expect(downloadText).toHaveBeenCalledWith("A.svg", "<svg/>", "image/svg+xml"));
  });

  it("reports an SVG export failure", async () => {
    const { user } = await mount();
    vi.spyOn(engine(), "exportSvg").mockRejectedValue(new Error("no svg"));
    await user.click(screen.getByRole("button", { name: "Export as SVG" }));
    expect(await screen.findByText("no svg")).toBeInTheDocument();
    expect(screen.getByText("no svg").closest('[role="alert"]')).toHaveClass("MuiAlert-colorError");
  });

  it("opens the shortcuts list", async () => {
    const { user } = await mount();
    await user.click(screen.getByRole("button", { name: "Keyboard shortcuts" }));
    expect(await screen.findByRole("dialog", { name: "Keyboard shortcuts" })).toBeInTheDocument();
  });
});

describe("import", () => {
  const other: ArchimateModel = (() => {
    const m = structuredClone(UNLINKED);
    m.name = "Other";
    m.elements[0].name = "Imported app";
    return m;
  })();
  const upload = (user: ReturnType<typeof renderWithProviders>["user"], text: string) =>
    user.upload(screen.getByTestId("archimate-import-input"), new File([text], "m.xml", { type: "text/xml" }));

  it("accepts only Exchange files", async () => {
    await mount();
    expect(screen.getByTestId("archimate-import-input")).toHaveAttribute("accept", ".xml,.archimate-exchange");
  });

  it("asks before replacing, then loads the model and marks the diagram unsaved", async () => {
    const { user } = await mount();
    await upload(user, writeExchange(other));
    const dialog = await screen.findByRole("dialog", { name: "Replace the diagram?" });
    expect(within(dialog).getByText("Importing a file replaces everything in this diagram.")).toBeInTheDocument();
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("CRM <core>");
    await user.click(within(dialog).getByRole("button", { name: "Replace" }));
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("Imported app");
    expect(screen.getByRole("status", { hidden: true })).toHaveTextContent("Unsaved changes");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Replace the diagram?" })).toBeNull());
  });

  it("keeps the diagram when the confirmation is cancelled", async () => {
    const { user } = await mount();
    await upload(user, writeExchange(other));
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("CRM <core>");
    expect(screen.getByRole("status", { hidden: true })).toHaveTextContent("Saved");
  });

  it("shows the translated reason for a bad file and changes nothing", async () => {
    const { user } = await mount();
    await upload(user, "<!DOCTYPE a><model/>");
    expect(
      await screen.findByText(
        "The file could not be imported: The file contains a DOCTYPE or entity declaration, which is not allowed.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Replace the diagram?" })).toBeNull();
    expect(engine().elementInfo(APP_SHAPE)!.name).toBe("CRM <core>");
    expect(screen.getByRole("status", { hidden: true })).toHaveTextContent("Saved");
  });

  it("refuses an oversized file before reading it", async () => {
    const { user } = await mount();
    const file = new File(["<model/>"], "big.xml", { type: "text/xml" });
    Object.defineProperty(file, "size", { value: MAX_EXCHANGE_BYTES + 1 });
    const read = vi.spyOn(file, "text");
    await user.upload(screen.getByTestId("archimate-import-input"), file);
    expect(await screen.findByText("The file could not be imported: The file is larger than 10 MiB.")).toBeInTheDocument();
    expect(read).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog", { name: "Replace the diagram?" })).toBeNull();
  });

  it("warns about organizations of the imported file", async () => {
    const { user } = await mount();
    const xml = writeExchange(other).replace("</model>", "<organizations><label xml:lang=\"en\">F</label></organizations></model>");
    const parse = vi.spyOn(DOMParser.prototype, "parseFromString");
    await upload(user, xml);
    await user.click(await screen.findByRole("button", { name: "Replace" }));
    expect(parse.mock.calls.filter(([input]) => input === xml)).toHaveLength(1);
    parse.mockRestore();
    expect(screen.getByText("The file contains folders (organizations); they are not kept.")).toBeInTheDocument();
  });
});

describe("link dialog", () => {
  it("offers the card types of the element and links the picked card, keeping a non-empty name", async () => {
    const { user } = await mount();
    act(() => handle!.bridge.openLinkPicker(APP_SHAPE));
    const dialog = await screen.findByRole("dialog", { name: "Link to a card" });
    await user.click(within(dialog).getByText("pick:Application"));
    expect(engine().elementInfo(APP_SHAPE)).toMatchObject({ cardId: "c5", name: "CRM <core>" });
    expect(screen.queryByRole("dialog", { name: "Link to a card" })).toBeNull();
  });

  it("opens nothing for an element no card type maps to (CardPicker would offer every type)", async () => {
    await mount();
    expect(engine().elementInfo("id-n2")!.type).toBe("DataObject");
    act(() => handle!.bridge.openLinkPicker("id-n2"));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText(/^pick:/)).toBeNull();
  });

  it("takes the card's name when the element has none", async () => {
    const unnamed = structuredClone(UNLINKED);
    unnamed.elements[0].name = "";
    const { user } = await mount(doc(unnamed));
    act(() => handle!.bridge.openLinkPicker(APP_SHAPE));
    await user.click(await screen.findByText("pick:Application"));
    expect(engine().elementInfo(APP_SHAPE)).toMatchObject({ cardId: "c5", name: "Billing" });
  });

  it("changes nothing when closed without a pick", async () => {
    const { user } = await mount();
    act(() => handle!.bridge.openLinkPicker(APP_SHAPE));
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(engine().elementInfo(APP_SHAPE)).toMatchObject({ cardId: null, name: "CRM <core>" });
    expect(engine().canUndo()).toBe(false);
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
  });
});

describe("create-card dialog", () => {
  it("does not link a late portal result into a restored editor", async () => {
    await mount();
    let finish!: (value: unknown) => void;
    mockApi.on("post", "/cards", () => new Promise((resolve) => { finish = resolve; }));
    act(() => handle!.bridge.openCreateCard(APP_SHAPE));
    const dialog = await screen.findByRole("dialog", { name: "Create a card" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Create and link" }));
    fireEvent(document, new Event("visibilitychange"));
    expect(screen.queryByRole("dialog", { name: "Create a card" })).not.toBeInTheDocument();
    await screen.findByRole("button", { name: "Save" });
    await act(async () => finish({ id: "old-scope-card", name: "Old scope result" }));
    expect(getCardId(engine().toModel().elements[0])).toBeNull();
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });
  const open = () => act(() => handle!.bridge.openCreateCard(APP_SHAPE));

  it("creates and links a mapped Data Object only after a declared subtype is chosen", async () => {
    mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", [
      {
        key: "DataObject",
        name: "Data Object",
        card_mappings: [
          { id: "m3", enterprise_object_key: "DataObject", card_type_key: "DataObject", card_subtype_key: null },
        ],
      },
    ]);
    mockApi.on("post", "/cards", { id: "data-new", name: "Customer" });
    const { user } = await mount();
    act(() => handle!.bridge.openCreateCard("id-n2"));
    const submit = await screen.findByRole("button", { name: "Create and link" });
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Customer");
    expect(submit).toBeDisabled();
    expect(mockApi.callsOf("post", "/cards")).toHaveLength(0);

    await user.click(screen.getByRole("combobox", { name: /^Subtype/ }));
    await user.click(screen.getByRole("option", { name: "Customer record" }));
    await user.click(submit);
    await waitFor(() => expect(engine().elementInfo("id-n2")?.cardId).toBe("data-new"));
    expect(mockApi.callsOf("post", "/cards").map((call) => call.body)).toEqual([
      { type: "DataObject", name: "Customer", subtype: "customer_record" },
    ]);
  });

  it("creates the card on submit and links the element", async () => {
    mockApi.on("post", "/cards", { id: "c9", name: "CRM <core>", type: "Application" });
    const { user } = await mount();
    open();
    expect(await screen.findByRole("textbox", { name: "Name" })).toHaveValue("CRM <core>");
    expect(mockApi.callsOf("post", "/cards")).toHaveLength(0); // nothing happens until the click
    await user.click(screen.getByRole("button", { name: "Create and link" }));
    await waitFor(() => expect(engine().elementInfo(APP_SHAPE)!.cardId).toBe("c9"));
    expect(mockApi.callsOf("post", "/cards")).toEqual([
      { method: "post", path: "/cards", body: { type: "Application", name: "CRM <core>" } },
    ]);
    expect(screen.queryByRole("dialog", { name: "Create a card" })).toBeNull();
  });

  it("stays open with the reason and does not link when the creation fails", async () => {
    mockApi.fail("post", "/cards", 403, "Not allowed");
    const { user } = await mount();
    open();
    await user.click(await screen.findByRole("button", { name: "Create and link" }));
    expect(await screen.findByText("The card could not be created: Not allowed")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Create a card" })).toBeInTheDocument();
    expect(engine().elementInfo(APP_SHAPE)!.cardId).toBeNull();
  });
});

describe("object info popover", () => {
  // The palette tile's own click/keyboard branching between "start placing" and "open the info
  // popover" is covered at the unit level in ArchimatePaletteProvider.test.ts, with a faked
  // `create` service for the tile-body case -- the real `create` service drives mouse tracking
  // that jsdom doesn't support (no `document.elementFromPoint`). Here, through the same
  // `handle!.bridge` seam the link/create-card dialogs above use, we verify ArchimateModeler
  // renders what the bridge asks for.
  it("renders the popover the bridge asks for, read-only (no edit pencil, per the spec's Anti-goals)", async () => {
    await mount();
    const anchorEl = document.createElement("div");
    document.body.appendChild(anchorEl);
    act(() => handle!.bridge.openObjectInfo("ApplicationComponent", anchorEl));
    expect(await screen.findByText("Application Component")).toBeInTheDocument();
    expect(screen.getByText("A modular, deployable part of software.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Edit description")).not.toBeInTheDocument();
  });

  it("renders nothing for a key the registry hasn't resolved", async () => {
    await mount();
    act(() => handle!.bridge.openObjectInfo("NoSuchKey", document.createElement("div")));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByText("A modular, deployable part of software.")).toBeNull();
  });

  it("a real click on the tile's info badge opens the popover and places no element -- unlike the tile body, this is safe to click in jsdom since it never reaches the real create service", async () => {
    const { user } = await mount();
    const registry = services<{ getAll(): unknown[] }>("elementRegistry");
    const before = registry.getAll().length;
    const tile = document.querySelector<HTMLElement>('[data-action="create.ApplicationComponent"]')!;
    const badge = tile.querySelector<HTMLElement>(".archimate-palette-info")!;
    await user.click(badge);
    expect(await screen.findByText("Application Component")).toBeInTheDocument();
    expect(screen.getByText("A modular, deployable part of software.")).toBeInTheDocument();
    expect(registry.getAll().length).toBe(before); // no element was placed
  });
});

describe("hiding a standard Enterprise Object", () => {
  it("omits its palette tile -- regression: the bridge used to fetch the registry WITHOUT include_hidden, so a hidden standard type's row never arrived and stayed indistinguishable from no row at all (which is fail-open/visible)", async () => {
    mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", [
      {
        key: "ApplicationComponent", name: "Application Component", description: "A modular, deployable part of software.",
        icon: "deployed_code", color: "#99c7ef", is_hidden: true,
        card_mappings: [{ id: "m1", enterprise_object_key: "ApplicationComponent", card_type_key: "Application", card_subtype_key: null }],
      },
      {
        key: "Node", name: "Node", description: "A computational or physical resource.", icon: "dns", color: "#ffcc80",
        card_mappings: [{ id: "m2", enterprise_object_key: "Node", card_type_key: "ITComponent", card_subtype_key: null }],
      },
    ]);
    await mount();
    expect(document.querySelector('[data-action="create.ApplicationComponent"]')).toBeNull();
    expect(document.querySelector('[data-action="create.Node"]')).not.toBeNull();
  });
});

describe("no card is created or deleted by editing", () => {
  it("dropping a palette element and deleting it touches no card", async () => {
    await mount();
    const registry = services<{ getAll(): unknown[] }>("elementRegistry");
    const before = registry.getAll().length;
    const entry = document.querySelector<HTMLElement>('[data-action="create.BusinessActor"]')!;
    act(() => {
      entry.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    });
    expect(registry.getAll().length).toBe(before + 1);
    const created = engine().selection();
    expect(created).toHaveLength(1);
    act(() => {
      const modeling = services<{ removeElements(e: unknown[]): void }>("modeling");
      const els = services<{ get(id: string): unknown }>("elementRegistry");
      modeling.removeElements(created.map((id) => els.get(id)));
    });
    expect(registry.getAll().length).toBe(before);
    expect(mockApi.callsOf("post", "/cards")).toEqual([]);
    expect(mockApi.callsOf("delete")).toEqual([]);
    expect(mockApi.callsOf("patch", /^\/cards/)).toEqual([]);
  });
});

describe("custom Enterprise Objects on the canvas", () => {
  const AI_MODEL_ROW = {
    key: "AIModel", name: "AI Model", description: null, icon: "smart_toy", color: "#ab12cd",
    layer: "application", is_standard: false, is_locked: false, is_hidden: false, sort_order: 0, card_mappings: [],
  };

  beforeEach(() => {
    // Adds a custom row alongside the two standard ones the top-level beforeEach already mocks,
    // so a palette tile for it exists.
    mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", [
      {
        key: "ApplicationComponent", name: "Application Component", description: "A modular, deployable part of software.",
        icon: "deployed_code", color: "#99c7ef",
        card_mappings: [{ id: "m1", enterprise_object_key: "ApplicationComponent", card_type_key: "Application", card_subtype_key: null }],
      },
      {
        key: "Node", name: "Node", description: "A computational or physical resource.", icon: "dns", color: "#ffcc80",
        card_mappings: [{ id: "m2", enterprise_object_key: "Node", card_type_key: "ITComponent", card_subtype_key: null }],
      },
      AI_MODEL_ROW,
    ]);
  });

  it("drops, selects, renames and saves a custom object end to end -- regression: selecting one used to throw inside the real engine (itemInfo/getCardId assumed every businessObject has a `properties` array), and saving while one was on the canvas used to throw for the WHOLE diagram (extractEdited assumed the same)", async () => {
    await mount();
    const tile = document.querySelector<HTMLElement>('[data-action="create.AIModel"]')!;
    expect(tile).not.toBeNull();
    const registry = services<{ getAll(): unknown[] }>("elementRegistry");
    const before = registry.getAll().length;

    // Keyboard drop: dropAtCentre auto-selects the new shape, firing onSelect -> the page calls
    // selectedItem() -> itemInfo() on the very next render. This must not throw.
    expect(() => {
      act(() => {
        tile.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
      });
    }).not.toThrow();
    expect(registry.getAll().length).toBe(before + 1);
    const created = engine().selection();
    expect(created).toHaveLength(1);

    // Renaming it (the inline edit box every fresh drop opens) must not throw either.
    expect(() => engine().setName(created[0], "Fraud Detector")).not.toThrow();
    expect(engine().itemInfo(created[0])?.name).toBe("Fraud Detector");

    // Saving the WHOLE diagram with it still on the canvas must not throw, and the diagram's own
    // elements still save correctly -- the custom object is saved too, as a Note/Label (its type
    // degrades to a plain note on reload; true round-trip fidelity is explicitly deferred, but it
    // must not silently vanish).
    vi.useFakeTimers();
    act(() => engine().setName(APP_SHAPE, "Renamed"));
    await advance(3000);
    expect(mockApi.callsOf("patch")).toHaveLength(1);
    const saved = readExchange(lastPatchBody().data.xml);
    expect(saved.elements.find((e) => e.id === "id-app")!.name).toBe("Renamed");
    expect(saved.elements.some((e) => e.name === "Fraud Detector")).toBe(false);
    expect(saved.views[0].notes.some((n) => n.text === "Fraud Detector")).toBe(true);
    vi.useRealTimers();

    // Deleting it afterwards still touches no card, same as any other shape.
    act(() => {
      const modeling = services<{ removeElements(e: unknown[]): void }>("modeling");
      const els = services<{ get(id: string): unknown }>("elementRegistry");
      modeling.removeElements(created.map((id) => els.get(id)));
    });
    expect(registry.getAll().length).toBe(before);
    expect(mockApi.callsOf("post", "/cards")).toEqual([]);
  });
});

describe("properties panel", () => {
  it("targets right-clicked lines, names and handles independently of selection and opens the same menu by keyboard", async () => {
    const model = structuredClone(UNLINKED);
    model.views[0].connections.push({ ...model.views[0].connections[0], id: "id-other", bendpoints: [{ x: 90, y: 80 }] });
    await mount(doc(model));
    const user = userEvent.setup();
    const registry = services<{ get(id: string): unknown }>("elementRegistry");
    const select = (id: string) => act(() => services<{ select(e: unknown): void }>("selection").select(registry.get(id)));
    select("id-other");
    const other = structuredClone(handle!.engine.toModel().views[0].connections.find(item => item.id === "id-other"));
    const line = () => document.querySelector('.djs-connection[data-element-id="id-c1"]')!;
    fireEvent.contextMenu(line(), { button: 2, clientX: 100, clientY: 40 });
    await user.click(screen.getByRole("menuitemradio", { name: "Straight" }));
    expect(handle!.engine.connectionRouting("id-c1")).toBe("straight");
    fireEvent.contextMenu(line().querySelector("[data-relationship-name]")!, { button: 2, clientX: 110, clientY: 45 });
    await user.click(screen.getByRole("menuitemradio", { name: "Vertical" }));
    expect(handle!.engine.itemInfo("id-c1")?.appearance?.orientation).toBe("vertical");
    act(() => handle!.engine.setConnectionRouting("id-c1", "orthogonal"));
    fireEvent.mouseOver(line());
    const handleElement = document.querySelector('.djs-bendpoints[data-element-id="id-c1"] .djs-segment-dragger')!;
    fireEvent.contextMenu(handleElement, { button: 2, clientX: 120, clientY: 50 });
    await user.click(screen.getByRole("menuitemradio", { name: "Straight" }));
    expect(handle!.engine.connectionRouting("id-c1")).toBe("straight");
    expect(handle!.engine.selection()).toEqual(["id-other"]);
    expect(handle!.engine.toModel().views[0].connections.find(item => item.id === "id-other")).toEqual(other);
    select("id-c1");
    const open = screen.getByRole("button", { name: "Open relationship menu" });
    open.focus();
    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("menuitemradio", { name: "Orthogonal" }));
    expect(handle!.engine.connectionRouting("id-c1")).toBe("orthogonal");
    act(() => handle!.engine.setName("id-c1", ""));
    expect(screen.getByRole("button", { name: "Vertical" })).toBeDisabled();
    open.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("menuitemradio", { name: "Vertical" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("menuitem", { name: "Recenter name" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("menuitemradio", { name: "Straight" })).not.toHaveAttribute("aria-disabled", "true");
  });
  it("keeps panel and target-bound context menu orientation in agreement without rerouting", async () => {
    await mount();
    const user = userEvent.setup();
    const registry = services<{ get(id: string): unknown }>("elementRegistry");
    act(() => services<{ select(e: unknown): void }>("selection").select(registry.get("id-c1")));
    const panel = screen.getByRole("complementary");
    const line = document.querySelector('.djs-connection[data-element-id="id-c1"]')!;
    const route = structuredClone(handle!.engine.toModel().views[0].connections[0].bendpoints);
    expect(await within(panel).findByRole("button", { name: "Horizontal" })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(panel).getByRole("button", { name: "Vertical" }));
    fireEvent.contextMenu(line, { button: 2, clientX: 100, clientY: 40 });
    expect(screen.getByRole("menuitemradio", { name: "Vertical" })).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("menuitemradio", { name: "Horizontal" }));
    expect(within(panel).getByRole("button", { name: "Horizontal" })).toHaveAttribute("aria-pressed", "true");
    expect(handle!.engine.toModel().views[0].connections[0].bendpoints).toEqual(route);
    act(() => handle!.engine.setAppearance(["id-c1"], { dx: 20, dy: -6, orientation: "vertical" }));
    await user.click(within(panel).getByRole("button", { name: "Recenter name" }));
    expect(handle!.engine.itemInfo("id-c1")?.appearance).toEqual({ orientation: "vertical" });
    await user.click(within(panel).getByRole("button", { name: "Open relationship menu" }));
    await user.click(screen.getByRole("menuitemradio", { name: "Orthogonal" }));
    expect(handle!.engine.connectionRouting("id-c1")).toBe("orthogonal");
    expect(handle!.engine.itemInfo("id-c1")?.appearance?.orientation).toBe("vertical");
  });
  const toggle = () => screen.getByRole("button", { name: "Show or hide the properties panel" });
  const select = (shapeId: string) =>
    act(() => {
      const registry = services<{ get(id: string): unknown }>("elementRegistry");
      services<{ select(e: unknown): void }>("selection").select(registry.get(shapeId));
    });

  it("is closed on a narrow screen, opens from the toolbar and follows the selection", async () => {
    act(() => setViewportWidth(600));
    await mount();
    expect(screen.queryByRole("complementary")).toBeNull();
    const user = userEvent.setup();
    await user.click(toggle());
    expect(within(screen.getByRole("complementary")).getByRole("heading", { name: "A" })).toBeInTheDocument();
    select(APP_SHAPE);
    expect(await within(screen.getByRole("complementary")).findByRole("heading", { name: "CRM <core>" })).toBeInTheDocument();
    await user.click(toggle());
    expect(screen.queryByRole("complementary")).toBeNull();
  });

  it("is open on a wide screen, and the toolbar closes it", async () => {
    await mount();
    expect(screen.getByRole("complementary")).toBeInTheDocument();
    await userEvent.setup().click(toggle());
    expect(screen.queryByRole("complementary")).toBeNull();
  });

  it("renames from the panel as one change that is saved with the diagram", async () => {
    await mount();
    const user = userEvent.setup();
    select(APP_SHAPE);
    const name = (await screen.findAllByLabelText("Name"))[0];
    await user.clear(name);
    await user.type(name, "Billing{Enter}");
    expect(engine().itemInfo(APP_SHAPE)!.name).toBe("Billing");
    expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    expect(readExchange(lastPatchBody().data.xml).elements.find((e) => e.id === "id-app")!.name).toBe("Billing");
  });

  it("sets a fill color from the panel, saved with the diagram", async () => {
    await mount();
    select(APP_SHAPE);
    const input = (await screen.findByLabelText("Fill color")) as HTMLInputElement;
    fireEvent.input(input, { target: { value: "#ff0000" } });
    expect(engine().itemInfo(APP_SHAPE)!.fillColor).toEqual({ r: 255, g: 0, b: 0 });
    await userEvent.setup().click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    const node = readExchange(lastPatchBody().data.xml).views[0].nodes.find((n) => n.id === APP_SHAPE)!;
    expect(node.style).toEqual({ fillColor: { r: 255, g: 0, b: 0 } });
  });

  it("saves a property typed in the panel with its definition", async () => {
    await mount();
    const user = userEvent.setup();
    select(APP_SHAPE);
    await user.click(await screen.findByRole("button", { name: "Add a property" }));
    const panel = within(screen.getByRole("complementary")); // the palette has a "Value" entry too
    const names = panel.getAllByLabelText("Name");
    await user.type(names[names.length - 1], "owner");
    await user.type(panel.getByLabelText("Value"), "Ann");
    await user.tab();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    const saved = readExchange(lastPatchBody().data.xml);
    const def = saved.propertyDefinitions.find((d) => d.name === "owner")!;
    expect(saved.elements.find((e) => e.id === "id-app")!.properties).toEqual([{ ref: def.id, value: "Ann" }]);
  });

  it("serializes diagram metadata together with its current Exchange XML", async () => {
    await mount({ ...doc(), description: "Old description" });
    const user = userEvent.setup();
    const name = (await screen.findAllByLabelText("Name"))[0];
    await user.clear(name);
    await user.type(name, "Renamed{Enter}");
    await waitFor(() => expect(mockApi.callsOf("patch").at(-1)?.body).toMatchObject({ name: "Renamed", expected_digest: "revision-one" }));
    expect(screen.getByRole("heading", { name: "Renamed", level: 1 })).toBeInTheDocument();
    expect(within(screen.getByRole("complementary", { name: "Properties" })).getByRole("heading", { name: "Renamed" })).toBeInTheDocument();
    const doc2 = screen.getByLabelText("Documentation");
    expect(doc2).toHaveValue("Old description");
    await user.clear(doc2);
    await user.type(doc2, "New description");
    await user.tab();
    await waitFor(() => expect(mockApi.callsOf("patch").at(-1)?.body).toMatchObject({ description: "New description", expected_digest: "revision-one" }));
    expect(mockApi.callsOf("patch").every(call => (call.body as { data: { xml: string } }).data.xml === writeExchange(engine().toModel()))).toBe(true);
  });

  it("shows the View placeholder only when nothing is selected", async () => {
    await mount();
    expect(screen.getByText("View")).toBeInTheDocument();
    select(APP_SHAPE);
    await screen.findByRole("heading", { name: "CRM <core>" });
    expect(screen.queryByText("View")).toBeNull();
  });

  it("saves the diagram's own parameters through autosave, like an element's", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await mount();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await screen.findByRole("button", { name: "Add a property" }));
    const panel = within(screen.getByRole("complementary"));
    await user.type(panel.getAllByLabelText("Name").at(-1)!, "owner");
    await user.type(panel.getByLabelText("Value"), "EA team");
    await user.tab();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    await waitFor(() => expect(mockApi.callsOf("patch")).toHaveLength(1));
    const saved = readExchange(lastPatchBody().data.xml);
    const def = saved.propertyDefinitions.find((d) => d.name === "owner")!;
    expect(saved.properties).toEqual([{ ref: def.id, value: "EA team" }]);
    vi.useRealTimers();
  });

  it("shows the linked card's own summary, readonly, and its button opens the card sheet", async () => {
    mockApi.on("get", "/cards/c1", {
      id: "c1", type: "Application", name: "CRM", description: "Customer relations",
      status: "ACTIVE", approval_status: "APPROVED", data_quality: 90, tags: [], stakeholders: [], attributes: {},
    });
    await mount(doc(MODEL));
    const user = userEvent.setup();
    select(APP_SHAPE);
    const panel = within(await screen.findByRole("complementary"));
    const openButton = await panel.findByRole("button", { name: "Open the linked card: CRM" });
    expect(panel.getByText("Customer relations")).toBeInTheDocument();
    expect(panel.queryByLabelText("Name")).toBeNull(); // the free-text Name field is gone; the card owns it
    await user.click(openButton);
    expect(screen.getByRole("dialog", { name: "card sheet: c1" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "close card sheet" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("source hygiene", () => {
  const dir = __dirname;
  const sources = readdirSync(dir)
    .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
    .sort();

  itSourceScan("scans this feature's own files", () => {
    expect(sources).toEqual(expect.arrayContaining(["ArchimateModeler.tsx", "useArchimateBridge.ts", "saveError.ts"]));
  });

  itSourceScan.each(sources)("%s has no empty (or comment-only) catch block", (file) => {
    expect(readFileSync(resolve(dir, file), "utf-8")).not.toMatch(
      // Every alternative starts with a distinct character and ends at a fixed delimiter: one way to match, no ReDoS.
      /catch\s*(?:\([^)]*\)\s*)?\{(?:\s|\/\/[^\n]*(?=\n|$)|\/\*(?:[^*]|\*(?!\/))*\*\/)*\}/,
    );
  });

  itSourceScan("creates a card only in CreateCardDialog", () => {
    const posts = sources.filter((f) => /api\.post/.test(readFileSync(resolve(dir, f), "utf-8")));
    // The sandbox page posts a new DIAGRAM (never a card).
    expect(posts).toEqual(["ArchimateModeler.tsx", "ArchimateSandboxPage.tsx", "CreateCardDialog.tsx"]);
    expect(readFileSync(resolve(dir, "ArchimateModeler.tsx"), "utf-8")).not.toMatch(/["'`]\/cards["'`]/);
    const sandbox = readFileSync(resolve(dir, "ArchimateSandboxPage.tsx"), "utf-8");
    expect(sandbox).not.toMatch(/["'`]\/cards/);
    expect(sandbox.match(/api\.post[^(]*\(\s*"([^"]+)"/g)).toEqual(['api.post<{ id: string }>("/diagrams"']);
  });
});


it("labels only the authorized native response", async () => {
  const view = await mount();
  expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
  expect(screen.queryByRole("button", { name: "4.0" })).not.toBeInTheDocument();
  view.unmount();
  handle = null;
  mockApi.on("get", "/diagrams/d1", doc(UNLINKED, {
    native_access: "filtered", name: "Private real name",
    card_ids: ["HIDDEN-CARD-ID-SENTINEL"],
    data: { xml: "<model>PRIVATE-XML-SENTINEL</model>" },
    filtered_view: { nodes: [], connections: [] },
  }));
  renderWithProviders(tree(), { theme: true });
  expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
  expect(screen.getByText("Restricted diagram")).toBeVisible();
  expect(screen.queryByText("Private real name")).not.toBeInTheDocument();
  expect(document.body.innerHTML).not.toContain("HIDDEN-CARD-ID-SENTINEL");
  expect(document.body.innerHTML).not.toContain("PRIVATE-XML-SENTINEL");
  const restrictedTitle = screen.getByRole("heading", { name: "Restricted diagram" });
  expect(restrictedTitle.parentElement).not.toBe(screen.getByRole("banner"));
  expect(restrictedTitle.parentElement).toBe(screen.getByText("ArchiMate 3.2").closest(".MuiChip-root")?.parentElement);
  expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
  expect(handle).toBeNull();
});

it.each(["4.0", "unknown", null])("rejects unsupported response profile %s before initializing the engine", async (archimate_version) => {
  mockApi.on("get", "/diagrams/d1", doc(UNLINKED, { archimate_version }));
  renderWithProviders(tree(), { theme: true });
  expect(await screen.findByText(i18n.t("archimate:version.errors.unavailable"))).toBeVisible();
  expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
  expect(handle).toBeNull();
});


it("retains the draft after an immutable profile save error and retries without writing the profile", async () => {
  await mount();
  mockApi.fail("patch", "/diagrams/d1", 422, "archimate_version_immutable");
  act(() => engine().setName(APP_SHAPE, "Retained draft"));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(i18n.t("archimate:version.errors.immutable"));
  expect(engine().toModel().elements[0].name).toBe("Retained draft");
  expect(screen.getByRole("status")).toHaveTextContent("Unsaved changes");
  expect(lastPatchBody()).not.toHaveProperty("archimate_version");
  mockApi.on("patch", "/diagrams/d1", {});
  fireEvent.click(within(alert).getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  expect(screen.getByRole("status")).toHaveTextContent("Saved");
  expect(lastPatchBody()).not.toHaveProperty("archimate_version");
});

it("removes the profile while switching diagrams and after failed access refresh", async () => {
  const view = await mount();
  expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
  let finish!: (value: unknown) => void;
  mockApi.on("get", "/diagrams/d2", () => new Promise(resolve => { finish = resolve; }));
  view.rerender(wrapWithProviders(tree("d2"), { theme: true }));
  expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
  await waitFor(() => expect(finish).toBeDefined());
  await act(async () => finish(doc(UNLINKED, { id: "d2" })));
  expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
  mockApi.fail("get", "/diagrams/d2", 503, "offline");
  fireEvent(document, new Event("visibilitychange"));
  await screen.findByText(i18n.t("archimate:restricted.verifyFailed"));
  expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
});


it("opens the created LDV ID and labels it only after the authorized detail response", async () => {
  mockApi.on("post", "/archimate/dependency-view/diagrams", { id: "fresh-native", kind: "archimate", archimate_version: "3.2" });
  const created = await createArchimateDependencyDiagram({
    name: "Fresh diagram", archimate_version: "3.2", viewpoint_key: "all",
    submission_uuid: "frozen-submission",
    host_context: { host: "card", effective_date: "2026-12-14", preview_planned: false, persist_retired: false, timeline_span: null },
    cards: [], relations: [],
  });
  let authorize!: (value: unknown) => void;
  mockApi.on("get", `/diagrams/${created.id}`, () => new Promise(resolve => { authorize = resolve; }));
  renderWithProviders(tree(created.id), { theme: true });
  await waitFor(() => expect(authorize).toBeDefined());
  expect(screen.queryByText("ArchiMate 3.2")).not.toBeInTheDocument();
  expect(handle).toBeNull();
  await act(async () => authorize(doc(UNLINKED, { id: created.id, name: "Fresh diagram" })));
  expect(await screen.findByText("ArchiMate 3.2")).toBeVisible();
  const title = screen.getByRole("heading", { name: "Fresh diagram", level: 1 });
  expect(title.parentElement).not.toBe(screen.getByRole("banner"));
  expect(title.parentElement).toBe(screen.getByText("ArchiMate 3.2").closest(".MuiChip-root")?.parentElement);
  expect(mockApi.callsOf("get", "/diagrams/fresh-native")).toHaveLength(1);
});
