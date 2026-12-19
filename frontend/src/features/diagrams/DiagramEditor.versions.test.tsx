/**
 * DiagramEditor — the version history entry in the More menu and what a
 * restore does to the editor: drop the local draft, reload the diagram through
 * the normal load path, say so. DrawIO never loads in jsdom, so the graph
 * helpers are spies and the dialog is a stub driving the editor's callbacks.
 */

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/client")>()),
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      {
        key: "Application",
        label: "Application",
        icon: "apps",
        color: "#0f7eb5",
        fields_schema: [],
      },
    ],
    relationTypes: [],
    loading: false,
  }),
}));
vi.mock("./drawio-shapes", async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>();
  return Object.fromEntries(
    Object.entries(actual).map(([k, v]) => [k, typeof v === "function" ? vi.fn() : v]),
  );
});
vi.mock("./cardLogoImage", () => ({ composeCardLogoImage: vi.fn(async () => undefined) }));

const { stub } = vi.hoisted(() => ({
  stub: (name: string) => ({ default: () => <div data-testid={name} /> }),
}));
vi.mock("@/components/CardDetailSidePanel", () => stub("side"));
vi.mock("./ColorBySelector", () => stub("color-by"));
vi.mock("@/components/cardDisplay/ShowOnCardSelector", () => stub("show-on-card"));
vi.mock("./RelationPickerDialog", () => stub("rel-picker"));
vi.mock("./InsertCardsDialog", () => stub("insert"));
vi.mock("./CreateOnDiagramDialog", () => stub("create"));
vi.mock("./ExpandMenu", () => stub("expand"));
/** The last `onRestored` the editor handed the dialog, for calls outside React's event batching. */
const { dialogProps } = vi.hoisted(() => ({
  dialogProps: { onRestored: null as null | ((result: unknown, version: number) => void) },
}));
vi.mock("./DiagramVersionsDialog", () => ({
  default: ({
    open,
    diagramId,
    unsavedChanges,
    onClose,
    onRestored,
  }: {
    open: boolean;
    diagramId: string;
    unsavedChanges?: boolean;
    onClose: () => void;
    onRestored: (result: unknown, version: number) => void;
  }) => {
    dialogProps.onRestored = onRestored;
    return open ? (
      <div
        data-testid="versions-dialog"
        data-diagram={diagramId}
        data-unsaved={String(unsavedChanges)}
      >
        <button onClick={() => onRestored({ id: diagramId, version_no: 5 }, 2)}>restore-v2</button>
        <button onClick={onClose}>close-versions</button>
      </div>
    ) : null;
  },
}));

import { api } from "@/api/client";
import { AuthProvider } from "@/hooks/AuthContext";
import i18n from "@/i18n";
import type { User } from "@/types";
import DiagramEditor from "./DiagramEditor";
import * as shapes from "./drawio-shapes";

const admin = {
  id: "u1",
  email: "a@x",
  display_name: "Admin",
  permissions: { "*": true },
  ui_preferences: {},
} as unknown as User;

const viewerOnly = {
  ...admin,
  permissions: { "diagrams.view": true },
} as unknown as User;

const DRAFT_KEY = "turbo-ea-diagram-draft-v2-u1:d1";
const twoPages = (label: string) =>
  `<mxfile><diagram id="p1" name="Page-1"><mxGraphModel><root><mxCell id="0"/>` +
  `<mxCell id="s" value="${label}"/></root></mxGraphModel></diagram>` +
  `<diagram id="p2" name="Page-2"><mxGraphModel><root><mxCell id="0"/></root></mxGraphModel></diagram></mxfile>`;

let stored: Record<string, unknown> = {};

