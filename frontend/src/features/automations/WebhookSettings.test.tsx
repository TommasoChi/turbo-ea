import { screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";

import { WebhookHosts, WebhookSecrets } from "./WebhookSettings";

const PATH = "/automations/webhook-secrets";
const VALUE = "0123456789abcdef-secret";
let stored: string[] = [];

beforeEach(() => {
  stored = ["billing"];
  mockApi.reset();
  mockApi.on("get", PATH, () => ({ names: [...stored] }));
  mockApi.on("put", `${PATH}/crm`, () => {
    stored.push("crm");
    return { names: stored };
  });
  mockApi.on("put", `${PATH}/billing`, () => ({ names: stored }));
  mockApi.on("delete", `${PATH}/billing`, () => {
    stored = [];
  });
});

function Hosts({ refused }: { refused?: string[] }) {
  const [value, setValue] = useState("a.example.com");
  return <WebhookHosts value={value} onChange={setValue} refused={refused ?? []} />;
}

describe("WebhookHosts", () => {
  it("is a multi-line field that says what the list does", async () => {
    const { user } = renderWithProviders(<Hosts />);
    const field = screen.getByRole("textbox", { name: "Allowed hosts" });
    expect(field).toHaveAccessibleDescription(
      "Only these hosts can be called, on any port. Write the name without a port. Leave it empty to keep webhooks off.",
    );
    await user.type(field, "{Enter}b.example.com");
    expect(field).toHaveValue("a.example.com\nb.example.com");
  });

  it("says each refusal at the field", () => {
    renderWithProviders(<Hosts refused={["x/y: not a host", "too many"]} />);
    const field = screen.getByRole("textbox", { name: "Allowed hosts" });
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(/x\/y: not a host.*too many/);
  });
});

const name = () => screen.getByRole("textbox", { name: "Name" });
const secret = () => screen.getByLabelText(/^Secret/, { selector: "input" });
const saveButton = () => screen.getByRole("button", { name: "Save secret" });

describe("WebhookSecrets", () => {
  it("lists the names and says a value is never shown", async () => {
    renderWithProviders(<WebhookSecrets />);
    expect(await screen.findByText("billing")).toBeInTheDocument();
    expect(screen.getByText(/never shown/)).toBeInTheDocument();
    expect(secret()).toHaveAttribute("type", "password");
    expect(secret()).toHaveAttribute("autocomplete", "new-password");
    expect(secret()).toHaveValue("");
  });

  it.each([
    ["crm", VALUE.slice(0, 15), false],
    ["crm", VALUE.slice(0, 16), true],
    ["Crm", VALUE, false],
    ["-crm", VALUE, false],
    ["", VALUE, false],
  ])("lets name %j with secret %j be saved: %s", async (n, v, ok) => {
    const { user } = renderWithProviders(<WebhookSecrets />);
    if (n) await user.type(name(), n);
    await user.type(secret(), v);
    if (ok) expect(saveButton()).toBeEnabled();
    else expect(saveButton()).toBeDisabled();
  });

  it("adds a secret, empties the value and reads the names again", async () => {
    const { user } = renderWithProviders(<WebhookSecrets />);
    await screen.findByText("billing");
    await user.type(name(), "crm");
    await user.type(secret(), VALUE);
    await user.click(saveButton());
    expect(await screen.findByText("crm")).toBeInTheDocument();
    expect(mockApi.callsOf("put")[0]).toMatchObject({ path: `${PATH}/crm`, body: { value: VALUE } });
    expect(secret()).toHaveValue("");
    expect(name()).toHaveValue("");
  });

  it("says a name that exists is replaced", async () => {
    const { user } = renderWithProviders(<WebhookSecrets />);
    await screen.findByText("billing");
    expect(screen.queryByText("This replaces the secret.")).toBeNull();
    await user.type(name(), "billing");
    expect(name()).toHaveAccessibleDescription("This replaces the secret.");
    await user.type(secret(), VALUE);
    await user.click(saveButton());
    expect(await screen.findByText("Secret saved.")).toBeInTheDocument();
    expect(mockApi.callsOf("put")[0].path).toBe(`${PATH}/billing`);
  });

  it("empties the value after a failure too, and words a refusal", async () => {
    mockApi.fail("put", `${PATH}/crm`, 422, {
      problems: [{ code: "webhook_too_many_secrets", path: "name", params: { max: 20 } }],
    });
    const { user } = renderWithProviders(<WebhookSecrets />);
    await user.type(name(), "crm");
    await user.type(secret(), VALUE);
    await user.click(saveButton());
    expect(await screen.findByText("At most 20 signing secrets can be saved.")).toBeInTheDocument();
    expect(secret()).toHaveValue("");
    expect(name()).toHaveValue("crm");
  });

  it("never repeats what the server answered to a failed save", async () => {
    mockApi.fail("put", `${PATH}/crm`, 500, `echo ${VALUE}`);
    const { user } = renderWithProviders(<WebhookSecrets />);
    await user.type(name(), "crm");
    await user.type(secret(), VALUE);
    await user.click(saveButton());
    expect(await screen.findByText("Could not save the secret.")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(VALUE);
    expect(secret()).toHaveValue("");
  });

  it("asks before deleting", async () => {
    const { user } = renderWithProviders(<WebhookSecrets />);
    await user.click(await screen.findByRole("button", { name: "Delete billing" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Rules that sign with it will fail.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(mockApi.callsOf("delete")).toHaveLength(0);
    await user.click(await screen.findByRole("button", { name: "Delete billing" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByText("billing")).toBeNull());
    expect(mockApi.callsOf("delete")[0].path).toBe(`${PATH}/billing`);
  });

  it("says a failed delete did not happen", async () => {
    mockApi.fail("delete", `${PATH}/billing`, 500);
    const { user } = renderWithProviders(<WebhookSecrets />);
    await user.click(await screen.findByRole("button", { name: "Delete billing" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Could not delete the secret.")).toBeInTheDocument();
    expect(screen.getByText("billing")).toBeInTheDocument();
  });

  it("says the names could not be loaded", async () => {
    mockApi.fail("get", PATH, 500);
    renderWithProviders(<WebhookSecrets />);
    expect(await screen.findByText("The secret names could not be loaded.")).toBeInTheDocument();
  });
});
