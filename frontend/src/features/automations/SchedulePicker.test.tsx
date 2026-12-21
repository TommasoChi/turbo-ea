import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SchedulePicker from "./SchedulePicker";

function Harness({ initial, onCron }: { initial: string; onCron?: (c: string) => void }) {
  const [cron, setCron] = useState(initial);
  return (
    <>
      <SchedulePicker
        value={cron}
        onChange={(c) => {
          setCron(c);
          onCron?.(c);
        }}
      />
      <output data-testid="cron">{cron}</output>
    </>
  );
}

describe("SchedulePicker", () => {
  beforeEach(() => {
    // A Friday: the next Monday 07:00 UTC is the 21st.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-18T10:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  it("writes a weekly schedule as a cron expression", async () => {
    const user = userEvent.setup();
    render(<Harness initial="0 6 * * *" />);
    await user.click(screen.getByRole("combobox", { name: "Every" }));
    await user.click(screen.getByRole("option", { name: "week" }));
    const hour = screen.getByRole("textbox", { name: "Hour (UTC)" });
    await user.clear(hour);
    await user.type(hour, "7");
    expect(screen.getByTestId("cron")).toHaveTextContent("0 7 * * 1");
  });

  it("puts the number back when an emptied field loses focus, so the form never contradicts the schedule", async () => {
    const user = userEvent.setup();
    render(<Harness initial="30 6 * * *" />);
    for (const name of ["Hour (UTC)", "Minute"]) {
      const field = screen.getByRole("textbox", { name });
      await user.clear(field);
      await user.tab();
    }
    expect(screen.getByRole("textbox", { name: "Hour (UTC)" })).toHaveValue("6");
    expect(screen.getByRole("textbox", { name: "Minute" })).toHaveValue("30");
    expect(screen.getByTestId("cron")).toHaveTextContent("30 6 * * *");
  });

  it("shows the next run in local time and in UTC", () => {
    render(<Harness initial="0 7 * * 1" />);
    expect(screen.getByText(/^Next run: .+ \(07:00 UTC\)$/)).toBeInTheDocument();
  });

  it("says so when the schedule is not valid", async () => {
    const user = userEvent.setup();
    render(<Harness initial="0 6 * * *" />);
    await user.click(screen.getByRole("switch", { name: "Advanced" }));
    const raw = screen.getByRole("textbox", { name: "Schedule (cron)" });
    await user.clear(raw);
    await user.type(raw, "61 * * * *");
    expect(screen.getByText("This schedule is not valid.")).toBeInTheDocument();
    expect(screen.queryByText(/Next run:/)).toBeNull();
  });

  it("round-trips through Advanced: the raw text becomes the form again", async () => {
    const user = userEvent.setup();
    render(<Harness initial="0 6 * * *" />);
    await user.click(screen.getByRole("switch", { name: "Advanced" }));
    const raw = screen.getByRole("textbox", { name: "Schedule (cron)" });
    expect(raw).toHaveValue("0 6 * * *");
    await user.clear(raw);
    await user.type(raw, "30 2 * * 5");
    await user.click(screen.getByRole("switch", { name: "Advanced" }));
    expect(screen.getByRole("combobox", { name: "Every" })).toHaveTextContent("week");
    expect(screen.getByRole("combobox", { name: "Weekday" })).toHaveTextContent("Friday");
    expect(screen.getByTestId("cron")).toHaveTextContent("30 2 * * 5");
  });

  it("opens in Advanced for an expression the form cannot show", () => {
    render(<Harness initial="*/5 * * * *" />);
    expect(screen.getByRole("textbox", { name: "Schedule (cron)" })).toHaveValue("*/5 * * * *");
    expect(screen.getByRole("switch", { name: "Advanced" })).toBeDisabled();
  });

  it("is read-only when disabled", () => {
    render(<SchedulePicker value="0 6 * * *" onChange={() => {}} disabled />);
    expect(screen.getByRole("combobox", { name: "Every" })).toHaveAttribute("aria-disabled", "true");
  });
});
