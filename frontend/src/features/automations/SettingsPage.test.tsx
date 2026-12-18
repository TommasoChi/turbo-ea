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
  mockApi.on("get", PATH, { fallback_user_id: "u1", max_cards_per_scan: 2000 });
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
    expect(mockApi.callsOf("put")[0].body).toEqual({ fallback_user_id: "u1", max_cards_per_scan: 5000 });
  });

  it("puts a refusal in words at the fallback person", async () => {
    mockApi.fail("put", PATH, 422, { code: "fallback_user_invalid" });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await screen.findByText("Ada Lovelace");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("This person cannot be the fallback. Choose someone who is active.")).toBeInTheDocument();
    expect(screen.queryByText("Settings saved.")).not.toBeInTheDocument();
  });

  it("words a problem list the same way", async () => {
    mockApi.fail("put", PATH, 422, { problems: [{ code: "fallback_user_invalid", path: "fallback_user_id", params: {} }] });
    const { user } = renderWithProviders(<SettingsPage />);
    await limit();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/cannot be the fallback/)).toBeInTheDocument();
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
