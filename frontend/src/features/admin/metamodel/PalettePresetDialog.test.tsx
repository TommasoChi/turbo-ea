import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import i18n from "@/i18n";
import { makeCardType as fixtureCardType } from "@/test/fixtures/metamodel";
import { renderWithProviders, wrapWithProviders } from "@/test/render";

const layers = new Map<string, ArchimateLayer>();
const nativeLayers: Record<string, ArchimateLayer> = {
  "application-component": "application",
  "application-interface": "application",
  "data-object": "application",
  goal: "motivation",
  node: "technology",
  device: "technology",
  capability: "strategy",
  "business-actor": "business",
  "work-package": "implementation",
  grouping: "other",
};
function makeCardType(
  input: Parameters<typeof fixtureCardType>[0] & { archimate_element?: string | null },
) {
  const { archimate_element, ...rest } = input;
  if (archimate_element && nativeLayers[archimate_element])
    layers.set(input.key!, nativeLayers[archimate_element]);
  return fixtureCardType(rest);
}

import { ARCHIMATE_LAYER_ACCENT } from "@/theme/tokens";
import PalettePresetDialog, { type PalettePreset } from "./PalettePresetDialog";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));

import { api } from "@/api/client";

const ta = (key: string, opts?: Record<string, unknown>) => i18n.t(`admin:${key}`, opts) as string;

const APP = makeCardType({
  key: "Application",
  label: "Application",
  color: "#0f7eb5",
  default_color: "#0f7eb5",
  archimate_element: "application-component",
});
const IFACE = makeCardType({
  key: "Interface",
  label: "Interface",
  color: "#02afa4",
  default_color: "#02afa4",
  archimate_element: "application-interface",
});
const GOAL = makeCardType({
  key: "Objective",
  label: "Objective",
  color: "#c7527d",
  default_color: "#c7527d",
  archimate_element: "goal",
});
const CUSTOM = makeCardType({ key: "Custom", label: "Custom", color: "#123456", built_in: false });

function renderDialog(preset: PalettePreset | null, types = [APP, IFACE, GOAL, CUSTOM]) {
  const onClose = vi.fn();
  const onApplied = vi.fn();
  const utils = renderWithProviders(
    <PalettePresetDialog
      layerByTypeKey={layers}
      preset={preset}
      types={types}
      onClose={onClose}
      onApplied={onApplied}
    />,
  );
  return { ...utils, onClose, onApplied };
}

const changesList = () => screen.getByRole("list", { name: ta("metamodel.archimate.changesList") });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.patch).mockResolvedValue({} as never);
});

