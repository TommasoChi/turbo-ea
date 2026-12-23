import fs from "node:fs";
import path from "node:path";
import { screen, waitFor, within } from "@testing-library/react";
import { useLocation } from "react-router";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      {
        key: "Application",
        label: "Application",
        stakeholder_roles: [{ key: "owner", label: "Owner" }],
        subtypes: [],
      },
    ],
    relationTypes: [],
    loading: false,
  }),
}));
import en from "@/i18n/locales/en/automations.json";
import { compareStrings } from "@/lib/compareStrings";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import { describeSourceScan, itSourceScan } from "@/test/sourceScan";
import type { AutomationTemplate } from "@/types";

import TemplatesPage from "./TemplatesPage";
import { surveyVocabularyFixture, vocabularyFixture } from "./vocabularyFixture";

const template = (over: Partial<AutomationTemplate>): AutomationTemplate => ({
  key: "phase-out-entered",
  category: "lifecycle",
  name: "Backend name",
  description: "Backend description",
  subject_type: "Application",
  definition: {
    trigger: { kind: "card.updated" },
    conditions: { mode: "all", members: [] },
    actions: [
      {
        kind: "notify",
        recipients: [{ kind: "role_holder", role: "owner" }],
        title_template: "Backend title",
      },
      {
        kind: "create_decision",
        title_template: "Backend retire",
        context_template: "Backend context",
      },
    ],
    options: { once_per_subject: true, reconcile: true },
  },
  texts: {
    "actions.0.title_template": "Backend title",
    "actions.1.title_template": "Backend retire",
    "actions.1.context_template": "Backend context",
  },
  usable: true,
  problems: [],
  ...over,
});

const TEMPLATES = [
  template({}),
  template({
    key: "unowned-cost-centre",
    category: "governance",
    usable: false,
    problems: [{ code: "actions_required", path: "actions", params: {} }],
  }),
];

function Probe() {
  return <div data-testid="probe">{useLocation().pathname}</div>;
}

const renderPage = (...permissions: string[]) =>
  renderWithProviders(
    <>
      <TemplatesPage />
      <Probe />
    </>,
    { user: userWith("automations.view", ...permissions), route: "/admin/automations/templates" },
  );

const phaseOut = () => screen.findByRole("article", { name: "Application entered phase-out" });

beforeEach(() => {
  mockApi.reset();
  mockApi.on("get", "/automations/templates", TEMPLATES);
  mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
  mockApi.on("post", "/automations/templates/phase-out-entered/use", { id: "new1" });
});

// MUI's default `warning.dark`, as jsdom computes it.
const WARNING = "rgb(230, 81, 0)";

function expectIconOnlyWarning(text: HTMLElement, icon: HTMLElement) {
  for (let el: HTMLElement | null = text; el; el = el.parentElement) {
    expect(getComputedStyle(el).color).not.toBe(WARNING);
  }
  const painted = [];
  for (let el: HTMLElement | null = icon; el; el = el.parentElement) painted.push(getComputedStyle(el).color);
  expect(painted).toContain(WARNING);
}

describe("TemplatesPage", () => {
  it("groups the templates by category, with their own words, sentence and chips", async () => {
    renderPage("automations.manage");
    const card = await phaseOut();
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Governance",
      "Lifecycle",
    ]);
    expect(
      within(card).getByText(/enters phase-out, notify its business and technical owners/),
    ).toBeInTheDocument();
    expect(
      within(card).getByText(/notify the Owner; draft the decision «Retire \{\{card\.name\}\}»/),
    ).toBeInTheDocument();
    for (const chip of ["When updated", "Application", "Notify people", "Draft a decision"]) {
      expect(within(card).getByText(chip)).toBeInTheDocument();
    }
    expect(screen.queryByText(/Backend/)).not.toBeInTheDocument();
  });

  it("creates the rule with the texts shown, placeholders intact, and opens it", async () => {
    const { user } = renderPage("automations.manage");
    await user.click(within(await phaseOut()).getByRole("button", { name: "Use this template" }));
    expect(await screen.findByText("/admin/automations/rules/new1")).toBeInTheDocument();
    expect(mockApi.callsOf("post")[0].body).toEqual({
      name: "Application entered phase-out",
      description: expect.stringContaining("enters phase-out"),
      texts: {
        "actions.0.title_template": "{{card.name}} is being phased out",
        "actions.1.title_template": "Retire {{card.name}}",
        "actions.1.context_template": expect.stringContaining(
          "{{card.name}} entered its phase-out on {{today}}.",
        ),
      },
    });
  });

  it("says why a refused template was not used", async () => {
    mockApi.fail("post", "/automations/templates/phase-out-entered/use", 422, {
      problems: [{ code: "actions_required", path: "actions", params: {} }],
    });
    const { user } = renderPage("automations.manage");
    await user.click(within(await phaseOut()).getByRole("button", { name: "Use this template" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Add at least one action.");
    expect(screen.getByTestId("probe")).toHaveTextContent("/admin/automations/templates");
  });

  it("disables a template that cannot be used and lists the reasons", async () => {
    renderPage("automations.manage");
    const card = await screen.findByRole("article", {
      name: "Costly application without an owner",
    });
    expect(within(card).getByRole("button", { name: "Use this template" })).toBeDisabled();
    expect(within(card).getByText("Add at least one action.")).toBeInTheDocument();
  });

  it("writes the reasons in the text colour and keeps the warning colour for the icon", async () => {
    renderPage("automations.manage");
    const card = await screen.findByRole("article", { name: "Costly application without an owner" });
    expectIconOnlyWarning(within(card).getByText("Add at least one action."), within(card).getByText("warning"));
  });

  it("offers no button to a reader who cannot manage rules", async () => {
    renderPage();
    await phaseOut();
    expect(screen.queryByRole("button", { name: "Use this template" })).not.toBeInTheDocument();
  });

  it("says the templates could not be loaded and tries again", async () => {
    mockApi.fail("get", "/automations/templates", 500);
    const { user } = renderPage("automations.manage");
    expect(await screen.findByText("The templates could not be loaded.")).toBeInTheDocument();
    mockApi.on("get", "/automations/templates", TEMPLATES);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await phaseOut()).toBeInTheDocument();
  });
});

