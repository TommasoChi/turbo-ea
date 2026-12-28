/**
 * "Update all" on the Extensions page: when the button is offered, and how a
 * run is wired into the page (the queue and the dialog have their own tests).
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ExtensionsAdmin from "./ExtensionsAdmin";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn(), upload: vi.fn() },
  isAbortError: () => false,
  ApiError: class ApiError extends Error {},
}));
vi.mock("@/hooks/useMetamodel", () => ({
  invalidateCache: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("@/hooks/useExtensionCapabilities", async (original) => ({
  ...(await original<typeof import("@/hooks/useExtensionCapabilities")>()),
  invalidateExtensionCapabilities: vi.fn(),
}));

import { api } from "@/api/client";
import { invalidateExtensionCapabilities } from "@/hooks/useExtensionCapabilities";
import { invalidateCache } from "@/hooks/useMetamodel";
import { communityCatalog, communityItem } from "@/test/fixtures/community";

const CATALOG = "/admin/extensions/store/catalog";
const COMMUNITY = "/admin/extensions/community/catalog";

const storeItem = (key: string, name: string, over = {}) => ({
  key,
  name,
  description: "",
  price: "",
  payment_link: "",
  version: "1.1.0",
  installed_version: "1.0.0",
  update_available: true,
  entitlement_state: "free",
  free: true,
  ...over,
});
const extension = (key: string, name: string, status = "installed") => ({
  key,
  name,
  version: "1.0.0",
  status,
  enabled: true,
  capabilities: [],
  entitlement: { state: "free" },
});

let items: ReturnType<typeof storeItem>[];
let extensions: ReturnType<typeof extension>[];
let configured: boolean;
let reachable: boolean;
let community: unknown;
/** Uploads whose apply was posted. */
let applied: Set<string>;

const callsTo = (path: string) =>
  vi.mocked(api.get).mock.calls.filter(([called]) => called === path).length;

async function getResponse(path: string) {
  switch (path) {
    case "/admin/extensions":
      return extensions as never;
    case CATALOG:
      return {
        configured,
        reachable,
        store_url: configured ? "https://store.test" : "",
        items,
      } as never;
    case COMMUNITY:
      return community as never;
    case "/settings/date-format":
      return { date_format: "YYYY-MM-DD" } as never;
  }
  if (path.startsWith("/admin/extensions/install/")) {
    const id = path.split("/")[4];
    return { id, status: applied.has(id) ? "installed" : "previewed", diff: {} } as never;
  }
  throw new Error(`unexpected GET ${path}`);
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  sessionStorage.clear();
  items = [storeItem("alpha", "Alpha"), storeItem("beta", "Beta")];
  extensions = [extension("alpha", "Alpha"), extension("beta", "Beta")];
  configured = true;
  reachable = true;
  community = communityCatalog({ items: [] });
  applied = new Set();
  vi.mocked(api.get).mockImplementation(getResponse);
  vi.mocked(api.post).mockImplementation(async (path: string, body?: unknown) => {
    if (path === "/admin/extensions/store/install") {
      const id =
        (body as { key: string }).key === "alpha"
          ? "11111111-1111-4111-8111-111111111111"
          : "22222222-2222-4222-8222-222222222222";
      return { id, filename: `${id}.teax`, status: "verifying" } as never;
    }
    const id = path.split("/")[4];
    applied.add(id);
    return { id, status: "applying" } as never;
  });
});

afterEach(() => {
  vi.useRealTimers();
});

function renderPage(path = "/admin/extensions") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ExtensionsAdmin />
    </MemoryRouter>,
  );
}

const updateAllButton = () => screen.queryByRole("button", { name: /Update all/, hidden: true });
const click = (element: HTMLElement) => fireEvent.click(element);
const tick = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

