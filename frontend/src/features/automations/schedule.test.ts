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

  it("with day and weekday both set, takes the earlier of the next Friday and the next 13th", () => {
    const wed = new Date(Date.UTC(2026, 11, 16, 10, 0));
    expect(nextRun("0 6 13 * 5", wed)?.toISOString()).toBe("2026-12-18T06:00:00.000Z");
    const sat = new Date(Date.UTC(2026, 11, 5, 10, 0));
    expect(nextRun("0 6 13 * 5", sat)?.toISOString()).toBe("2026-12-11T06:00:00.000Z");
    const fri = new Date(Date.UTC(2026, 6, 10, 10, 0));
    expect(nextRun("0 6 13 * 5", fri)?.toISOString()).toBe("2026-07-13T06:00:00.000Z");
  });

  it("skips the months without the day", () => {
    const from = new Date(Date.UTC(2026, 0, 31, 7, 0));
    expect(nextRun("0 6 31 * *", from)?.toISOString()).toBe("2026-03-31T06:00:00.000Z");
  });

  it("rolls a quarterly schedule into the next year", () => {
    const from = new Date(Date.UTC(2026, 10, 1, 0, 0));
    expect(nextRun("0 6 15 1,4,7,10 *", from)?.toISOString()).toBe("2027-01-15T06:00:00.000Z");
  });

  it("treats weekday 7 as Sunday", () => {
    const wed = new Date(Date.UTC(2026, 11, 16, 10, 0));
    expect(nextRun("0 0 * * 7", wed)?.toISOString()).toBe("2026-12-20T00:00:00.000Z");
    expect(nextRun("0 0 * * 7", wed)?.getUTCDay()).toBe(0);
  });

  it("understands month and weekday names in any case, as the server does", () => {
    const wed = new Date(Date.UTC(2026, 11, 16, 10, 0));
    expect(nextRun("0 6 * * mon", wed)?.toISOString()).toBe("2026-12-21T06:00:00.000Z");
    expect(nextRun("0 6 1 JAN *", wed)?.toISOString()).toBe("2027-01-01T06:00:00.000Z");
    expect(nextRun("0 6 * * mon-fri", wed)?.toISOString()).toBe("2026-12-17T06:00:00.000Z");
    expect(nextRun("0 6 * * xyz", wed)).toBeNull();
  });

  it("the form shows no day after the 28th", () => {
    expect(fromCron("0 6 29 * *")).toBeNull();
    expect(fromCron("0 6 28 * *")?.day).toBe(28);
    expect(toCron({ every: "month", minute: 0, hour: 6, weekday: 1, day: 31 })).toBe("0 6 28 * *");
  });

  it("nextRun is null for an invalid expression", () => {
    expect(nextRun("nope", new Date())).toBeNull();
    expect(nextRun("61 * * * *", new Date())).toBeNull();
    expect(nextRun("0 6 * * 1-2-3", new Date())).toBeNull();
  });
});
