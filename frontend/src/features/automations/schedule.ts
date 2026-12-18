export type ScheduleForm = {
  every: "hour" | "day" | "week" | "month" | "quarter";
  minute: number;
  hour: number;
  /** 0 = Sunday. */
  weekday: number;
  day: number;
};

export const QUARTER_MONTHS = "1,4,7,10";

export function toCron(f: ScheduleForm): string {
  switch (f.every) {
    case "hour":
      return `${f.minute} * * * *`;
    case "day":
      return `${f.minute} ${f.hour} * * *`;
    case "week":
      return `${f.minute} ${f.hour} * * ${f.weekday}`;
    case "month":
      return `${f.minute} ${f.hour} ${f.day} * *`;
    case "quarter":
      return `${f.minute} ${f.hour} ${f.day} ${QUARTER_MONTHS} *`;
  }
}

const DEFAULTS = { minute: 0, hour: 6, weekday: 1, day: 1 };

/** The form for a cron expression it can show; null sends the editor to the Advanced field. */
export function fromCron(cron: string): ScheduleForm | null {
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return null;
  const [mi, h, d, mo, w] = parts;
  const num = (s: string, max: number, min = 0): number | null => {
    if (!/^\d+$/.test(s)) return null;
    const n = Number(s);
    return n >= min && n <= max ? n : null;
  };
  const minute = num(mi, 59);
  if (minute === null) return null;
  const base = { ...DEFAULTS, minute };
  if (h === "*" && d === "*" && mo === "*" && w === "*") return { every: "hour", ...base };
  const hour = num(h, 23);
  if (hour === null) return null;
  const withHour = { ...base, hour };
  if (d === "*" && mo === "*") {
    if (w === "*") return { every: "day", ...withHour };
    const weekday = num(w, 6);
    return weekday === null ? null : { every: "week", ...withHour, weekday };
  }
  const day = num(d, 31, 1);
  if (day === null || w !== "*") return null;
  if (mo === "*") return { every: "month", ...withHour, day };
  return mo === QUARTER_MONTHS ? { every: "quarter", ...withHour, day } : null;
}

/** One cron field as the set of values it matches, or null when it is invalid. */
function parseField(src: string, min: number, max: number): Set<number> | null {
  const out = new Set<number>();
  for (const part of src.split(",")) {
    const m = /^(\*|\d+(?:-\d+)?)(?:\/(\d+))?$/.exec(part);
    if (!m) return null;
    const step = m[2] === undefined ? 1 : Number(m[2]);
    if (step < 1) return null;
    let lo = min;
    let hi = max;
    if (m[1] !== "*") {
      const [a, b] = m[1].split("-").map(Number);
      lo = a;
      hi = b ?? (m[2] === undefined ? a : max);
    }
    if (lo < min || hi > max || lo > hi) return null;
    for (let v = lo; v <= hi; v += step) out.add(v);
  }
  return out;
}

/** The first minute after `from` the expression matches, in UTC; null when invalid or never. */
export function nextRun(cron: string, from: Date): Date | null {
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return null;
  const minutes = parseField(parts[0], 0, 59);
  const hours = parseField(parts[1], 0, 23);
  const doms = parseField(parts[2], 1, 31);
  const months = parseField(parts[3], 1, 12);
  // 7 is Sunday too.
  const dows = parseField(parts[4], 0, 7);
  if (!minutes || !hours || !doms || !months || !dows) return null;
  if (dows.has(7)) dows.add(0);
  const domAny = parts[2] === "*";
  const dowAny = parts[4] === "*";
  const dayMatches = (d: Date) => {
    const byDom = doms.has(d.getUTCDate());
    const byDow = dows.has(d.getUTCDay());
    if (domAny || dowAny) return byDom && byDow;
    return byDom || byDow;
  };
  const sortedH = [...hours].sort((a, b) => a - b);
  const sortedM = [...minutes].sort((a, b) => a - b);
  const startDay = Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate());
  // shortcut: five years of days covers a 29 February; an expression that never matches is null.
  for (let i = 0; i < 366 * 5; i++) {
    const day = new Date(startDay + i * 86_400_000);
    if (!months.has(day.getUTCMonth() + 1) || !dayMatches(day)) continue;
    for (const h of sortedH) {
      for (const m of sortedM) {
        const at = new Date(startDay + i * 86_400_000 + (h * 60 + m) * 60_000);
        if (at.getTime() > from.getTime()) return at;
      }
    }
  }
  return null;
}