describe("ExtensionsAdmin — Update all button", () => {
  it("keeps local installs available without Store downloads when unconfigured", async () => {
    configured = false;
    reachable = false;
    items = [];
    community = communityCatalog({ enabled: false, items: [] });
    renderPage("/admin/extensions?tab=store");
    expect(await screen.findByText(/No extension store is configured/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Install from file/ })).toBeEnabled();
    expect(updateAllButton()).toBeNull();
    expect(screen.queryByRole("tab", { name: "Store" })).toBeNull();
    expect(
      vi
        .mocked(api.get)
        .mock.calls.map(([path]) => path)
        .filter((path) => path.startsWith("/admin/extensions/store/") || /^https?:/.test(path)),
    ).toEqual([CATALOG]);
    expect(api.post).not.toHaveBeenCalled();
  });

  it("counts the store updates it can run, on both tabs", async () => {
    items.push(
      storeItem("gamma", "Gamma", { free: false, entitlement_state: "expired" }),
      storeItem("delta", "Delta", { update_available: false }),
    );
    renderPage();
    expect(await screen.findByRole("button", { name: /Update all \(2\)$/ })).toBeEnabled();
    click(screen.getByRole("tab", { name: "Installed" }));
    expect(screen.getByRole("button", { name: /Update all \(2\)$/ })).toBeEnabled();

    click(screen.getByRole("button", { name: /Update all/ }));
    const dialog = await screen.findByRole("dialog", { name: "Update 2 extensions?" });
    expect(api.post).not.toHaveBeenCalled();
    const left = within(dialog).getByRole("region", { name: "Not included" });
    expect(within(left).getByText("Gamma")).toBeInTheDocument();
    expect(within(dialog).queryByText("Delta")).not.toBeInTheDocument();
  });

  it("is absent when only the community library has an update", async () => {
    items = [storeItem("alpha", "Alpha", { update_available: false })];
    community = communityCatalog({
      items: [communityItem({ installed_version: "1.0.0", update_available: true })],
    });
    renderPage();
    expect(await screen.findByText("ISO 27001 controls")).toBeInTheDocument();
    expect(updateAllButton()).toBeNull();
  });

  it("is absent when the store cannot be reached", async () => {
    reachable = false;
    renderPage();
    expect(await screen.findByText(/could not be reached/)).toBeInTheDocument();
    expect(updateAllButton()).toBeNull();
  });

  it("is disabled while a single install is in flight, from its first request on", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let answerPost!: (row: unknown) => void;
    vi.mocked(api.post).mockReturnValueOnce(
      new Promise((resolve) => {
        answerPost = resolve;
      }) as never,
    );
    renderPage();
    click((await screen.findAllByRole("button", { name: /Update to 1\.1\.0/ }))[0]);
    await waitFor(() => expect(updateAllButton()).toBeDisabled());
    await act(async () =>
      answerPost({
        id: "11111111-1111-4111-8111-111111111111",
        filename: "a.teax",
        status: "verifying",
      }),
    );
    expect(updateAllButton()).toBeDisabled();
  });
});

