import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import UserMultiSelect, {
  cachedUserOptions,
  fetchUserOptions,
  invalidateUserOptions,
  type UserOption,
} from "./UserMultiSelect";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn() },
}));

import { api } from "@/api/client";

const USERS: UserOption[] = [
  { id: "u1", display_name: "Jane Doe", email: "jane@acme.com" },
  { id: "u2", display_name: "John Roe", email: "john@acme.com" },
];

function Harness(props: Partial<React.ComponentProps<typeof UserMultiSelect>>) {
  const [value, setValue] = useState<UserOption[]>([]);
  return <UserMultiSelect value={value} onChange={setValue} label="People" {...props} />;
}

describe("UserMultiSelect", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset();
    invalidateUserOptions();
  });

  it("browses on open and selects multiple users as chips", async () => {
    vi.mocked(api.get).mockResolvedValue(USERS);

    const { container } = render(<Harness />);
    await userEvent.click(screen.getByLabelText("People"));

    await waitFor(() => expect(screen.getByText("Jane Doe")).toBeInTheDocument());
    expect(vi.mocked(api.get)).toHaveBeenCalledWith("/users");

    await userEvent.click(screen.getByText("Jane Doe"));
    await userEvent.click(screen.getByLabelText("People"));
    await userEvent.click(screen.getByText("John Roe"));

    // Both selections render as chips.
    await waitFor(() =>
      expect(container.querySelectorAll(".MuiChip-root")).toHaveLength(2),
    );
  });

  it("lists and filters by name a user whose e-mail is hidden (null)", async () => {
    vi.mocked(api.get).mockResolvedValue([
      { id: "u1", display_name: "Jane Doe", email: "jane@acme.com" },
      { id: "u2", display_name: "John Roe", email: null },
    ]);

    render(<Harness />);
    const input = screen.getByLabelText("People");
    await userEvent.click(input);
    expect(await screen.findByText("John Roe")).toBeInTheDocument();

    await userEvent.type(input, "jane");
    expect(await screen.findByText("Jane Doe")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("John Roe")).not.toBeInTheDocument());
  });

  it("does not refill the cache from a request dropped by invalidateUserOptions", async () => {
    let release!: (u: UserOption[]) => void;
    vi.mocked(api.get).mockReturnValueOnce(new Promise((r) => (release = r)));
    const pending = fetchUserOptions();
    invalidateUserOptions();
    release(USERS);
    await pending;
    expect(cachedUserOptions()).toBeNull();
    vi.mocked(api.get).mockResolvedValueOnce([]);
    await fetchUserOptions();
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("keeps a newer in-flight request when a dropped one settles", async () => {
    let releaseOld!: (u: UserOption[]) => void;
    let releaseNew!: (u: UserOption[]) => void;
    vi.mocked(api.get)
      .mockReturnValueOnce(new Promise((r) => (releaseOld = r)))
      .mockReturnValueOnce(new Promise((r) => (releaseNew = r)));
    const old = fetchUserOptions();
    invalidateUserOptions();
    const fresh = fetchUserOptions();
    releaseOld(USERS);
    await old;
    // The old settle must not clear the newer inflight: this call joins it.
    const joined = fetchUserOptions();
    expect(api.get).toHaveBeenCalledTimes(2);
    releaseNew([USERS[1]]);
    expect(await joined).toEqual([USERS[1]]);
    expect(await fresh).toEqual([USERS[1]]);
    expect(cachedUserOptions()).toEqual([USERS[1]]);
  });

  it("clears the inflight request once it settles", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("boom"));
    await expect(fetchUserOptions()).rejects.toThrow("boom");
    vi.mocked(api.get).mockResolvedValueOnce(USERS);
    await fetchUserOptions();
    expect(api.get).toHaveBeenCalledTimes(2);
  });

  it("finds a user by part of the e-mail in any case and hides non-matches", async () => {
    vi.mocked(api.get).mockResolvedValue([{ ...USERS[0], email: "Jane@AcMe.com" }, USERS[1]]);
    render(<Harness />);
    const input = screen.getByLabelText("People");
    await userEvent.click(input);
    expect(await screen.findByText("John Roe")).toBeInTheDocument();

    await userEvent.type(input, "jane@ACME");
    expect(await screen.findByText("Jane Doe")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("John Roe")).not.toBeInTheDocument());

    await userEvent.clear(input);
    await userEvent.type(input, "zzz");
    await waitFor(() => expect(screen.queryByText("Jane Doe")).not.toBeInTheDocument());
    expect(screen.queryByText("John Roe")).not.toBeInTheDocument();
  });

  it("labels each chip with the name, else the e-mail, else nothing", () => {
    const { container } = render(
      <UserMultiSelect
        label="People"
        onChange={() => {}}
        value={[
          { id: "a", display_name: "Ann", email: null },
          { id: "b", display_name: "", email: "bob@acme.com" },
          { id: "c", display_name: "", email: null },
        ]}
      />,
    );
    const labels = Array.from(container.querySelectorAll(".MuiChip-label")).map(
      (n) => n.textContent,
    );
    expect(labels).toEqual(["Ann", "bob@acme.com", ""]);
  });

  it("excludes ids passed via excludeIds", async () => {
    vi.mocked(api.get).mockResolvedValue(USERS);

    render(<Harness excludeIds={["u2"]} />);
    await userEvent.click(screen.getByLabelText("People"));

    await waitFor(() => expect(screen.getByText("Jane Doe")).toBeInTheDocument());
    expect(screen.queryByText("John Roe")).not.toBeInTheDocument();
  });

  it("lists the users another picker cached after this one mounted", async () => {
    vi.mocked(api.get).mockResolvedValue(USERS);
    render(<Harness />);
    await fetchUserOptions();
    await userEvent.click(screen.getByLabelText("People"));
    expect(await screen.findByText("Jane Doe")).toBeInTheDocument();
    expect(vi.mocked(api.get)).toHaveBeenCalledTimes(1);
  });

  it("shares one request across pickers via the module cache", async () => {
    vi.mocked(api.get).mockResolvedValue(USERS);

    render(
      <>
        <Harness label="People" />
      </>,
    );
    await userEvent.click(screen.getByLabelText("People"));
    await waitFor(() => expect(screen.getByText("Jane Doe")).toBeInTheDocument());
    await userEvent.keyboard("{Escape}");

    // Re-open: cache hit, no second request.
    await userEvent.click(screen.getByLabelText("People"));
    await waitFor(() => expect(screen.getByText("Jane Doe")).toBeInTheDocument());
    expect(vi.mocked(api.get)).toHaveBeenCalledTimes(1);
  });
});
