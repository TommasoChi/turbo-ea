/**
 * Fetches every page of a paged list and refuses an inconsistent read: a total that moves
 * between pages, a repeated id, an empty page before the total, or more items than the total.
 * Returns null when `isCurrent()` turns false (the request was superseded).
 */
export async function loadAllPages<P extends { total: number }, T extends { id: string }>(
  fetchPage: (page: number) => Promise<P>,
  itemsOf: (page: P) => T[],
  isCurrent: () => boolean,
): Promise<{ first: P; items: T[] } | null> {
  const items: T[] = [];
  const seen = new Set<string>();
  let first: P | null = null;
  let page = 1;
  do {
    const result = await fetchPage(page++);
    if (!isCurrent()) return null;
    first ??= result;
    const batch = itemsOf(result);
    if (result.total !== first.total || (!batch.length && items.length < first.total))
      throw new Error("Incomplete pages");
    for (const item of batch) {
      if (seen.has(item.id)) throw new Error("Overlapping pages");
      seen.add(item.id);
    }
    items.push(...batch);
    if (items.length > first.total) throw new Error("Incomplete pages");
  } while (items.length < first.total);
  return { first, items };
}