function editorTree(user: User = admin) {
  return (
    <MemoryRouter initialEntries={["/diagrams/d1/edit"]}>
      <AuthProvider user={user} refreshUser={async () => {}}>
        <Routes>
          <Route path="/diagrams/:id/edit" element={<DiagramEditor />} />
          <Route path="/diagrams/:id" element={<div data-testid="viewer-route" />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

function renderEditor(user: User = admin) {
  return render(editorTree(user));
}

async function openVersionsFromMenu() {
  fireEvent.click(screen.getByRole("button", { name: "More actions" }));
  const menu = await screen.findByRole("menu");
  fireEvent.click(within(menu).getByRole("menuitem", { name: /Version history/ }));
  return screen.findByTestId("versions-dialog");
}

const diagramLoads = () =>
  vi.mocked(api.get).mock.calls.filter(([p]) => p === "/diagrams/d1").length;

beforeEach(() => {
  localStorage.clear();
  stored = { xml: twoPages("current") };
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path === "/diagrams/d1")
      return { id: "d1", name: "Landscape", kind: "drawio", type: "free", data: stored };
    return [];
  });
  vi.mocked(shapes.scanDiagramItems).mockReturnValue({
    pendingCards: [],
    pendingRels: [],
    syncedFS: [],
    syncedChildren: [],
  } as never);
  vi.mocked(shapes.scanSyncedRelationEdges).mockReturnValue([]);
  vi.mocked(shapes.applyViewToGraph).mockReturnValue({ restored: 0, painted: 0 } as never);
  vi.mocked(shapes.readCardCellBoxes).mockReturnValue([]);
});
afterEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.patch).mockReset();
  localStorage.clear();
});