describe("PalettePresetDialog — Apply ArchiMate colours", () => {
  it("lists each mapped type with a before and an after swatch, skipping unmapped ones", async () => {
    renderDialog("archimate");
    const list = await screen.findByRole("list", { name: ta("metamodel.archimate.changesList") });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining("Application"),
      expect.stringContaining("Interface"),
      expect.stringContaining("Objective"),
    ]);
    const before = within(rows[0]).getByRole("img", {
      name: ta("metamodel.archimate.before", { name: "Application" }),
    });
    const after = within(rows[0]).getByRole("img", {
      name: ta("metamodel.archimate.after", { name: "Application" }),
    });
    expect(before).toHaveAttribute("title", "#0f7eb5");
    expect(after).toHaveAttribute("title", ARCHIMATE_LAYER_ACCENT.application);
    expect(within(list).queryByText("Custom")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    ).toBeEnabled();
  });

  it("shades types that share a layer when the switch is on", async () => {
    const { user } = renderDialog("archimate");
    await screen.findByRole("list");
    const swatch = (name: string) =>
      screen.getByRole("img", { name: ta("metamodel.archimate.after", { name }) });
    expect(swatch("Application")).toHaveAttribute(
      "title",
      swatch("Interface").getAttribute("title"),
    );
    await user.click(screen.getByRole("checkbox", { name: ta("metamodel.archimate.shadeLayers") }));
    expect(swatch("Application").getAttribute("title")).not.toBe(
      swatch("Interface").getAttribute("title"),
    );
    // A lone type in its layer keeps the plain accent.
    expect(swatch("Objective")).toHaveAttribute("title", ARCHIMATE_LAYER_ACCENT.motivation);
  });

  it("writes each colour with its own PATCH, in list order, then refreshes and closes", async () => {
    const { user, onApplied, onClose } = renderDialog("archimate");
    await screen.findByRole("list");
    await user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );
    await waitFor(() => expect(onApplied).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.patch).mock.calls).toEqual([
      [
        "/metamodel/types/Application",
        { color: ARCHIMATE_LAYER_ACCENT.application, expected_color: expect.any(String) },
      ],
      [
        "/metamodel/types/Interface",
        { color: ARCHIMATE_LAYER_ACCENT.application, expected_color: expect.any(String) },
      ],
      [
        "/metamodel/types/Objective",
        { color: ARCHIMATE_LAYER_ACCENT.motivation, expected_color: expect.any(String) },
      ],
    ]);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("waits for each PATCH before starting the next", async () => {
    const pending: Array<() => void> = [];
    vi.mocked(api.patch).mockImplementation(
      () => new Promise((resolve) => pending.push(() => resolve({} as never))),
    );
    const { user, onApplied } = renderDialog("archimate");
    await screen.findByRole("list");
    await user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(1));
    pending[0]();
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(2));
    pending[1]();
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(3));
    expect(onApplied).not.toHaveBeenCalled();
    pending[2]();
    await waitFor(() => expect(onApplied).toHaveBeenCalledTimes(1));
  });

  it("reports a mid-run failure, still runs the rest, and stays open", async () => {
    vi.mocked(api.patch).mockImplementation((path: string) =>
      path.endsWith("/Interface")
        ? Promise.reject(new Error("Interface is locked"))
        : Promise.resolve({} as never),
    );
    const { user, onApplied, onClose } = renderDialog("archimate");
    await screen.findByRole("list");
    await user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(ta("metamodel.archimate.someFailed", { count: 1 }));
    expect(alert).toHaveTextContent("Interface: Interface is locked");
    expect(api.patch).toHaveBeenCalledTimes(3);
    expect(vi.mocked(api.patch).mock.calls[2][0]).toBe("/metamodel/types/Objective");
    expect(onApplied).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("cannot start a second run while one is in flight", async () => {
    let release: () => void = () => {};
    vi.mocked(api.patch).mockImplementationOnce(
      () => new Promise((resolve) => (release = () => resolve({} as never))),
    );
    renderDialog("archimate");
    await screen.findByRole("list");
    const apply = screen.getByRole("button", {
      name: ta("metamodel.archimate.applyCount", { count: 3 }),
    });
    // Two clicks in the same tick: the second lands before any re-render.
    fireEvent.click(apply);
    fireEvent.click(apply);
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(1));
    release();
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(3));
    // Nothing more after the single run ends.
    await new Promise((r) => setTimeout(r, 20));
    expect(api.patch).toHaveBeenCalledTimes(3);
  });

  it("says so when nothing would change", async () => {
    const done = { ...APP, color: ARCHIMATE_LAYER_ACCENT.application };
    renderDialog("archimate", [done, CUSTOM]);
    expect(await screen.findByText(ta("metamodel.archimate.nothingToChange"))).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 0 }) }),
    ).toBeDisabled();
  });
});

