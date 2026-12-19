import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [{ key: "Application", label: "Application", stakeholder_roles: [], subtypes: [], fields_schema: [] }],
    relationTypes: [],
    loading: false,
  }),
}));
import { AuthProvider } from "@/hooks/AuthContext";
import { mockApi } from "@/test/apiMock";
import { userWith } from "@/test/render";
import RuleEditorPage from "./RuleEditorPage";
import { vocabularyFixture } from "./vocabularyFixture";

/** The real browser history (BrowserRouter), where the guard's Back is asynchronous. */
describe("RuleEditorPage with the real history", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
    mockApi.on("get", "/tag-groups", []);
    mockApi.on("get", "/users", []);
    window.history.replaceState(null, "", "/admin/automations/rules/new");
  });

  it("stays on the new rule's own page after saving it, once the guard's Back has landed", async () => {
    mockApi.on("post", "/automations/rules", (_p, body) => ({
      id: "r9",
      description: "",
      trigger: { kind: "card.created" },
      conditions: { mode: "all", members: [] },
      actions: [],
      options: { once_per_subject: true, reconcile: false },
      enabled: false,
      template_key: null,
      last_run_at: null,
      last_outcome: null,
      problems: [],
      warnings: [],
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
      ...(body as object),
    }));
    mockApi.on("get", "/automations/rules/r9", {
      id: "r9",
      name: "My rule",
      description: "",
      subject_type: "Application",
      trigger: { kind: "card.created" },
      conditions: { mode: "all", members: [] },
      actions: [],
      options: { once_per_subject: true, reconcile: false },
      enabled: false,
      template_key: null,
      last_run_at: null,
      last_outcome: null,
      problems: [],
      warnings: [],
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });
    let landed = 0;
    const onPopState = () => {
      landed += 1;
    };
    window.addEventListener("popstate", onPopState);
    const user = userEvent.setup();
    render(
      <AuthProvider user={userWith("automations.view", "automations.manage")} refreshUser={async () => {}}>
        <BrowserRouter>
          <Routes>
            <Route path="/admin/automations/rules/new" element={<RuleEditorPage />} />
            <Route path="/admin/automations/rules/:id" element={<RuleEditorPage />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>,
    );
    // One paste, not seven keystrokes: each keystroke re-renders the whole editor, and the test is not about typing.
    await user.click(await screen.findByRole("textbox", { name: "Rule name" }));
    await user.paste("My rule");
    await user.click(screen.getByRole("combobox", { name: "Card type" }));
    await user.click(screen.getByRole("option", { name: "Application" }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    // Wait for the Back itself, not for time: once it has landed, a page that had already moved on would be
    // back on /new, so the page being on its own URL afterwards proves it waited for the Back.
    await waitFor(() => expect(landed).toBeGreaterThan(0));
    await waitFor(() => expect(window.location.pathname).toBe("/admin/automations/rules/r9"));
    expect(await screen.findByRole("heading", { level: 1, name: "Edit rule" })).toBeInTheDocument();
    window.removeEventListener("popstate", onPopState);
  });
});
