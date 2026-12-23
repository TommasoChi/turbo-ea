import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import type { AutomationAction } from "@/types";
import { ActionForm, type FormEnv } from "./actionForms";
import { defaultAction } from "./actionModel";
import { formEnv } from "./formEnvFixture";

const SETTINGS = "/automations/settings";
const SECRETS = "/automations/webhook-secrets";

function Harness({ initial, env }: { initial: AutomationAction; env: FormEnv }) {
  const [action, setAction] = useState(initial);
  return (
    <>
      <ActionForm action={action} onChange={setAction} env={env} path="actions[0]" />
      <output data-testid="action">{JSON.stringify(action)}</output>
    </>
  );
}
const out = () => JSON.parse(screen.getByTestId("action").textContent ?? "") as AutomationAction;
const show = (initial: AutomationAction = defaultAction("webhook"), over: Partial<FormEnv> = {}) => ({
  user: userEvent.setup(),
  ...render(
    <MemoryRouter>
      <Harness initial={initial} env={formEnv(over)} />
    </MemoryRouter>,
  ),
});
const address = () => screen.getByRole("textbox", { name: /Address/ });
const secret = () => screen.getByRole("combobox", { name: "Signing secret" });

beforeEach(() => {
  mockApi.reset();
  mockApi.on("get", SETTINGS, { webhook_allow_hosts: ["hooks.example.com", "other.example.com"] });
  mockApi.on("get", SECRETS, { names: ["billing"] });
});

describe("call another system", () => {
  it("writes the address, lists the allowed hosts and says what is sent", async () => {
    const { user } = show();
    expect(address()).toHaveAttribute("maxlength", "2000");
    await user.type(address(), "https://hooks.example.com/a");
    expect(out()).toEqual({ kind: "webhook", url: "https://hooks.example.com/a" });
    expect(await screen.findByText("Allowed hosts: hooks.example.com, other.example.com")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Turbo EA sends the card without cost and license data. A call that fails is not repeated, and the actions after it do not run, so put it last.",
      ),
    ).toBeInTheDocument();
  });

  it("signs with a chosen secret, and Do not sign removes the key", async () => {
    const { user } = show();
    expect(secret()).toHaveTextContent("Do not sign");
    await user.click(secret());
    await user.click(await screen.findByRole("option", { name: "billing" }));
    expect(out().secret).toBe("billing");
    await user.click(secret());
    await user.click(screen.getByRole("option", { name: "Do not sign" }));
    expect(out()).not.toHaveProperty("secret");
  });

  it("says webhooks are off, with a link to Settings, when no host is allowed", async () => {
    mockApi.on("get", SETTINGS, { webhook_allow_hosts: [] });
    show();
    expect(
      await screen.findByRole("link", { name: "Webhooks are off until an administrator lists the allowed hosts in Settings." }),
    ).toHaveAttribute("href", "/admin/automations/settings");
  });

  it("keeps a stored secret name that no longer exists, painted as a problem", async () => {
    const problems = [{ code: "webhook_secret_unknown", path: "actions[0].secret", params: { name: "old" } }];
    const { user } = show({ kind: "webhook", url: "https://hooks.example.com", secret: "old" }, { problems });
    await screen.findByText(/Allowed hosts/);
    expect(secret()).toHaveTextContent("old");
    expect(secret()).toHaveAttribute("aria-invalid", "true");
    await user.click(secret());
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Do not sign", "billing", "old"]);
  });

  it("says the lists could not be loaded and leaves the address usable", async () => {
    mockApi.fail("get", SETTINGS, 500, "boom");
    const { user } = show();
    expect(await screen.findByText("The allowed hosts and secret names could not be loaded.")).toBeInTheDocument();
    await user.type(address(), "https://x");
    expect(out().url).toBe("https://x");
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("shows a masked address read-only and asks the server for nothing", () => {
    show({ kind: "webhook", url: "https://hooks.example.com/…", secret: "billing" }, { disabled: true });
    expect(address()).toBeDisabled();
    expect(address()).toHaveValue("https://hooks.example.com/…");
    expect(secret()).toHaveTextContent("billing");
    expect(secret()).toHaveAttribute("aria-disabled", "true");
    expect(mockApi.callsOf("get")).toHaveLength(0);
  });
});
