import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";

import AutomationsLayout from "./AutomationsLayout";

const OVERVIEW = { rules: 12, enabled: 8, executions_30d: 214, failed_30d: 2 };

function renderLayout(...permissions: string[]) {
  return renderWithProviders(<AutomationsLayout />, {
    route: "/admin/automations",
    routes: [{ path: "/admin/automations/*" }],
    user: userWith(...permissions),
  });
}

describe("AutomationsLayout", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/automations/overview", OVERVIEW);
  });

  it("shows the four tiles with their counts and links", async () => {
    renderLayout("automations.view", "automations.manage");
    const rules = await screen.findByRole("link", { name: /rules.*12/i });
    expect(rules).toHaveAttribute("href", "/admin/automations");
    expect(screen.getByRole("link", { name: /^on.*8/i })).toHaveAttribute(
      "href",
      "/admin/automations?status=on",
    );
    expect(screen.getByRole("link", { name: /runs.*214/i })).toHaveAttribute(
      "href",
      "/admin/automations/activity",
    );
    expect(screen.getByRole("link", { name: /failed.*2/i })).toHaveAttribute(
      "href",
      "/admin/automations/activity?state=failed",
    );
  });

  it("lets the tabs scroll on a narrow screen", async () => {
    const { container } = renderLayout("automations.view", "automations.manage");
    await screen.findByRole("link", { name: /rules.*12/i });
    expect(container.querySelector(".MuiTabs-scrollableX")).not.toBeNull();
  });

  it("offers New rule and the Settings tab to a manager", async () => {
    renderLayout("automations.view", "automations.manage");
    expect(await screen.findByRole("link", { name: "New rule" })).toHaveAttribute(
      "href",
      "/admin/automations/rules/new",
    );
    expect(screen.getByRole("tab", { name: "Settings" })).toBeInTheDocument();
  });

  it("hides New rule and the Settings tab without automations.manage", async () => {
    renderLayout("automations.view");
    await screen.findByRole("link", { name: /rules.*12/i });
    expect(screen.queryByRole("link", { name: "New rule" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Settings" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Activity" })).toBeInTheDocument();
  });
});

describe("AutomationsLayout templates", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/automations/overview", OVERVIEW);
  });

  it("gives everyone the Templates tab and a manager the button to start from one", async () => {
    renderLayout("automations.view", "automations.manage");
    expect(screen.getByRole("tab", { name: "Templates" })).toHaveAttribute("href", "/admin/automations/templates");
    expect(screen.getByRole("link", { name: "Start from a template" })).toHaveAttribute("href", "/admin/automations/templates");
  });

  it("keeps the tab but not the button for a viewer", () => {
    renderLayout("automations.view");
    expect(screen.getByRole("tab", { name: "Templates" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Start from a template" })).not.toBeInTheDocument();
  });
});
