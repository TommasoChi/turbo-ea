import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";

import SettingsPage from "./SettingsPage";

const PATH = "/automations/settings";
const USERS = [
  { id: "u1", display_name: "Ada Lovelace", email: "ada@test.local" },
  { id: "u2", display_name: "Alan Turing", email: "alan@test.local" },
];

beforeEach(() => {
  invalidateUserOptions();
  mockApi.reset();
  mockApi.on("get", PATH, { fallback_user_id: "u1", max_cards_per_scan: 2000, notify_window_minutes: 15, webhook_allow_hosts: ["old.example.com"] });
  mockApi.on("get", "/automations/webhook-secrets", { names: [] });
  mockApi.on("get", "/users", USERS);
  mockApi.on("put", PATH, (_p, body) => body);
});

const limit = () => screen.findByRole("textbox", { name: "Cards per scheduled scan" });

describe("SettingsPage", () => {
  it("loads the fallback person and the scan limit, with a line saying what each is for", async () => {
    renderWithProviders(<SettingsPage />);
    expect(await limit()).toHaveValue("2000");
    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
    expect(screen.getByText(/used when a rule must hand something to a person and nobody matches/i)).toBeInTheDocument();
    expect(screen.getByText(/at most this many cards/i)).toBeInTheDocument();
  });

  it("refuses a limit outside 100 to 20,000 before sending anything", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await limit();
    await user.clear(field);
    await user.type(field, "50");
    expect(screen.getByText("Enter a whole number from 100 to 20,000.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(mockApi.callsOf("put")).toHaveLength(0);
  });

  it("saves what was entered and says so", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await limit();
    await screen.findByText("Ada Lovelace");
    await user.clear(field);
    await user.type(field, "5000");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Settings saved.")).toBeInTheDocument();
    expect(mockApi.callsOf("put")[0].body).toEqual({
      fallback_user_id: "u1",
      max_cards_per_scan: 5000,
      notify_window_minutes: 15,
    });
  });

  it.each([
    ["99", false],
    ["100", true],
    ["20000", true],
    ["20001", false],
  ])("takes %s as a limit: %s", async (typed, accepted) => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await limit();
    await user.clear(field);
    await user.type(field, typed);
    const save = screen.getByRole("button", { name: "Save" });
    if (accepted) expect(save).toBeEnabled();
    else expect(save).toBeDisabled();
    expect(screen.queryByText("Enter a whole number from 100 to 20,000.") === null).toBe(accepted);
  });

  it("ties the fallback picker to its help line, and to the refusal once there is one", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "fallback_user_invalid", path: "fallback_user_id", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await screen.findByText("Ada Lovelace");
    expect(screen.getByRole("combobox")).toHaveAccessibleDescription(/used when a rule must hand something to a person/i);
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("This person cannot be the fallback. Choose someone who is active.");
    expect(screen.getByRole("combobox")).toHaveAccessibleDescription(/cannot be the fallback/);
  });

  it("marks an empty limit as invalid and tells why to a screen reader", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await limit();
    expect(field).toHaveAccessibleDescription(/at most this many cards/i);
    expect(field).not.toHaveAttribute("aria-invalid", "true");
    await user.clear(field);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Enter a whole number from 100 to 20,000.");
  });

  it("puts a refusal in words at the fallback person, and takes it away once another is chosen", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "fallback_user_invalid", path: "fallback_user_id", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await screen.findByText("Ada Lovelace");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const words = "This person cannot be the fallback. Choose someone who is active.";
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.queryByText("Settings saved.")).not.toBeInTheDocument();
    await user.type(screen.getByRole("combobox"), "Alan");
    await user.click(await screen.findByRole("option", { name: /Alan Turing/ }));
    await waitFor(() => expect(screen.queryByText(words)).not.toBeInTheDocument());
    expect(screen.getByText(/used when a rule must hand something to a person/i)).toBeInTheDocument();
  });

  it("shows the refusal to change the fallback at the fallback person, not in the list", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "fallback_grant_required", path: "fallback_user_id", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await limit();
    await screen.findByText("Ada Lovelace");
    await user.clear(field);
    await user.type(field, "500");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const words = "You are not allowed to change the fallback person, because that person can receive stakeholder roles.";
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveAccessibleDescription(words);
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(field).toHaveValue("500");
  });

  it("shows another refused problem in a list, in words", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "actions_required", path: "actions", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Add at least one action.")).toBeInTheDocument();
  });

  it("words the refusal of a reader who cannot see every card, with no field to point at", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "read_scope_restricted", path: "", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Some cards are hidden from you, and a rule runs on every card of its type, so you are not allowed to do this.")).toBeInTheDocument();
    expect(screen.queryByText("Settings saved.")).toBeNull();
  });

  it("says the settings could not be loaded", async () => {
    mockApi.fail("get", PATH, 500);
    renderWithProviders(<SettingsPage />);
    expect(await screen.findByText("The settings could not be loaded.")).toBeInTheDocument();
  });

  it("says a failed save did not happen", async () => {
    mockApi.fail("put", PATH, 500);
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText(/Could not save the settings/)).toBeInTheDocument());
  });
});

