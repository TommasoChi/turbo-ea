import { act, waitFor } from "@testing-library/react";
import { mockApi } from "@/test/apiMock";
import { hookState } from "@/test/hooks";
import { renderWithProviders } from "@/test/render";
import DiagramEditor from "./DiagramEditor";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));

beforeEach(() => {
  mockApi.reset();
  hookState.reset();
  localStorage.clear();
});

describe("DiagramEditor — messages to the DrawIO frame", () => {
  it("targets the DrawIO origin, never the wildcard", async () => {
    mockApi.lenient([]);
    mockApi.on("get", "/diagrams/d1", { id: "d1", name: "Classic", type: "free", data: { xml: "<mxGraphModel/>" } });
    renderWithProviders(<DiagramEditor />, {
      route: "/diagrams/d1/edit",
      routes: [{ path: "/diagrams/:id/edit" }],
    });
    let frame: HTMLIFrameElement | null = null;
    await waitFor(() => {
      frame = document.querySelector("iframe");
      expect(frame?.contentWindow).toBeTruthy();
    });
    const post = vi.spyOn(frame!.contentWindow!, "postMessage").mockImplementation(() => {});

    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          data: JSON.stringify({ event: "init" }),
          origin: window.location.origin,
        }),
      );
    });

    await waitFor(() => expect(post).toHaveBeenCalled());
    const [payload, target] = post.mock.calls[0] as [string, string];
    expect(JSON.parse(payload).action).toBe("load");
    expect(target).toBe(window.location.origin);
  });
});

it.each([false, true])("opens the picker only from the live menu (document replaced: %s)", async (replaced) => {
  mockApi.lenient([]);
  mockApi.on("get", "/diagrams/d1", { id: "d1", name: "Classic", type: "free", data: { xml: "<mxGraphModel/>" } });
  const { queryByRole, getByRole } = renderWithProviders(<DiagramEditor />, {
    route: "/diagrams/d1/edit",
    routes: [{ path: "/diagrams/:id/edit" }],
  });
  await waitFor(() => expect(document.querySelector("iframe")?.contentWindow).toBeTruthy());
  const frame = document.querySelector("iframe")!;
  const child = frame.contentWindow!;
  const graph = {
    container: document.createElement("div"),
    view: { scale: 1, translate: { x: 0, y: 0 } },
    getSwimlaneAt: () => null,
  };
  const menus = { createPopupMenu: vi.fn() };
  const ui = { menus, editor: { graph } };
  Object.assign(child, {
    Draw: { loadPlugin: (install: (plugin: typeof ui) => void) => install(ui) },
    mxEvent: { getClientX: () => 10, getClientY: () => 20 },
  });
  const send = (source: Window, event: string, origin = window.location.origin) =>
    window.dispatchEvent(new MessageEvent("message", { data: JSON.stringify({ event }), source, origin }));

  vi.useFakeTimers();
  try {
    act(() => {
      send(window, "insertCard");
      send(child, "insertCard", "https://other.invalid");
      send(child, "init");
    });
    expect(queryByRole("dialog")).toBeNull();

    const items = new Map<string, () => void>();
    menus.createPopupMenu({
      addSeparator: vi.fn(),
      addItem: (label: string, _icon: unknown, select: () => void) => items.set(label, select),
    }, null, new MouseEvent("contextmenu"));
    const insert = items.get("Insert Existing Card\u2026")!;
    act(() => insert());
    if (replaced) {
      Object.defineProperty(frame, "contentDocument", { value: document.implementation.createHTMLDocument() });
    }
    await act(async () => vi.advanceTimersByTimeAsync(0));
    if (replaced) expect(queryByRole("dialog")).toBeNull();
    else expect(getByRole("dialog")).toHaveTextContent("Insert Cards");
  } finally {
    vi.useRealTimers();
  }
});
