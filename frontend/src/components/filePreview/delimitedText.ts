/**
 * The start of a delimited text file (CSV) as rows of fields.
 *
 * Written here rather than handed to SheetJS: given text, SheetJS first guesses
 * a format from the opening characters, so a CSV whose header starts with
 * `TABLE_NAME` is read as a DIF file (and comes back empty) and one that starts
 * with `<` as HTML. A file stored as CSV is CSV. Every field stays the text
 * that was typed ("007" stays "007"), and reading stops at the row cap.
 */

const DELIMITERS = [",", ";", "\t", "|"] as const;

/** Excel's own hint, on a first line of its own: `sep=;`. */
const SEPARATOR_HINT = /^sep=(.)(\r\n|\n|\r|$)/;

function firstRecordCounts(text: string) {
  const counts = new Map<string, number>(DELIMITERS.map((d) => [d, 0]));
  let quoted = false;
  for (const ch of text) {
    if (ch === '"') quoted = !quoted;
    if (quoted) continue;
    if (ch === "\n" || ch === "\r") break;
    const count = counts.get(ch);
    if (count !== undefined) counts.set(ch, count + 1);
  }
  return counts;
}

export function detectDelimiter(text: string): string {
  const counts = firstRecordCounts(text);
  let best: string = DELIMITERS[0];
  for (const candidate of DELIMITERS) {
    if ((counts.get(candidate) ?? 0) > (counts.get(best) ?? 0)) best = candidate;
  }
  return best;
}

export interface DelimitedRows {
  rows: string[][];
  /** The text holds more rows than `maxRows`. */
  more: boolean;
}

// Return the closing quote, or the end of a truncated field.
function closingQuote(text: string, start: number): number {
  let index = text.indexOf('"', start + 1);
  while (index !== -1 && text[index + 1] === '"') {
    index = text.indexOf('"', index + 2);
  }
  return index === -1 ? text.length : index;
}

function readField(text: string, start: number, delimiter: string, keep: boolean) {
  const quoted = text[start] === '"';
  const end = quoted ? closingQuote(text, start) : start;
  const tail = quoted && end < text.length ? end + 1 : end;
  let next = tail;
  while (
    next < text.length &&
    text[next] !== delimiter &&
    text[next] !== "\r" &&
    text[next] !== "\n"
  )
    next++;
  if (!keep) return { next, value: null };
  const field = quoted ? text.slice(start + 1, end).replace(/""/g, '"') : "";
  return { next, value: field + text.slice(tail, next) };
}

function readRecord(text: string, start: number, delimiter: string, maxColumns: number) {
  const row: string[] = [];
  let i = start;
  while (i <= text.length) {
    const { next, value } = readField(text, i, delimiter, row.length < maxColumns);
    if (value !== null) row.push(value);
    i = next;
    if (text[i] !== delimiter) break;
    i++;
  }
  if (text[i] === "\r") i++;
  if (text[i] === "\n") i++;
  return { row, next: i };
}

export function parseDelimited(
  text: string,
  maxRows: number,
  maxColumns = Infinity,
): DelimitedRows {
  const hint = SEPARATOR_HINT.exec(text);
  const delimiter = hint?.[1] ?? detectDelimiter(text);
  let start = hint?.[0].length ?? 0;
  const rows: string[][] = [];
  while (start < text.length && rows.length < maxRows) {
    const { row, next } = readRecord(text, start, delimiter, maxColumns);
    rows.push(row);
    start = next;
  }
  return { rows, more: start < text.length };
}