describe("SettingsPage, grouping", () => {
  const window_ = () => screen.findByRole("textbox", { name: "Group notifications for (minutes)" });

  it("saves the grouping window and says what 0 means", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await window_();
    expect(field).toHaveValue("15");
    expect(field).toHaveAccessibleDescription(/one summary/i);
    await user.clear(field);
    await user.type(field, "0");
    expect(field).toHaveAccessibleDescription("Each notification is sent at once.");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Settings saved.");
    expect(mockApi.callsOf("put")[0].body).toMatchObject({ notify_window_minutes: 0 });
  });

  it("refuses a window over a day", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await window_();
    await user.clear(field);
    await user.type(field, "1441");
    expect(field).toHaveAccessibleDescription("Enter a whole number from 0 to 1,440.");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});

describe("SettingsPage, webhooks", () => {
  const hosts = () => screen.findByRole("textbox", { name: "Allowed hosts" });

  it("sends the hosts one per line, trimmed, beside the other settings", async () => {
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await hosts();
    expect(field).toHaveValue("old.example.com");
    await user.clear(field);
    await user.type(field, "  a.example.com {Enter}{Enter}b.example.com{Enter}");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Settings saved.");
    expect(mockApi.callsOf("put")[0].body).toMatchObject({
      max_cards_per_scan: 2000,
      webhook_allow_hosts: ["a.example.com", "b.example.com"],
    });
  });

  it("names the refused host beside the field, until the list is edited", async () => {
    mockApi.fail("put", PATH, 422, {
      problems: [{ code: "webhook_host_invalid", path: "webhook_allow_hosts[1]", params: {} }],
    });
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await hosts();
    await user.clear(field);
    await user.type(field, "a.example.com{Enter}{Enter}b.example.com:8443");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const words = "b.example.com:8443: Write a host name only, without a scheme, port or path.";
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("list")).toBeNull();
    await user.type(field, "x");
    expect(screen.queryByText(words)).toBeNull();
  });

  it("says too many hosts at the field", async () => {
    mockApi.fail("put", PATH, 422, {
      problems: [{ code: "webhook_too_many_hosts", path: "webhook_allow_hosts", params: { max: 50 } }],
    });
    const { user } = renderWithProviders(<SettingsPage />);
    const field = await hosts();
    await user.type(field, "{Enter}new.example.com");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("List at most 50 hosts.")).toBeInTheDocument();
    expect(field).toHaveAccessibleDescription("List at most 50 hosts.");
  });

  it("offers the signing secrets on the same page", async () => {
    renderWithProviders(<SettingsPage />);
    expect(await screen.findByRole("heading", { name: "Signing secrets" })).toBeInTheDocument();
  });
});