describe("DiagramEditor version history", () => {
  it("offers Version history in the More menu, as a MenuItem, and opens the dialog for this diagram", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    expect(screen.queryByTestId("versions-dialog")).toBeNull();

    const dialog = await openVersionsFromMenu();
    expect(dialog.dataset.diagram).toBe("d1");
    expect(dialog.dataset.unsaved).toBe("false");
    // The menu closed behind it.
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());

    fireEvent.click(within(dialog).getByText("close-versions"));
    await waitFor(() => expect(screen.queryByTestId("versions-dialog")).toBeNull());
  });

  it("warns about a recoverable draft and keeps it when history closes", async () => {
    const draft = JSON.stringify({ xml: twoPages("unsaved"), savedAt: new Date().toISOString() });
    localStorage.setItem(DRAFT_KEY, draft);
    renderEditor();
    await screen.findByText("Landscape");
    const dialog = await openVersionsFromMenu();
    expect(dialog.dataset.unsaved).toBe("true");
    fireEvent.click(within(dialog).getByText("close-versions"));
    expect(localStorage.getItem(DRAFT_KEY)).toBe(draft);
    expect(diagramLoads()).toBe(1);
  });

  it("tells the dialog when DrawIO holds unsaved changes", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    const frame = document.querySelector("iframe")!;
    (frame.contentWindow as unknown as { __turboUi: unknown }).__turboUi = {
      editor: { modified: true },
    };

    const dialog = await openVersionsFromMenu();
    expect(dialog.dataset.unsaved).toBe("true");
  });

  it("after a restore drops the local draft, reloads the diagram and says which version came back", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    expect(diagramLoads()).toBe(1);
    const dialog = await openVersionsFromMenu();

    // What the server now holds, and a draft of the replaced canvas.
    stored = { xml: twoPages("restored") };
    localStorage.setItem(
      DRAFT_KEY,
      JSON.stringify({ xml: twoPages("unsaved edit"), savedAt: new Date().toISOString() }),
    );
    fireEvent.click(within(dialog).getByText("restore-v2"));

    expect(await screen.findByText("Version 2 restored.")).toBeInTheDocument();
    await waitFor(() => expect(diagramLoads()).toBe(2));
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
    await screen.findByText("Landscape");
    // No draft banner fighting the restored file, and the dialog is gone.
    expect(screen.queryByText(/were found locally/)).toBeNull();
    expect(screen.queryByTestId("versions-dialog")).toBeNull();
  });

  it("is not reachable without diagrams.manage: the editor sends the reader to the viewer", async () => {
    renderEditor(viewerOnly);
    expect(await screen.findByTestId("viewer-route")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "More actions" })).toBeNull();
    expect(screen.queryByText("Version history")).toBeNull();
  });

  it.each(["waiting export", "two patches", "two exports"])(
    "keeps history unavailable until every save settles (%s)",
    async (overlap) => {
      renderEditor();
      await screen.findByText("Landscape");
      const message = (event: string, label: string) =>
        act(() => {
          window.dispatchEvent(
            new MessageEvent("message", {
              origin: window.location.origin,
              data: JSON.stringify({ event, xml: twoPages(label), data: label }),
            }),
          );
        });
      const finish: (() => void)[] = [];
      const hold = () => new Promise<void>((resolve) => finish.push(resolve));
      vi.mocked(api.patch).mockImplementationOnce(hold).mockImplementationOnce(hold);
      message("save", "A");
      fireEvent.click(screen.getByRole("button", { name: "More actions" }));
      const history = await screen.findByRole("menuitem", { name: /Version history/ });
      expect(history).toHaveAttribute("aria-disabled", "true");
      if (overlap === "two exports") message("save", "B");
      message("export", "A");
      if (overlap !== "two exports") message("save", "B");
      if (overlap === "two patches") message("export", "B");
      expect(history).toHaveAttribute("aria-disabled", "true");
      await act(async () => finish[0]());
      expect(history).toHaveAttribute("aria-disabled", "true");
      if (overlap !== "two patches") message("export", "B");
      for (const [index, label] of ["A", "B"].entries()) {
        expect(api.patch).toHaveBeenNthCalledWith(index + 1, "/diagrams/d1", {
          data: expect.objectContaining({ xml: twoPages(label), thumbnail: label }),
        });
      }
      expect(history).toHaveAttribute("aria-disabled", "true");
      await act(async () => finish[1]());
      expect(history).not.toHaveAttribute("aria-disabled");
    },
  );

  const post = (event: string, extra: Record<string, unknown> = {}) =>
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: window.location.origin,
          data: JSON.stringify({ event, ...extra }),
        }),
      );
    });

  function postSecondSave(exit: string) {
    if (exit === "modified exit" || exit === "export pending") {
      post("exit", { modified: true, xml: twoPages("B") });
    } else {
      post("save", { xml: twoPages("B"), exit: exit === "save and exit" });
      post("export", { data: "B" });
      if (exit === "plain exit") post("exit", { modified: false });
    }
  }

  it.each(["save and exit", "modified exit", "plain exit", "export pending", "toolbar"])(
    "keeps the viewer out of reach until queued writes finish (%s)",
    async (exit) => {
      renderEditor();
      await screen.findByText("Landscape");
      const commits: string[] = [];
      const finish: (() => void)[] = [];
      const hold = (_path: string, body?: unknown) =>
        new Promise<void>((resolve) => {
          finish.push(() => {
            commits.push((body as { data: { xml: string } }).data.xml);
            resolve();
          });
        });
      vi.mocked(api.patch).mockImplementationOnce(hold).mockImplementationOnce(hold);
      post("save", { xml: twoPages("A") });
      if (exit !== "export pending") post("export", { data: "A" });
      postSecondSave(exit);
      if (exit === "toolbar") {
        expect(screen.getByRole("button", { name: "arrow_back" })).toBeDisabled();
      }
      expect(screen.queryByTestId("viewer-route")).toBeNull();
      if (exit === "export pending") {
        expect(api.patch).not.toHaveBeenCalled();
        post("export", { data: "A" });
      }
      // The second request cannot finish before A: its PATCH hasn't even started.
      expect(api.patch).toHaveBeenCalledTimes(1);
      await act(async () => finish[0]());
      expect(commits).toEqual([twoPages("A")]);
      expect(api.patch).toHaveBeenCalledTimes(2);
      expect(screen.queryByTestId("viewer-route")).toBeNull();
      await act(async () => finish[1]());
      expect(commits).toEqual([twoPages("A"), twoPages("B")]);
      if (exit === "toolbar") fireEvent.click(screen.getByRole("button", { name: "arrow_back" }));
      expect(await screen.findByTestId("viewer-route")).toBeInTheDocument();
    },
  );

  it("keeps the editor and draft on a failed write even if a later Save and Exit succeeds", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    localStorage.setItem(DRAFT_KEY, "recoverable");
    let fail!: (error: Error) => void;
    vi.mocked(api.patch)
      .mockReturnValueOnce(
        new Promise<void>((_, reject) => {
          fail = reject;
        }),
      )
      .mockResolvedValueOnce({});
    post("save", { xml: twoPages("A") });
    post("export", { data: "A" });
    postSecondSave("save and exit");
    await act(async () => fail(new Error("offline")));
    expect(screen.queryByTestId("viewer-route")).toBeNull();
    expect(screen.getByText("Save failed")).toBeInTheDocument();
    expect(localStorage.getItem(DRAFT_KEY)).toBe("recoverable");
    expect(api.patch).toHaveBeenCalledTimes(2);
  });

  it("reloads the editor on every restore, not only the first", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    for (const n of [2, 3]) {
      const dialog = await openVersionsFromMenu();
      fireEvent.click(within(dialog).getByText("restore-v2"));
      await waitFor(() => expect(diagramLoads()).toBe(n));
      await screen.findByText("Landscape");
      await waitFor(() => expect(screen.queryByTestId("versions-dialog")).toBeNull());
    }
  });

  it("lets the reader dismiss the restore notice", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    const dialog = await openVersionsFromMenu();
    fireEvent.click(within(dialog).getByText("restore-v2"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Version 2 restored.");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });

  it("words the restore notice in the language the reader has switched to", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    const dialog = await openVersionsFromMenu();
    try {
      await act(async () => {
        i18n.addResource(
          "de",
          "diagrams",
          "versions.restored",
          "Version {{version}} wiederhergestellt.",
        );
        await i18n.changeLanguage("de");
      });
      fireEvent.click(within(dialog).getByText("restore-v2"));
      const notice = i18n.t("versions.restored", { ns: "diagrams", lng: "de", version: 2 });
      expect(notice).not.toBe("Version 2 restored.");
      expect(await screen.findByRole("alert")).toHaveTextContent(notice);
    } finally {
      await act(async () => {
        await i18n.changeLanguage("en");
      });
    }
  });

  it("opens another diagram's editor afresh, offering that diagram's own local draft", async () => {
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path === "/diagrams/d1")
        return { id: "d1", name: "Landscape", kind: "drawio", type: "free", data: stored };
      if (path === "/diagrams/d2")
        return { id: "d2", name: "Other", type: "free", data: { xml: twoPages("server") } };
      return [];
    });
    localStorage.setItem(
      "turbo-ea-diagram-draft-v2-u1:d2",
      JSON.stringify({ xml: twoPages("unsaved edit"), savedAt: new Date().toISOString() }),
    );
    function OpenOther() {
      const navigate = useNavigate();
      return <button onClick={() => navigate("/diagrams/d2/edit")}>open-d2</button>;
    }
    render(
      <MemoryRouter initialEntries={["/diagrams/d1/edit"]}>
        <AuthProvider user={admin} refreshUser={async () => {}}>
          <Routes>
            <Route
              path="/diagrams/:id/edit"
              element={
                <>
                  <OpenOther />
                  <DiagramEditor />
                </>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );
    await screen.findByText("Landscape");
    expect(screen.queryByText(/were found locally/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "open-d2" }));
    expect(await screen.findByText("Other")).toBeInTheDocument();
    expect(await screen.findByText(/were found locally/)).toBeInTheDocument();
  });

  it("tells the dialog there is unsaved work while cards or relations wait to be synced", async () => {
    vi.mocked(shapes.scanDiagramItems).mockReturnValue({
      pendingCards: [{ cellId: "c1", tempId: "p1", type: "Application", name: "New app" }],
      pendingRels: [],
      syncedFS: [],
      syncedChildren: [],
    } as never);
    renderEditor();
    await screen.findByText("Landscape");
    // DrawIO itself reports nothing unsaved.
    (
      document.querySelector("iframe")!.contentWindow as unknown as { __turboUi: unknown }
    ).__turboUi = {
      editor: { modified: false },
    };
    // Opening the sync panel scans the canvas: one card waits to be synced.
    fireEvent.click(
      screen.getByLabelText("Synchronise diagram with inventory").querySelector("button")!,
    );
    expect(await screen.findByLabelText("1 unsynced change — click to review")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "close" }));
    await screen.findByRole("button", { name: "More actions" });

    const dialog = await openVersionsFromMenu();
    expect(dialog.dataset.unsaved).toBe("true");
  });

  it("tells the dialog nothing is unsaved when the DrawIO frame cannot be read", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    Object.defineProperty(document.querySelector("iframe")!, "contentWindow", {
      get() {
        throw new Error("frame not ready");
      },
      configurable: true,
    });
    const dialog = await openVersionsFromMenu();
    expect(dialog.dataset.unsaved).toBe("false");
  });

  it.each([
    { hasPending: true, unavailable: false },
    { hasPending: false, unavailable: false },
    { hasPending: true, unavailable: true },
    { hasPending: false, unavailable: true },
  ])(
    "reviews restored changes without exposing hidden items, pending=$hasPending offline=$unavailable",
    async ({ hasPending, unavailable }) => {
      renderEditor();
      await screen.findByText("Landscape");
      const previous = document.querySelector("iframe")!.contentWindow;
      const dialog = await openVersionsFromMenu();
      stored = { xml: twoPages("restored"), notation: "archimate" };
      fireEvent.click(within(dialog).getByText("restore-v2"));
      await screen.findByText("Landscape");
      const frame = document.querySelector("iframe")!;
      expect(frame.contentWindow).not.toBe(previous);
      vi.mocked(api.get).mockImplementation(async (path: string) => {
        if (unavailable && path.startsWith("/relations?card_ids=")) throw new Error("Offline");
        if (path.startsWith("/cards?ids=")) {
          return {
            items: [{ id: "live", type: "Application", name: "After rename" }],
            withheld_ids: ["hidden"],
          };
        }
        return [];
      });
      vi.mocked(shapes.scanDiagramItems).mockReturnValue({
        pendingCards: hasPending
          ? [{ cellId: "p", tempId: "pending-1", type: "Application", name: "Pending app" }]
          : [],
        pendingRels: [],
        syncedChildren: [],
        syncedFS: ["live", "hidden", "deleted"].map((id) => ({
          cardId: id,
          cellId: id,
          type: "Application",
          name: id,
        })),
      } as never);
      vi.mocked(shapes.collectExistingCardCellIds).mockReturnValue([]);
      vi.mocked(shapes.collectExistingEdgeRelations).mockReturnValue([]);
      Object.defineProperty(frame, "contentWindow", {
        value: { Draw: { loadPlugin: vi.fn() }, postMessage: vi.fn() },
        configurable: true,
      });
      vi.useFakeTimers();
      try {
        act(() => {
          for (const event of ["save", "export"]) {
            window.dispatchEvent(
              new MessageEvent("message", {
                origin: window.location.origin,
                source: previous,
                data: JSON.stringify({ event, xml: twoPages("old") }),
              }),
            );
          }
          window.dispatchEvent(
            new MessageEvent("message", {
              origin: window.location.origin,
              data: JSON.stringify({ event: "init" }),
            }),
          );
        });
        await act(async () => {
          await vi.advanceTimersByTimeAsync(250);
        });
        await act(async () => {
          await vi.advanceTimersByTimeAsync(650);
        });
        if (hasPending) expect(screen.getByText("Pending app")).toBeInTheDocument();
        if (unavailable) {
          expect(screen.getByText(/could not compare/i)).toBeInTheDocument();
          expect(screen.queryByText("deleted")).toBeNull();
          expect(screen.queryByText(i18n.t("sync.allInSync", { ns: "diagrams" }))).toBeNull();
        } else {
          expect(screen.getByText("After rename")).toBeInTheDocument();
          expect(screen.getByText("deleted")).toBeInTheDocument();
        }
        expect(screen.queryByText("hidden")).toBeNull();
        expect(api.patch).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalled();
        expect(api.delete).not.toHaveBeenCalled();
      } finally {
        vi.useRealTimers();
      }
    },
  );

  it("blocks writes until a restored page passes comparison, including retry and a page switch", async () => {
    renderEditor();
    await screen.findByText("Landscape");
    const dialog = await openVersionsFromMenu();
    fireEvent.click(within(dialog).getByText("restore-v2"));
    await screen.findByText("Landscape");
    const frame = document.querySelector("iframe")!;
    const showPage = (name: string) =>
      vi.mocked(shapes.scanDiagramItems).mockReturnValue({
        pendingCards: [{ cellId: "p", tempId: "pending-1", type: "Application", name }],
        pendingRels: [],
        syncedChildren: [],
        syncedFS: [{ cardId: "live", cellId: "live", type: "Application", name: "Live" }],
      } as never);
    showPage("Pending on first page");
    vi.mocked(shapes.collectExistingCardCellIds).mockReturnValue([]);
    vi.mocked(shapes.collectExistingEdgeRelations).mockReturnValue([]);
    Object.defineProperty(frame, "contentWindow", {
      value: { Draw: { loadPlugin: vi.fn() }, postMessage: vi.fn() },
      configurable: true,
    });
    let resolveCheck!: (rows: never[]) => void;
    let rejectCheck!: (reason: Error) => void;
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path.startsWith("/cards?ids="))
        return { items: [{ id: "live", name: "Live", type: "Application" }] };
      if (path.startsWith("/relations?card_ids="))
        return new Promise<never[]>((resolve, reject) => {
          resolveCheck = resolve;
          rejectCheck = reject;
        });
      return [];
    });
    const checkWrites = (enabled: boolean) => {
      for (const name of [/Push all/, /Push to inventory/]) {
        const button = screen.getByRole("button", { name });
        if (enabled) expect(button).toBeEnabled();
        else expect(button).toBeDisabled();
      }
      expect(screen.getByRole("button", { name: "close" })).toBeEnabled();
    };
    vi.useFakeTimers();
    try {
      act(() => {
        window.dispatchEvent(
          new MessageEvent("message", {
            origin: window.location.origin,
            data: JSON.stringify({ event: "init" }),
          }),
        );
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(250);
      });
      fireEvent.click(
        screen.getByLabelText("Synchronise diagram with inventory").querySelector("button")!,
      );
      checkWrites(false);
      // Request the check before the initial delayed scan, then change page.
      fireEvent.click(screen.getByRole("button", { name: /Check updates/ }));
      checkWrites(false);
      await act(async () => rejectCheck(new Error("offline")));
      expect(screen.getByText(/could not compare/i)).toBeInTheDocument();
      checkWrites(false);
      fireEvent.click(screen.getByRole("button", { name: /Check updates/ }));
      checkWrites(false);
      await act(async () => resolveCheck([]));
      checkWrites(true);
      expect(screen.queryByText(/could not compare/i)).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "close" }));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(350);
      });
      showPage("Pending on second page");
      const handlers = vi.mocked(shapes.attachCellLifecycleListeners).mock.calls[0][1];
      act(() => handlers.onRootChanged!());
      fireEvent.click(screen.getByLabelText(/unsynced change/).querySelector("button")!);
      expect(screen.getByText("Pending on second page")).toBeInTheDocument();
      checkWrites(false);
      await act(async () => resolveCheck([]));
      checkWrites(true);
      // The first page's scheduled scan must not invalidate the current page.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(350);
      });
      checkWrites(true);
      expect(api.patch).not.toHaveBeenCalled();
      expect(api.post).not.toHaveBeenCalled();
      expect(api.delete).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("writes no draft of the replaced canvas once a restore is accepted, even before the reload", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderEditor();
      await screen.findByText("Landscape");
      await openVersionsFromMenu();
      (
        document.querySelector("iframe")!.contentWindow as unknown as { __turboUi: unknown }
      ).__turboUi = {
        editor: { modified: true },
        getFileData: () => twoPages("unsaved edit"),
      };
      // The dialog reports the restore from its awaited request, outside any
      // event handler, so React reloads the editor on a later task; the 5 s
      // autosave can tick in between.
      dialogProps.onRestored!({ id: "d1", version_no: 5 }, 2);
      vi.advanceTimersByTime(5000);
      expect(localStorage.getItem(DRAFT_KEY)).toBeNull();

      expect(await screen.findByText("Version 2 restored.")).toBeInTheDocument();
      await waitFor(() => expect(diagramLoads()).toBe(2));
      await screen.findByText("Landscape");
      expect(screen.queryByText(/were found locally/)).toBeNull();
    } finally {
      await act(async () => {});
      vi.useRealTimers();
    }
  });
});