describe("PalettePresetDialog — Restore default colours", () => {
  it("lists and restores only the types whose colour differs from their default", async () => {
    const drifted = { ...APP, color: ARCHIMATE_LAYER_ACCENT.application };
    const { user, onApplied } = renderDialog("default", [drifted, IFACE, CUSTOM]);
    expect(
      screen.queryByRole("checkbox", { name: ta("metamodel.archimate.shadeLayers") }),
    ).not.toBeInTheDocument();
    await screen.findByRole("list");
    expect(within(changesList()).getAllByRole("listitem")).toHaveLength(1);
    await user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.restoreCount", { count: 1 }) }),
    );
    await waitFor(() => expect(onApplied).toHaveBeenCalledTimes(1));
    expect(api.patch).toHaveBeenCalledWith("/metamodel/types/Application", {
      color: "#0f7eb5",
      expected_color: expect.any(String),
    });
    expect(api.patch).toHaveBeenCalledTimes(1);
  });

  it("says so when every type already has its default", async () => {
    renderDialog("default", [APP, IFACE, CUSTOM]);
    expect(await screen.findByText(ta("metamodel.archimate.nothingToChange"))).toBeInTheDocument();
  });

  it("renders nothing while closed", () => {
    renderDialog(null);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("PalettePresetDialog — guarded batches", () => {
  it("keeps successes, reports the middle 409, and confirms refreshed remaining colours explicitly", async () => {
    const types = [APP, IFACE, GOAL];
    let current = types;
    const onClose = vi.fn();
    const onApplied = vi.fn(() => {
      current = [
        { ...APP, color: ARCHIMATE_LAYER_ACCENT.application },
        { ...IFACE, color: "#456789" },
        { ...GOAL, color: ARCHIMATE_LAYER_ACCENT.motivation },
      ];
      rerender();
    });
    const node = () => (
      <PalettePresetDialog
        preset="archimate"
        types={current}
        layerByTypeKey={layers}
        onClose={onClose}
        onApplied={onApplied}
      />
    );
    const view = renderWithProviders(node());
    const rerender = () => view.rerender(wrapWithProviders(node()));
    vi.mocked(api.patch)
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(Object.assign(new Error("type_color_changed"), { status: 409 }))
      .mockResolvedValueOnce({});
    await view.user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Interface");
    expect(alert).toHaveTextContent(ta("metamodel.archimate.colorConflict"));
    expect(api.patch).toHaveBeenCalledTimes(3);
    expect(vi.mocked(api.patch).mock.calls).toEqual([
      [
        "/metamodel/types/Application",
        { color: ARCHIMATE_LAYER_ACCENT.application, expected_color: APP.color },
      ],
      [
        "/metamodel/types/Interface",
        { color: ARCHIMATE_LAYER_ACCENT.application, expected_color: IFACE.color },
      ],
      [
        "/metamodel/types/Objective",
        { color: ARCHIMATE_LAYER_ACCENT.motivation, expected_color: GOAL.color },
      ],
    ]);
    expect(onClose).not.toHaveBeenCalled();
    const before = screen.getByRole("img", {
      name: ta("metamodel.archimate.before", { name: "Interface" }),
    });
    expect(before).toHaveAttribute("title", "#456789");
    await view.user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 1 }) }),
    );
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    expect(api.patch).toHaveBeenLastCalledWith("/metamodel/types/Interface", {
      color: ARCHIMATE_LAYER_ACCENT.application,
      expected_color: "#456789",
    });
    expect(api.patch).toHaveBeenCalledTimes(4);
  });
  it("uses the confirmed colour pairs when scopes and colours change during the run", async () => {
    let release!: () => void;
    vi.mocked(api.patch).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          release = () => resolve({});
        }),
    );
    const onClose = vi.fn(),
      onApplied = vi.fn();
    const node = (mapping: ReadonlyMap<string, ArchimateLayer>, types = [APP, IFACE, GOAL]) => (
      <PalettePresetDialog
        preset="archimate"
        types={types}
        layerByTypeKey={mapping}
        onClose={onClose}
        onApplied={onApplied}
      />
    );
    const view = renderWithProviders(node(layers));
    await view.user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );
    const newer = new Map<string, ArchimateLayer>([
      [APP.key, "business"],
      [IFACE.key, "technology"],
      [GOAL.key, "application"],
    ]);
    view.rerender(wrapWithProviders(node(newer, [APP, { ...IFACE, color: "#456789" }, GOAL])));
    expect(
      screen.getByRole("img", { name: ta("metamodel.archimate.after", { name: "Interface" }) }),
    ).toHaveAttribute("title", ARCHIMATE_LAYER_ACCENT.application);
    release();
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    expect(api.patch).toHaveBeenNthCalledWith(2, "/metamodel/types/Interface", {
      color: ARCHIMATE_LAYER_ACCENT.application,
      expected_color: IFACE.color,
    });
    expect(api.patch).toHaveBeenNthCalledWith(3, "/metamodel/types/Objective", {
      color: ARCHIMATE_LAYER_ACCENT.motivation,
      expected_color: GOAL.color,
    });
  });
  it("shows a retryable load error instead of closing when post-batch refresh fails", async () => {
    const onApplied = vi
        .fn()
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(undefined),
      onClose = vi.fn();
    const view = renderWithProviders(
      <PalettePresetDialog
        preset="archimate"
        types={[APP]}
        layerByTypeKey={layers}
        onApplied={onApplied}
        onClose={onClose}
      />,
    );
    await view.user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 1 }) }),
    );
    expect(await screen.findByText(ta("metamodel.archimate.paletteLoadError"))).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 1 }) }),
    ).toBeDisabled();
    await view.user.click(screen.getByRole("button", { name: i18n.t("common:actions.retry") }));
    await waitFor(() => expect(onApplied).toHaveBeenCalledTimes(2));
    expect(api.patch).toHaveBeenCalledOnce();
  });
});

it.each(["identity changed", "module disabled"])(
  "stops unsent rows after %s unmounts the active dialog",
  async (reason) => {
    let release!: () => void;
    vi.mocked(api.patch).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          release = () => resolve({});
        }),
    );
    const onApplied = vi.fn(),
      onClose = vi.fn();
    const node = (key: string) => (
      <PalettePresetDialog
        key={key}
        preset="archimate"
        types={[APP, IFACE, GOAL]}
        layerByTypeKey={layers}
        onApplied={onApplied}
        onClose={onClose}
      />
    );
    const view = renderWithProviders(node("admin-one"));
    await view.user.click(
      screen.getByRole("button", { name: ta("metamodel.archimate.applyCount", { count: 3 }) }),
    );
    if (reason === "identity changed") view.rerender(wrapWithProviders(node("admin-two")));
    else view.rerender(wrapWithProviders(<div />));
    await act(async () => {
      release();
    });
    expect(api.patch).toHaveBeenCalledOnce();
    expect(onApplied).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  },
);

