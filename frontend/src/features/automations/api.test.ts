import { describe, it, expect, vi, beforeEach } from "vitest";
import { api } from "@/api/client";
import * as a from "./api";
import type { AutomationRuleDraft } from "@/types";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
}));

const draft = { name: "n" } as AutomationRuleDraft;

beforeEach(() => vi.clearAllMocks());

describe("automations api", () => {
  it.each([
    ["listRules", () => a.listRules(), "get", "/automations/rules"],
    ["getRule", () => a.getRule("r1"), "get", "/automations/rules/r1"],
    ["getOverview", () => a.getOverview(), "get", "/automations/overview"],
    ["getVocabulary", () => a.getVocabulary("Application"), "get", "/automations/vocabulary?type=Application"],
    ["getJob", () => a.getJob("j1"), "get", "/automations/jobs/j1"],
    ["getRun", () => a.getRun("u1"), "get", "/automations/runs/u1"],
    ["getSettings", () => a.getSettings(), "get", "/automations/settings"],
    ["deleteRule", () => a.deleteRule("r1"), "delete", "/automations/rules/r1"],
    ["clearHolds", () => a.clearHolds("r1"), "delete", "/automations/rules/r1/holds"],
  ] as const)("%s", async (_n, call, method, path) => {
    await call();
    expect(api[method]).toHaveBeenCalledWith(path);
  });

  it.each([
    ["createRule", () => a.createRule(draft), "post", "/automations/rules", draft],
    ["updateRule", () => a.updateRule("r1", draft), "put", "/automations/rules/r1", draft],
    ["setEnabled", () => a.setEnabled("r1", true), "post", "/automations/rules/r1/enabled", { enabled: true }],
    ["startTestRun", () => a.startTestRun("r1"), "post", "/automations/rules/r1/test-run", undefined],
    ["startDraftTestRun", () => a.startDraftTestRun(draft), "post", "/automations/rules/test-run", draft],
    ["startRun", () => a.startRun("r1", true), "post", "/automations/rules/r1/run", { again: true }],
    ["saveSettings", () => a.saveSettings({ fallback_user_id: null, max_cards_per_scan: 100 }), "put", "/automations/settings", { fallback_user_id: null, max_cards_per_scan: 100 }],
  ] as const)("%s", async (_n, call, method, path, body) => {
    await call();
    const fn = vi.mocked(api[method]) as unknown as ReturnType<typeof vi.fn>;
    if (body === undefined) expect(fn).toHaveBeenCalledWith(path);
    else expect(fn).toHaveBeenCalledWith(path, body);
  });

  it("startRun sends again=false by default", async () => {
    await a.startRun("r1");
    expect(api.post).toHaveBeenCalledWith("/automations/rules/r1/run", { again: false });
  });

  it("a draft test run names the saved rule only when there is one", async () => {
    await a.startDraftTestRun(draft, "r1");
    expect(api.post).toHaveBeenLastCalledWith("/automations/rules/test-run", { name: "n", rule_id: "r1" });
    await a.startDraftTestRun(draft);
    expect(api.post).toHaveBeenLastCalledWith("/automations/rules/test-run", draft);
  });

  it("getJob hands the abort signal to the request", async () => {
    const signal = new AbortController().signal;
    await a.getJob("j1", signal);
    expect(api.get).toHaveBeenCalledWith("/automations/jobs/j1", { signal });
  });

  it("listRuns sends only the filters given", async () => {
    await a.listRuns({ rule_id: "r1", state: "failed", limit: 50 });
    expect(api.get).toHaveBeenCalledWith("/automations/runs?rule_id=r1&state=failed&limit=50");
    await a.listRuns();
    expect(api.get).toHaveBeenLastCalledWith("/automations/runs");
  });
});
