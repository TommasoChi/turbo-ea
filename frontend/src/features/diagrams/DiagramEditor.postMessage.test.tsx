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
