import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";
import JobPanel from "./JobPanel";
import { jobFixture, resultFixture } from "./jobFixtures";
import type { StartState } from "./useStartedJob";

function renderPanel(state: StartState, onFollow = vi.fn(), ruleId?: string) {
  return { onFollow, ...renderWithProviders(<JobPanel state={state} onFollow={onFollow} ruleId={ruleId} />) };
}

describe("JobPanel", () => {
  beforeEach(() => mockApi.reset());

  it("renders nothing while idle", () => {
    const { container } = renderPanel({ phase: "idle" });
    expect(container).toBeEmptyDOMElement();
  });

  it.each([
    [{ phase: "starting" } as StartState, "Starting…"],
    [{ phase: "paused" } as StartState, "Turn the rule on before running it."],
    [{ phase: "forbidden" } as StartState, "You are not allowed to do this."],
    [{ phase: "failed" } as StartState, "The run could not be started."],
  ])("says what the %j phase means", (state, text) => {
    renderPanel(state);
    expect(screen.getAllByText(text).length).toBeGreaterThan(0);
  });

  it("lists the problems of a refusal in words", () => {
    renderPanel({ phase: "refused", problems: [{ code: "card_type_unknown", path: "subject_type", params: {} }] });
    expect(screen.getByText("The rule cannot be run as it is:")).toBeInTheDocument();
    expect(screen.getByText("Choose a card type.")).toBeInTheDocument();
  });

  it("offers to follow a busy job and hands its id and kind back", async () => {
    const { user, onFollow } = renderPanel({ phase: "busy", jobId: "j9", kind: "simulate" });
    expect(screen.getByText("A test run of this rule is already going.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Follow it" }));
    expect(onFollow).toHaveBeenCalledWith("j9", "simulate");
  });

  it("words a busy rule by the kind of job that holds it", () => {
    renderPanel({ phase: "busy", jobId: "j9", kind: "run" });
    expect(screen.getByText("This rule is running now.")).toBeInTheDocument();
  });

  it("has no follow button and never polls when the busy job is not the caller's", () => {
    renderPanel({ phase: "busy", jobId: null, kind: "run" });
    expect(screen.getByText(/Someone else or the schedule is running this rule already/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Follow it" })).not.toBeInTheDocument();
    expect(mockApi.callsOf("get")).toHaveLength(0);
  });

  it("follows a started job: looking while it has no progress, the counts once done", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      jobFixture({ kind: "run", state: "done", result: resultFixture({ counters: { cards_updated: 3 } }) }),
    );
    renderPanel({ phase: "started", jobId: "j1", kind: "run", followed: true }, vi.fn(), "r1");
    expect(screen.getByText("Looking for cards…")).toBeInTheDocument();
    expect(screen.getByText("This is the run that was already going. It may not include your latest changes to the rule.")).toBeInTheDocument();
    expect(await screen.findByText("It updated 3 cards.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See what it did in Activity" })).toHaveAttribute("href", "/admin/automations/activity?rule=r1");
  });
});

describe("JobPanel: what a run sends", () => {
  beforeEach(() => mockApi.reset());

  it("lists each delivery and does not count a failed one as a card with a problem", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      jobFixture({
        state: "done",
        result: resultFixture({
          failed: 2,
          note: "survey_full",
          counters: { reminded: 3 },
          deliveries: [
            { kind: "survey", state: "failed", code: "survey_field_unknown", params: {} },
            { kind: "survey_reminder", state: "done", code: "reminders_sent", params: { people: 3, surveys: 2 } },
          ],
        }),
      }),
    );
    renderPanel({ phase: "started", jobId: "j1", kind: "simulate", followed: false });
    expect(await screen.findByText("It would remind 3 people.")).toBeInTheDocument();
    expect(screen.getByText("The survey could not be sent: a field the survey asks for no longer exists")).toBeInTheDocument();
    expect(screen.getByText("3 people would be reminded about 2 surveys")).toBeInTheDocument();
    expect(screen.getByText("1 card would run into a problem.")).toBeInTheDocument();
    expect(screen.getByText("A survey holds at most 500 cards. The other cards were not touched.")).toBeInTheDocument();
  });

  it.each([
    ["survey_scan_limit", /Only 200 surveys were checked/],
    ["reminder_limit", /5,000 requests/],
    ["webhook_paused", /A host does not answer\. The remaining cards wait for the next run\./],
  ])("words the note %s", async (note, text) => {
    mockApi.on("get", "/automations/jobs/j1", () => jobFixture({ kind: "run", state: "done", result: resultFixture({ note }) }));
    renderPanel({ phase: "started", jobId: "j1", kind: "run", followed: false });
    expect(await screen.findByText(text)).toBeInTheDocument();
  });
});