describe("ExtensionsAdmin — an Update all run", () => {
  async function openReview() {
    click(await screen.findByRole("button", { name: /Update all/ }));
    return screen.findByRole("dialog", { name: "Update 2 extensions?" });
  }

  it("updates every extension, blocks the page meanwhile, then refreshes it once", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    // A locally installed internal extension is absent from the filtered Store response.
    extensions.push(extension("organization", "Internal package"));
    renderPage("/admin/extensions");
    const review = await openReview();
    expect(await screen.findAllByText(/update available/)).not.toHaveLength(0);
    const before = { catalog: callsTo(CATALOG), community: callsTo(COMMUNITY) };

    click(within(review).getByRole("button", { name: /Update 2 extensions$/ }));
    expect(await screen.findByRole("dialog", { name: "Updating extensions" })).toBeInTheDocument();
    expect(updateAllButton()).toBeDisabled();
    expect(screen.getByRole("button", { name: /Install from file/, hidden: true })).toBeDisabled();
    for (const button of screen.getAllByRole("button", { name: /Update to/, hidden: true })) {
      expect(button).toBeDisabled();
    }
    expect(invalidateCache).not.toHaveBeenCalled();

    // The refreshed page no longer lists the updates as pending.
    items = items.map((item) => ({
      ...item,
      installed_version: "1.1.0",
      update_available: false,
    }));
    extensions = [extension("alpha", "Alpha"), extension("beta", "Beta", "needs_restart")];
    await tick(8100);

    const summary = await screen.findByRole("dialog", { name: "Updates finished" });
    expect(await within(summary).findByText(/2 updated/)).toBeInTheDocument();
    expect(await within(summary).findByText(/Restart the backend container/)).toBeInTheDocument();
    expect(vi.mocked(api.post).mock.calls).toEqual([
      ["/admin/extensions/store/install", { key: "alpha" }],
      ["/admin/extensions/install/11111111-1111-4111-8111-111111111111/apply"],
      ["/admin/extensions/store/install", { key: "beta" }],
      ["/admin/extensions/install/22222222-2222-4222-8222-222222222222/apply"],
    ]);
    expect(invalidateCache).toHaveBeenCalledTimes(1);
    expect(invalidateExtensionCapabilities).toHaveBeenCalledTimes(1);
    expect(callsTo(CATALOG)).toBe(before.catalog + 1);
    await waitFor(() => expect(callsTo(COMMUNITY)).toBe(before.community + 1));

    // Nothing pending any more: the button is gone, the summary stays open.
    expect(updateAllButton()).toBeNull();
    expect(screen.getByRole("button", { name: /Install from file/, hidden: true })).toBeEnabled();
    click(within(summary).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("finishes the current preview exactly once across SPA unmount and remount", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let preview!: (row: unknown) => void;
    const id = "11111111-1111-4111-8111-111111111111";
    vi.mocked(api.get).mockImplementation((path) => {
      if (path === `/admin/extensions/install/${id}` && !applied.has(id)) {
        return new Promise((resolve) => {
          preview = resolve;
        });
      }
      return getResponse(path);
    });
    const page = renderPage();
    click(within(await openReview()).getByRole("button", { name: /Update 2 extensions$/ }));
    await tick(2100);
    page.unmount();
    renderPage();
    const batch = await screen.findByRole("button", { name: /Update all/ });
    expect(batch).toBeDisabled();
    expect(screen.getByRole("button", { name: /Install from file/ })).toBeDisabled();
    click(batch);
    expect(api.post).toHaveBeenCalledTimes(1);
    items = items.slice(1);
    await act(async () => preview({ id, status: "previewed", diff: {} }));
    await tick(2100);
    expect(api.post).toHaveBeenCalledTimes(2);
    expect(api.post).toHaveBeenLastCalledWith(`/admin/extensions/install/${id}/apply`);
    expect(api.delete).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: /Update all \(1\)$/ })).toBeEnabled();
  });

  it("blocks another batch and individual installs after a lost apply until the server confirms it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const path = "/admin/extensions/install/11111111-1111-4111-8111-111111111111";
    vi.mocked(api.post)
      .mockResolvedValueOnce({ id: "11111111-1111-4111-8111-111111111111", status: "verifying" })
      .mockRejectedValueOnce(new TypeError("Connection lost"));
    const page = renderPage();
    click(within(await openReview()).getByRole("button", { name: /Update 2 extensions$/ }));
    await tick(2100);
    const summary = await screen.findByRole("dialog", { name: "Updates finished" });
    expect(within(summary).getByText("Connection lost")).toBeInTheDocument();
    click(within(summary).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    page.unmount();
    renderPage();
    await screen.findByRole("button", { name: /Update all/ });

    const batch = screen.getByRole("button", { name: /Update all/ });
    const single = screen.getAllByRole("button", { name: /Update to/ })[0];
    expect(batch).toBeDisabled();
    expect(single).toBeDisabled();
    expect(screen.getByRole("button", { name: /Install from file/ })).toBeDisabled();
    click(batch);
    click(single);
    expect(screen.queryByRole("dialog")).toBeNull();
    const reads = callsTo(path);
    await tick(2100); // Still previewed. The server may not yet have committed the apply.
    expect(callsTo(path)).toBeGreaterThan(reads);
    expect(batch).toBeDisabled();
    vi.mocked(api.get).mockResolvedValueOnce({
      id: "11111111-1111-4111-8111-111111111111",
      status: "applying",
    });
    await tick(2100);
    expect(single).toBeDisabled();
    expect(api.post).toHaveBeenCalledTimes(2);
    expect(api.delete).not.toHaveBeenCalled();

    applied.add("11111111-1111-4111-8111-111111111111");
    items = items.slice(1);
    await tick(2100);
    expect(await screen.findByRole("button", { name: /Update all \(1\)$/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Update to/ })).toBeEnabled();
    expect(api.post).toHaveBeenCalledTimes(2);
    click(screen.getByRole("button", { name: /Update all/ }));
    const retry = await screen.findByRole("dialog", { name: "Update 1 extension?" });
    click(within(retry).getByRole("button", { name: /Update 1 extension$/ }));
    expect(api.post).toHaveBeenLastCalledWith("/admin/extensions/store/install", { key: "beta" });
    await tick(4100);
    expect(await screen.findByRole("dialog", { name: "Updates finished" })).toBeInTheDocument();
  });

  it("keeps the terminal refresh when an earlier uncertain refresh arrives last", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let stale!: (row: unknown) => void;
    let catalogs = 0;
    const oldCatalog = {
      configured: true,
      reachable: true,
      store_url: "https://store.test",
      items: [...items],
    };
    vi.mocked(api.get).mockImplementation((path) => {
      if (path === CATALOG && ++catalogs === 2)
        return new Promise((resolve) => {
          stale = resolve;
        });
      return getResponse(path);
    });
    vi.mocked(api.post)
      .mockResolvedValueOnce({ id: "11111111-1111-4111-8111-111111111111", status: "verifying" })
      .mockRejectedValueOnce(new TypeError("Lost"));
    renderPage();
    click(within(await openReview()).getByRole("button", { name: /Update 2 extensions$/ }));
    await tick(2100);
    await screen.findByRole("dialog", { name: "Updates finished" });
    expect(catalogs).toBe(2);
    applied.add("11111111-1111-4111-8111-111111111111");
    items = items.slice(1);
    await tick(2100);
    expect(
      await screen.findByRole("button", { name: /Update all \(1\)$/, hidden: true }),
    ).toBeEnabled();
    await act(async () => stale(oldCatalog));
    expect(screen.queryByRole("button", { name: /Update all \(2\)$/, hidden: true })).toBeNull();
    expect(screen.getByRole("button", { name: /Update all \(1\)$/, hidden: true })).toBeEnabled();
  });

  it("opens on a fresh review after an earlier run", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(api.post).mockRejectedValue(new Error("Store down"));
    renderPage();
    click(within(await openReview()).getByRole("button", { name: /Update 2 extensions$/ }));
    const summary = await screen.findByRole("dialog", { name: "Updates finished" });
    expect(within(summary).getAllByText("Store down")).toHaveLength(2);
    click(within(summary).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    expect(await openReview()).toBeInTheDocument();
  });

  it("does not start anything when the review is cancelled", async () => {
    renderPage();
    click(within(await openReview()).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(api.post).not.toHaveBeenCalled();
  });
});
