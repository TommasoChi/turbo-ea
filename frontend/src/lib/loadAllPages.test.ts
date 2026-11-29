import { describe, expect, it, vi } from "vitest";
import { loadAllPages } from "./loadAllPages";

interface Page {
  total: number;
  items: { id: string }[];
}

const page = (total: number, ...ids: string[]): Page => ({
  total,
  items: ids.map((id) => ({ id })),
});
const itemsOf = (p: Page) => p.items;
const current = () => true;

function pages(...list: Page[]) {
  const fetchPage = vi.fn(async (n: number) => list[n - 1]);
  return fetchPage;
}

describe("loadAllPages", () => {
  it("fetches pages in order until the total is reached", async () => {
    const fetchPage = pages(page(3, "a", "b"), page(3, "c"));
    const out = await loadAllPages(fetchPage, itemsOf, current);
    expect(fetchPage.mock.calls.map((c) => c[0])).toEqual([1, 2]);
    expect(out?.items.map((i) => i.id)).toEqual(["a", "b", "c"]);
    expect(out?.first.total).toBe(3);
  });

  it("accepts an empty first page when the total is 0", async () => {
    const out = await loadAllPages(pages(page(0)), itemsOf, current);
    expect(out?.items).toEqual([]);
  });

  it("fails when the total changes between pages", async () => {
    await expect(
      loadAllPages(pages(page(2, "a"), page(3, "b")), itemsOf, current),
    ).rejects.toThrow("Incomplete pages");
  });

  it("fails on a repeated id", async () => {
    await expect(
      loadAllPages(pages(page(2, "a"), page(2, "a")), itemsOf, current),
    ).rejects.toThrow("Overlapping pages");
  });

  it("fails on an empty page before the total is reached", async () => {
    const fetchPage = vi.fn(async (n: number) => (n === 1 ? page(2, "a") : page(2)));
    await expect(loadAllPages(fetchPage, itemsOf, current)).rejects.toThrow("Incomplete pages");
    expect(fetchPage).toHaveBeenCalledTimes(2);
  });

  it("fails on more items than the total", async () => {
    await expect(loadAllPages(pages(page(1, "a", "b")), itemsOf, current)).rejects.toThrow(
      "Incomplete pages",
    );
  });

  it("returns null and stops once the request is superseded", async () => {
    const fetchPage = pages(page(2, "a"), page(2, "b"));
    const out = await loadAllPages(fetchPage, itemsOf, () => false);
    expect(out).toBeNull();
    expect(fetchPage).toHaveBeenCalledTimes(1);
  });
});
