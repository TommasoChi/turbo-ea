import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({ types: [], relationTypes: [], loading: false }),
}));
vi.mock("@/hooks/useDateFormat", () => ({ useDateFormat: () => ({ formatDateTime: (d: string) => d }) }));
import { AuthProvider } from "@/hooks/AuthContext";
import { mockApi } from "@/test/apiMock";
import { adminUser } from "@/test/render";
import type { AutomationRule } from "@/types";

import AutomationsLayout from "./AutomationsLayout";
import RulesPage from "./RulesPage";
import { vocabularyFixture } from "./vocabularyFixture";

const rule = (id: string, name: string, enabled: boolean): AutomationRule => ({
  id,
  name,
  description: "",
  subject_type: "Application",
  trigger: { kind: "card.updated" },
  conditions: { mode: "all", members: [] },
  actions: [{ kind: "stop" }],
  options: { once_per_subject: true, reconcile: false },
  enabled,
  template_key: null,
  last_run_at: null,
  last_outcome: null,
  problems: [],
  warnings: [],
  created_at: "",
  updated_at: "",
});

describe("the Rules tab under its layout", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/automations/overview", { rules: 2, enabled: 1, executions_30d: 0, failed_30d: 0 });
    mockApi.on("get", "/automations/rules", [rule("a", "Running rule", true), rule("b", "Paused rule", false)]);
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
  });

  it("filters the list when the On tile is clicked, and again for Rules", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/admin/automations"]}>
        <AuthProvider user={adminUser()} refreshUser={async () => {}}>
          <Routes>
            <Route path="/admin/automations" element={<AutomationsLayout />}>
              <Route index element={<RulesPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );
    await screen.findByText("Paused rule");
    expect(screen.getAllByTestId("automation-rule-card")).toHaveLength(2);
    await user.click(screen.getByRole("link", { name: /^on.*1/i }));
    const cards = await screen.findAllByTestId("automation-rule-card");
    expect(cards.map((c) => within(c).getByTestId("automation-rule-open").textContent)).toEqual(["Running rule"]);
    expect(screen.getByRole("tab", { name: "On 1" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("link", { name: /^rules.*2/i }));
    expect(await screen.findAllByTestId("automation-rule-card")).toHaveLength(2);
  });
});