it("shows numeric swatches and both native layer and accent family", async () => {
  const physical = new Map<string, ArchimateLayer>([
    [APP.key, "physical"],
    [IFACE.key, "other"],
  ]);
  renderWithProviders(
    <PalettePresetDialog
      preset="archimate"
      types={[APP, IFACE]}
      layerByTypeKey={physical}
      onApplied={vi.fn()}
      onClose={vi.fn()}
    />,
  );
  expect(await screen.findByText("Physical → Technology")).toBeInTheDocument();
  expect(screen.getByText("Other → Common")).toBeInTheDocument();
  expect(screen.getByText(APP.color)).toBeInTheDocument();
  expect(screen.getByText(ARCHIMATE_LAYER_ACCENT.technology)).toBeInTheDocument();
});

it.each(["loading","error"])("keeps the approved snapshot while scope reads are %s", async(status)=>{
 let release!:()=>void;
 vi.mocked(api.patch).mockImplementationOnce(()=>new Promise(resolve=>{release=()=>resolve({});}));
 const onApplied=vi.fn(),onClose=vi.fn();
 const node=(loading=false,error=false)=> <PalettePresetDialog preset="archimate" types={[APP,IFACE,GOAL]} layerByTypeKey={loading||error ? new Map():layers} skipped={loading||error ? 3:1} loading={loading} error={error} onApplied={onApplied} onClose={onClose} />;
 const view=renderWithProviders(node());
 await view.user.click(screen.getByRole("button",{name:ta("metamodel.archimate.applyCount",{count:3})}));
 view.rerender(wrapWithProviders(node(status==="loading",status==="error")));
 expect(screen.getByRole("list",{name:ta("metamodel.archimate.changesList")})).toBeInTheDocument();
 expect(screen.getByRole("button",{name:ta("metamodel.archimate.applyCount",{count:3})})).toBeDisabled();
 expect(screen.getByText(ta("metamodel.archimate.skippedTypes",{count:1}))).toBeInTheDocument();
 expect(screen.getByRole("img",{name:ta("metamodel.archimate.after",{name:"Interface"})})).toHaveAttribute("title",ARCHIMATE_LAYER_ACCENT.application);
 await act(async()=>{release();});
 await waitFor(()=>expect(onApplied).toHaveBeenCalledOnce());
 expect(api.patch).toHaveBeenCalledTimes(3);
});
it("blocks every close path during a deferred refresh-only retry",async()=>{
 let rejectRead!:(error:Error)=>void;
 const onApplied=vi.fn().mockRejectedValueOnce(new Error("offline")).mockImplementationOnce(()=>new Promise((_,reject)=>{rejectRead=reject;}));
 const onClose=vi.fn();
 const view=renderWithProviders(<PalettePresetDialog preset="archimate" types={[APP]} layerByTypeKey={layers} onApplied={onApplied} onClose={onClose} />);
 await view.user.click(screen.getByRole("button",{name:ta("metamodel.archimate.applyCount",{count:1})}));
 await screen.findByText(ta("metamodel.archimate.paletteLoadError"));
 await view.user.click(screen.getByRole("button",{name:i18n.t("common:actions.retry")}));
 expect(screen.getByRole("button",{name:i18n.t("common:actions.cancel")})).toBeDisabled();
 fireEvent.keyDown(screen.getByRole("dialog"),{key:"Escape"});
 const backdrop=document.querySelector(".MuiBackdrop-root");
 if(backdrop) fireEvent.click(backdrop);
 expect(onClose).not.toHaveBeenCalled();
 await act(async()=>{rejectRead(new Error("still offline"));});
 expect(screen.getByRole("button",{name:i18n.t("common:actions.cancel")})).toBeEnabled();
 expect(api.patch).toHaveBeenCalledOnce();
});

it("keeps the two palette sources independent and ignores subtype mappings", async () => {
  const { user } = renderDialog("archimate", [
    { ...APP, archimate_element: "node" },
    { ...GOAL, subtypes: [{ key: "one", label: "One", archimate_element: "device" }] },
  ]);
  expect(within(changesList()).getByText(ARCHIMATE_LAYER_ACCENT.application)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "4.0" }));
  expect(within(changesList()).getByText(ARCHIMATE_LAYER_ACCENT.technology)).toBeInTheDocument();
  expect(screen.getByText(/1 type skipped/)).toBeInTheDocument();
  expect(api.patch).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: /Apply to 1 type/ }));
  await waitFor(() =>
    expect(api.patch).toHaveBeenCalledExactlyOnceWith("/metamodel/types/Application", {
      color: ARCHIMATE_LAYER_ACCENT.technology,
      expected_color: APP.color,
    }),
  );
});
