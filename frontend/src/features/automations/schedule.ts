export type ScheduleForm = {
  every: "hour" | "day" | "week" | "month" | "quarter";
  minute: number;
  hour: number;
  /** 0 = Sunday. */
  weekday: number;
  /** 1 to 28: a later day would silently skip the short months. Advanced may still say 29 to 31. */
  day: number;
};

const MAX_FORM_DAY = 28;
const QUARTER_MONTHS = "1,4,7,10";

export function toCron(f: ScheduleForm): string {
  const day = Math.min(f.day, MAX_FORM_DAY);
  switch (f.every) {
    case "hour":
      return `${f.minute} * * * *`;
    case "day":
      return `${f.minute} ${f.hour} * * *`;
    case "week":
      return `${f.minute} ${f.hour} * * ${f.weekday}`;
    case "month":
      return `${f.minute} ${f.hour} ${day} * *`;
    case "quarter":
      return `${f.minute} ${f.hour} ${day} ${QUARTER_MONTHS} *`;
  }
}

const DEFAULTS = { minute: 0, hour: 6, weekday: 1, day: 1 };
/** Where a new schedule starts, and what the form shows for parts an expression leaves out. */
export const FORM_DEFAULTS: ScheduleForm = { every: "day", ...DEFAULTS };

const num = (s: string, max: number, min = 0): number | null => {
  if (!/^\d+$/.test(s)) return null;
  const n = Number(s);
  return n >= min && n <= max ? n : null;
};

/** The weekly, monthly and quarterly shapes, once the hour is known. */
function dated(
  base: Omit<ScheduleForm, "every">,
  [d, mo, w]: [string, string, string],
): ScheduleForm | null {
  if (d === "*" && mo === "*") {
    if (w === "*") return { every: "day", ...base };
    const weekday = num(w, 6);
    return weekday === null ? null : { every: "week", ...base, weekday };
  }
  const day = num(d, MAX_FORM_DAY, 1);
  if (day === null || w !== "*") return null;
  if (mo === "*") return { every: "month", ...base, day };
  return mo === QUARTER_MONTHS ? { every: "quarter", ...base, day } : null;
}

/** The form for a cron expression it can show; null sends the editor to the Advanced field. */
export function fromCron(cron: string): ScheduleForm | null {
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return null;
  const [mi, h, d, mo, w] = parts;
  const minute = num(mi, 59);
  if (minute === null) return null;
  const base = { ...DEFAULTS, minute };
  if (h === "*" && d === "*" && mo === "*" && w === "*") return { every: "hour", ...base };
  const hour = num(h, 23);
  return hour === null ? null : dated({ ...base, hour }, [d, mo, w]);
}

// The names the server's parser accepts, case-insensitive.
const MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const WEEKDAY_NAMES = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];

function atom(token: string, names: string[] | null, offset: number): number | null {
  const named = names ? names.indexOf(token.toLowerCase()) : -1;
  if (named >= 0) return named + offset;
  return /^\d+$/.test(token) ? Number(token) : null;
}

/** The first and last value of `*`, `a` or `a-b` (a bare `a/step` runs to the maximum). */
function bounds(m: RegExpExecArray, min: number, max: number, names: string[] | null, offset: number) {
  if (m[1] === "*") return [min, max];
  const ends = m[1].split("-");
  if (ends.length > 2) return null;
  const [a, b] = ends;
  const start = atom(a, names, offset);
  const end = b === undefined ? (m[2] === undefined ? start : max) : atom(b, names, offset);
  return start === null || end === null ? null : [start, end];
}

/** `a`, `a-b` or `*`, with its optional `/step`, as the values it matches. */
function parsePart(part: string, min: number, max: number, names: string[] | null, offset: number) {
  const m = /^([^/]+)(?:\/(\d+))?$/.exec(part);
  const step = m?.[2] === undefined ? 1 : Number(m[2]);
  const range = m && step >= 1 ? bounds(m, min, max, names, offset) : null;
  if (!range || range[0] < min || range[1] > max || range[0] > range[1]) return null;
  const out: number[] = [];
  for (let v = range[0]; v <= range[1]; v += step) out.push(v);
  return out;
}

/** One cron field as the set of values it matches, or null when it is invalid. */
function parseField(src: string, min: number, max: number, names: string[] | null = null, offset = 0) {
  const out = new Set<number>();
  for (const part of src.split(",")) {
    const values = parsePart(part, min, max, names, offset);
    if (!values) return null;
    for (const v of values) out.add(v);
  }
  return out;
}

interface Compiled {
  minutes: number[];
  hours: number[];
  months: Set<number>;
  dayMatches: (d: Date) => boolean;
}

function compile(cron: string): Compiled | null {
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return null;
  const minutes = parseField(parts[0], 0, 59);
  const hours = parseField(parts[1], 0, 23);
  const doms = parseField(parts[2], 1, 31);
  const months = parseField(parts[3], 1, 12, MONTH_NAMES, 1);
  const dows = parseField(parts[4], 0, 7, WEEKDAY_NAMES, 0);
  if (!minutes || !hours || !doms || !months || !dows) return null;
  // 7 is Sunday too.
  if (dows.has(7)) dows.add(0);
  const anyDom = parts[2] === "*";
  const anyDow = parts[4] === "*";
  const asc = (a: number, b: number) => a - b;
  return {
    minutes: [...minutes].sort(asc),
    hours: [...hours].sort(asc),
    months,
    dayMatches: (d) => {
      const byDom = doms.has(d.getUTCDate());
      const byDow = dows.has(d.getUTCDay());
      // Both restricted: either one is enough, as the server does.
      return anyDom || anyDow ? byDom && byDow : byDom || byDow;
    },
  };
}

const DAY_MS = 86_400_000;

/** The first matching minute of a day that follows `after`, as epoch ms. */
function firstInDay(c: Compiled, dayStart: number, after: number): number | null {
  for (const h of c.hours) {
    for (const m of c.minutes) {
      const at = dayStart + (h * 60 + m) * 60_000;
      if (at > after) return at;
    }
  }
  return null;
}

/** The first minute after `from` the expression matches, in UTC; null when invalid or never. */
export function nextRun(cron: string, from: Date): Date | null {
  const c = compile(cron);
  if (!c) return null;
  const startDay = Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate());
  // shortcut: five years of days covers a 29 February; an expression that never matches is null.
  for (let i = 0; i < 366 * 5; i++) {
    const dayStart = startDay + i * DAY_MS;
    const day = new Date(dayStart);
    if (!c.months.has(day.getUTCMonth() + 1) || !c.dayMatches(day)) continue;
    const at = firstInDay(c, dayStart, from.getTime());
    if (at !== null) return new Date(at);
  }
  return null;
}
