import { describe, it, expect } from "vitest";
import { toCron, fromCron, nextRun, type ScheduleForm } from "./schedule";

const base = { minute: 30, hour: 6, weekday: 1, day: 15 };
const forms: [ScheduleForm["every"], string][] = [
  ["hour", "30 * * * *"],
  ["day", "30 6 * * *"],
  ["week", "30 6 * * 1"],
  ["month", "30 6 15 * *"],
  ["quarter", "30 6 15 1,4,7,10 *"],
];

describe("schedule", () => {
  it.each(forms)("toCron/fromCron round trip for every %s", (every, cron) => {
    const form: ScheduleForm = { every, ...base };
    expect(toCron(form)).toBe(cron);
    const back = fromCron(cron);
    expect(back?.every).toBe(every);
    expect(toCron(back as ScheduleForm)).toBe(cron);
  });

  it("fromCron returns null for an expression the form cannot show", () => {
    expect(fromCron("*/5 * * * *")).toBeNull();
    expect(fromCron("0 6 * * 1-5")).toBeNull();
    expect(fromCron("0 6 * *")).toBeNull();
    expect(fromCron("0 25 * * *")).toBeNull();
    expect(fromCron("")).toBeNull();
  });

  it('nextRun for "0 6 * * 1" from a Wednesday is the next Monday 06:00 UTC', () => {
    const wed = new Date(Date.UTC(2026, 11, 16, 10, 0));
    expect(nextRun("0 6 * * 1", wed)?.toISOString()).toBe("2026-12-21T06:00:00.000Z");
  });

  it("nextRun is strictly after `from`", () => {
    const at = new Date(Date.UTC(2026, 11, 21, 6, 0));
    expect(nextRun("0 6 * * 1", at)?.toISOString()).toBe("2026-12-28T06:00:00.000Z");
  });

  it("nextRun understands steps, lists and ranges", () => {
    const from = new Date(Date.UTC(2026, 0, 1, 0, 0));
    expect(nextRun("*/15 * * * *", from)?.toISOString()).toBe("2026-01-01T00:15:00.000Z");
    expect(nextRun("0 6 * 3,6 *", from)?.toISOString()).toBe("2026-03-01T06:00:00.000Z");
    expect(nextRun("0 9 * * 1-5", from)?.toISOString()).toBe("2026-01-01T09:00:00.000Z");
  });

  it("nextRun is null for an invalid expression", () => {
    expect(nextRun("nope", new Date())).toBeNull();
    expect(nextRun("61 * * * *", new Date())).toBeNull();
  });
});
