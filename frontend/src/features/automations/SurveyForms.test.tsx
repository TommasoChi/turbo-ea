import { useState } from "react";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import type { AutomationAction } from "@/types";
import { ActionForm, type FormEnv } from "./actionForms";
import { defaultAction } from "./actionModel";
import { formEnv } from "./formEnvFixture";
import { surveyVocabularyFixture, vocabularyFixture } from "./vocabularyFixture";

const surveyEnv = (over: Partial<FormEnv> = {}) =>
  formEnv({
    triggerKind: "schedule",
    vocabulary: {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "attributes.cost", type: "number", group: "attributes", source: "attribute", key: "cost", cost: true }],
    },
    ...over,
  });
const reminderEnv = () => formEnv({ triggerKind: "schedule", subjectType: "__surveys__", vocabulary: surveyVocabularyFixture });

function Harness({ initial, env = surveyEnv() }: { initial: AutomationAction; env?: FormEnv }) {
  const [action, setAction] = useState(initial);
  return (
    <>
      <ActionForm action={action} onChange={setAction} env={env} path="actions[0]" />
      <output data-testid="action">{JSON.stringify(action)}</output>
    </>
  );
}
const out = () => JSON.parse(screen.getByTestId("action").textContent ?? "") as AutomationAction;
const show = (ui: React.ReactElement) => ({ user: userEvent.setup(), ...render(ui) });
const chips = () => within(screen.getAllByRole("group", { name: "Insert a value" })[0]).getAllByRole("button").map((b) => b.getAttribute("title"));

beforeEach(() => {
  mockApi.reset();
  mockApi.on("get", "/users", []);
});

describe("send a survey", () => {
  it("starts empty, asks the chosen roles and says who is asked", async () => {
    const { user } = show(<Harness initial={defaultAction("send_survey")} />);
    expect(out()).toEqual({ kind: "send_survey", name_template: "", message_template: "", description_template: "", roles: [], fields: [] });
    expect(screen.getByText("One survey for all the cards of a run, up to 500. Each person is asked only about cards they can open.")).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: /Roles to ask/ }));
    await user.click(screen.getByRole("option", { name: "Owner" }));
    expect(out().roles).toEqual(["owner"]);
  });

  it("adds a field to update, switches it to confirm and removes it; no cost field is on offer", async () => {
    const { user } = show(<Harness initial={defaultAction("send_survey")} />);
    await user.click(screen.getByRole("button", { name: "Add field" }));
    const names = screen.getAllByRole("menuitem").map((i) => i.textContent);
    expect(names).toEqual(["Business criticality", "Active", "Launch date"]);
    await user.click(screen.getByRole("menuitem", { name: "Active" }));
    expect(out().fields).toEqual([{ key: "active", action: "maintain" }]);
    await user.click(screen.getByRole("combobox", { name: "Active" }));
    await user.click(screen.getByRole("option", { name: "Confirm" }));
    expect(out().fields).toEqual([{ key: "active", action: "confirm" }]);
    await user.click(screen.getByRole("button", { name: "Remove the field Active" }));
    expect(out().fields).toEqual([]);
  });

  it("takes no more than 20 fields", () => {
    const fields = Array.from({ length: 20 }, (_, i) => ({ key: `f${i}`, action: "maintain" }));
    show(<Harness initial={{ ...defaultAction("send_survey"), fields }} />);
    expect(screen.getByRole("button", { name: "Add field" })).toBeDisabled();
  });

  it("offers each text the rule's name and the date only", () => {
    show(<Harness initial={defaultAction("send_survey")} />);
    expect(chips()).toEqual(["{{rule.name}}", "{{today}}"]);
  });
});

describe("remind people", () => {
  it("writes the wait and the maximum as numbers", async () => {
    const { user } = show(<Harness initial={defaultAction("remind_survey")} env={reminderEnv()} />);
    expect(out()).toMatchObject({ after_days: 7, max_reminders: 3 });
    const wait = screen.getByRole("textbox", { name: "Wait at least (days)" });
    await user.clear(wait);
    await user.type(wait, "14");
    const max = screen.getByRole("textbox", { name: "At most (reminders per person and survey)" });
    await user.clear(max);
    await user.type(max, "5");
    expect(out()).toMatchObject({ after_days: 14, max_reminders: 5 });
  });

  it("offers the texts the count and the survey names too", () => {
    show(<Harness initial={defaultAction("remind_survey")} env={reminderEnv()} />);
    expect(chips()).toEqual(["{{rule.name}}", "{{count}}", "{{surveys}}", "{{today}}"]);
  });
});

describe("notify in a rule about surveys", () => {
  it("names users only, says who receives it and offers what the server accepts", async () => {
    const { user } = show(<Harness initial={defaultAction("notify", true)} env={reminderEnv()} />);
    expect(screen.getByText("Only people who manage surveys receive this.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add a person" }));
    expect(out().recipients).toEqual([{ kind: "user", user_id: "" }, { kind: "user", user_id: "" }]);
    const groups = screen.getAllByRole("group", { name: "Insert a value" });
    const titles = (i: number) => within(groups[i]).getAllByRole("button").map((b) => b.getAttribute("title"));
    expect(titles(0)).toEqual(["rule.name", "today", "survey.name", "survey.sent_days_ago", "survey.requests", "survey.answered", "survey.pending", "survey.completion", "survey.people"].map((p) => `{{${p}}}`));
    expect(titles(2)).toEqual(["{{rule.name}}", "{{count}}", "{{surveys}}"]);
  });
});
