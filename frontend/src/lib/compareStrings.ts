/** Preserve Array.sort's default UTF-16 order independently of locale. */
export const compareStrings = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);
