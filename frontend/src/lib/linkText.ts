/** A loose UI check. The server validates addresses for invitations and imports. */
export function looksLikeEmail(value: string): boolean {
  // The first dot after the domain's first character is the separator.
  return /^[^\s@]+@[^\s@][^\s@.]*\.[^\s@]+$/.test(value);
}

export function stripTrailingSlashes(value: string): string {
  let end = value.length;
  while (end > 0 && value[end - 1] === "/") end--;
  return value.slice(0, end);
}