describe("TemplatesPage: templates about surveys", () => {
  const surveyTemplate = (key: string, subject_type: string, action: string) =>
    template({
      key,
      category: "data_quality",
      subject_type,
      definition: {
        trigger: { kind: "schedule", cron: "0 8 * * 1" },
        conditions: { mode: "all", members: [] },
        actions: [{ kind: action, roles: ["owner"] }],
        options: { once_per_subject: false, reconcile: false },
      },
      texts: {},
    });
  const open = (...permissions: string[]) => {
    mockApi.on("get", "/automations/templates", [
      surveyTemplate("survey-reminder", "__surveys__", "remind_survey"),
      surveyTemplate("quarterly-data-refresh", "Application", "send_survey"),
    ]);
    mockApi.on("get", /^\/automations\/vocabulary\?type=__surveys__/, surveyVocabularyFixture);
    mockApi.on("post", "/automations/templates/survey-reminder/use", { id: "new2" });
    return renderPage("automations.manage", ...permissions);
  };
  const use = async (name: string) => within(await screen.findByRole("article", { name })).getByRole("button", { name: "Use this template" });
  const REASON = "This needs the permission to manage surveys, which you do not have.";

  it("disables the templates about or sending surveys without surveys.manage and says why", async () => {
    open();
    expect(await use("Weekly survey reminder")).toBeDisabled();
    expect(await use("Quarterly data refresh")).toBeDisabled();
    expect(screen.getAllByText(REASON)).toHaveLength(2);
  });

  it("uses them with surveys.manage", async () => {
    const { user } = open("surveys.manage");
    expect(screen.queryByText(REASON)).toBeNull();
    expect(await use("Quarterly data refresh")).toBeEnabled();
    await user.click(await use("Weekly survey reminder"));
    expect(await screen.findByText("/admin/automations/rules/new2")).toBeInTheDocument();
  });
});

describe("TemplatesPage: the webhook template", () => {
  it("posts it in its own words", async () => {
    mockApi.on("get", "/automations/templates", [
      {
        key: "new-provider-webhook",
        category: "governance",
        name: "server name",
        description: "server description",
        subject_type: "Provider",
        texts: {},
        usable: true,
        problems: [],
        definition: {
          trigger: { kind: "card.created" },
          conditions: { mode: "all", members: [] },
          actions: [{ kind: "webhook", url: "https://hooks.example.invalid/new-provider" }],
          options: { once_per_subject: true, reconcile: false },
        },
      },
    ]);
    mockApi.on("post", "/automations/templates/new-provider-webhook/use", { id: "new3" });
    const { user } = renderWithProviders(<TemplatesPage />);
    await user.click(await screen.findByRole("button", { name: "Use this template" }));
    await waitFor(() => expect(mockApi.callsOf("post")).toHaveLength(1));
    expect(mockApi.callsOf("post")[0].body).toEqual({
      name: "New provider, tell another system",
      description:
        "When a provider is created, send its card to another system, such as a purchasing tool. Set the address before you turn the rule on.",
      texts: {},
    });
  });
});

// vitest runs from `frontend/`, beside `backend/`.
const SOURCE = path.resolve(process.cwd(), "../backend/app/services/automations/templates.py");

describeSourceScan("template strings", () => {
  let expected: string[] = [];
  beforeAll(() => {
    const blocks = fs
      .readFileSync(SOURCE, "utf8")
      .split(/\n {4}Template\(\r?\n/)
      .slice(1);
    expected = blocks.flatMap((block) => {
      const key = /key="([a-z0-9-]+)"/.exec(block)?.[1];
      // An action is a dict opening with its kind on a line of its own.
      const actions = block.split(/"kind": "\w+",/).slice(1);
      const slots = actions.flatMap((action, i) =>
        [...action.matchAll(/"(\w+_template)":/g)].map(
          (m) => `templates.${key}.texts.actions_${i}_${m[1]}`,
        ),
      );
      return [`templates.${key}.name`, `templates.${key}.description`, ...slots];
    });
  });

  itSourceScan("every template key and slot the backend ships has its English strings", () => {
    expect(expected.length).toBeGreaterThan(30);
    const have = Object.keys(en).filter((k) =>
      /^templates\.[a-z0-9-]+\.(name|description|texts\.)/.test(k),
    );
    expect(have.sort(compareStrings)).toEqual([...expected].sort(compareStrings));
  });
});