describe("DrawIO draft ownership", () => {
  const legacyKey = "turbo-ea-diagram-draft-d1";
  const otherKey = "turbo-ea-diagram-draft-v2-u2:d1";
  const draft = () => JSON.stringify({ xml: twoPages("private unsaved"), savedAt: new Date().toISOString() });

  it("ignores legacy and another account's draft without removing either", async () => {
    const raw = draft();
    localStorage.setItem(legacyKey, raw);
    localStorage.setItem(otherKey, raw);
    renderEditor();
    await screen.findByText("Landscape");
    expect(screen.queryByText(/were found locally/)).toBeNull();
    expect(localStorage.getItem(legacyKey)).toBe(raw);
    expect(localStorage.getItem(otherKey)).toBe(raw);
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it("recovers the owner's draft after refresh without offering it to another account", async () => {
    const raw = draft();
    localStorage.setItem(DRAFT_KEY, raw);
    const first = renderEditor();
    await screen.findByText(/were found locally/);
    first.unmount();
    const second = renderEditor({ ...admin, id: "u2" });
    await screen.findByText("Landscape");
    expect(screen.queryByText(/were found locally/)).toBeNull();
    expect(localStorage.getItem(DRAFT_KEY)).toBe(raw);
    second.unmount();
    renderEditor();
    await screen.findByText(/were found locally/);
  });

  it("discards only the owner's draft and leaves legacy and other users intact", async () => {
    const raw = draft();
    for (const key of [DRAFT_KEY, legacyKey, otherKey]) localStorage.setItem(key, raw);
    renderEditor();
    await screen.findByText(/were found locally/);
    fireEvent.click(screen.getByRole("button", { name: /Discard/i }));
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
    expect(localStorage.getItem(otherKey)).toBe(raw);
    expect(localStorage.getItem(legacyKey)).toBe(raw);
  });

  it("removes a previous identity's banner and canvas on identity change", async () => {
    localStorage.setItem(DRAFT_KEY, draft());
    const rendered = renderEditor();
    await screen.findByText(/were found locally/);
    const oldFrame = document.querySelector("iframe");
    rendered.rerender(editorTree({ ...admin, id: "u2" }));
    await screen.findByText("Landscape");
    expect(screen.queryByText(/were found locally/)).toBeNull();
    expect(document.querySelector("iframe")).not.toBe(oldFrame);
    expect(localStorage.getItem(DRAFT_KEY)).not.toBeNull();
    expect(localStorage.getItem(otherKey)).toBeNull();
  });

  it("ignores a previous editor's version-restore callback after identity changes", async () => {
    const raw = draft();
    const rendered = renderEditor();
    await screen.findByText("Landscape");
    await openVersionsFromMenu();
    const lateRestore = dialogProps.onRestored!;
    rendered.rerender(editorTree({ ...admin, id: "u2" }));
    await screen.findByText("Landscape");
    localStorage.setItem(DRAFT_KEY, raw);
    localStorage.setItem(otherKey, raw);
    await act(async () => lateRestore({}, 2));
    expect(localStorage.getItem(DRAFT_KEY)).toBe(raw);
    expect(localStorage.getItem(otherKey)).toBe(raw);
    expect(screen.queryByText("Version 2 restored.")).toBeNull();
  });

  it("does not serialize the old canvas under the next account", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const rendered = renderEditor();
      await screen.findByText("Landscape");
      const serialize = vi.fn(() => twoPages("private A canvas"));
      (document.querySelector("iframe")!.contentWindow as unknown as { __turboUi: unknown }).__turboUi = {
        editor: { modified: true }, getFileData: serialize,
      };
      await act(async () => vi.advanceTimersByTime(5000));
      const owned = localStorage.getItem(DRAFT_KEY);
      expect(owned).toContain("private A canvas");
      rendered.rerender(editorTree({ ...admin, id: "u2" }));
      await screen.findByText("Landscape");
      const before = serialize.mock.calls.length;
      await act(async () => vi.advanceTimersByTime(5000));
      expect(serialize).toHaveBeenCalledTimes(before);
      expect(localStorage.getItem(DRAFT_KEY)).toBe(owned);
      expect(localStorage.getItem(otherKey)).toBeNull();
    } finally { vi.useRealTimers(); }
  });

  it.each(["unmount", "identity change"])("keeps queued B recoverable after %s while PATCH A finishes late", async (exit) => {
    const rendered = renderEditor();
    await screen.findByText("Landscape");
    let finish!: () => void;
    vi.mocked(api.patch).mockImplementationOnce(() => new Promise<void>((resolve) => { finish = resolve; }));
    const message = (event: string, xml: string) => act(() => window.dispatchEvent(new MessageEvent("message", {
      origin: window.location.origin, data: JSON.stringify({ event, xml, data: "thumbnail" }),
    })));
    message("save", twoPages("A"));
    message("export", twoPages("A"));
    message("save", twoPages("B"));
    message("export", twoPages("B"));
    expect(api.patch).toHaveBeenCalledTimes(1);
    if (exit === "unmount") rendered.unmount();
    else {
      rendered.rerender(editorTree({ ...admin, id: "u2" }));
      await screen.findByText("Landscape");
    }
    const raw = localStorage.getItem(DRAFT_KEY);
    expect(JSON.parse(raw!)).toMatchObject({ xml: twoPages("B") });
    await act(async () => finish());
    expect(api.patch).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem(DRAFT_KEY)).toBe(raw);
    expect(localStorage.getItem(otherKey)).toBeNull();
    if (exit !== "unmount") rendered.unmount();
    stored = { xml: twoPages("A") };
    const previousGet = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      const value = await previousGet(path, options);
      return path === "/diagrams/d1" ? { ...(value as object), updated_at: "2999-01-01T00:00:00Z" } : value;
    });
    renderEditor();
    await screen.findByText(/were found locally/);
  });

  it("does not replace a newer owner's draft when preserving the queued save", async () => {
    const rendered = renderEditor();
    await screen.findByText("Landscape");
    const newer = JSON.stringify({ xml: twoPages("newer"), savedAt: "2999-01-01T00:00:00Z" });
    localStorage.setItem(DRAFT_KEY, newer);
    let finish!: () => void;
    vi.mocked(api.patch).mockImplementationOnce(() => new Promise<void>((resolve) => { finish = resolve; }));
    for (const xml of [twoPages("A"), twoPages("B")]) {
      for (const event of ["save", "export"]) act(() => window.dispatchEvent(new MessageEvent("message", {
        origin: window.location.origin, data: JSON.stringify({ event, xml, data: "thumbnail" }),
      })));
    }
    rendered.unmount();
    await act(async () => finish());
    expect(localStorage.getItem(DRAFT_KEY)).toBe(newer);
    expect(api.patch).toHaveBeenCalledTimes(1);
  });

  it("loads the editor when draft storage is unavailable", async () => {
    const read = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("Unavailable"); });
    try {
      renderEditor();
      await screen.findByText("Landscape");
      expect(screen.queryByText(/were found locally/)).toBeNull();
    } finally { read.mockRestore(); }
  });
});
