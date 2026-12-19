import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import WorkspaceTransferAdmin from "./WorkspaceTransferAdmin";

vi.mock("@/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/client")>()),
  api: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
    upload: vi.fn(),
    getRaw: vi.fn(),
  },
}));
vi.mock("@/api/bootstrap", () => ({
  primeBootstrap: vi.fn().mockResolvedValue(undefined),
  resetBootstrap: vi.fn(),
}));
vi.mock("@/hooks/useMetamodel", () => ({
  invalidateCache: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("@/hooks/useCalculatedFields", () => ({
  invalidateCalculatedFields: vi.fn(),
}));

let mockUser: { permissions: Record<string, boolean> } | null = null;
vi.mock("@/hooks/AuthContext", () => ({
  useOptionalAuthUser: () => mockUser,
}));

import i18n from "@/i18n";
import { primeBootstrap, resetBootstrap } from "@/api/bootstrap";
import { api, ApiError } from "@/api/client";
import { invalidateCalculatedFields } from "@/hooks/useCalculatedFields";
import { invalidateCache } from "@/hooks/useMetamodel";

describe("WorkspaceTransferAdmin", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser = null;
    // jsdom lacks URL.createObjectURL — stub it for the download path.
    (URL as unknown as { createObjectURL: () => string }).createObjectURL = () => "blob:x";
    (URL as unknown as { revokeObjectURL: () => void }).revokeObjectURL = () => {};
  });

  it("downloads a bundle when Export is clicked", async () => {
    const blob = new Blob(["zip"], { type: "application/zip" });
    (api.getRaw as ReturnType<typeof vi.fn>).mockResolvedValue({
      blob: async () => blob,
      headers: { get: () => 'attachment; filename="workspace_export.zip"' },
    });

    render(<WorkspaceTransferAdmin />);
    await userEvent.click(screen.getByText("Export bundle"));

    await waitFor(() => {
      expect(api.getRaw).toHaveBeenCalledWith(
        expect.stringContaining("/admin/workspace/export"),
      );
    });
  });

  it("explains exclusions and private copies before download", () => {
    render(<WorkspaceTransferAdmin />);

    const help = screen.getByText(/Download a \.zip bundle/);
    expect(help).toHaveTextContent(/card and diagram favorites/i);
    expect(help).toHaveTextContent(/private reports and inventory views are omitted/i);
    expect(help).toHaveTextContent(/public and shared reports and inventory views become private copies/i);
    expect(help).toHaveTextContent(/recipients, edit permissions, default views and OData publication stay local/i);
    expect(help).toHaveTextContent(/SSO, email, AI provider, MCP and self-registration/i);
    expect(help).toHaveTextContent(/database and backend_data backup/i);
    expect(screen.getByRole("button", { name: /Export bundle/ })).toBeEnabled();
  });

  it("explains the same limits before applying an older bundle", async () => {
    await previewWith({ skipped: 4, skip_reasons: { instance_local: 4 } });

    expect(await screen.findByRole("button", { name: /Apply import/ })).toBeEnabled();
    const warning = screen.getByRole("alert");
    expect(warning).toHaveTextContent(/older bundles/i);
    expect(warning).toHaveTextContent(/card and diagram favorites, private reports and inventory views are ignored/i);
    expect(warning).toHaveTextContent(/new copies of public and shared reports and inventory views are private/i);
    expect(warning).toHaveTextContent(/existing reports and Inventory views keep their content, visibility, recipients, edit permissions, default-view choices and OData publication unchanged/i);
    expect(screen.getByText(/Skipped rows include/)).toHaveTextContent(
      /items already present and data that stays local\. Open a section to see the reasons\./i,
    );
    await userEvent.click(screen.getByLabelText("Toggle details"));
    expect(screen.getByText(/Excluded instance-local data/)).toHaveTextContent(
      /connections, credentials, favorites, private items and access settings.*× 4/i,
    );
    expect(screen.queryByText("instance_local × 4")).not.toBeInTheDocument();
  });

  it("uploads a bundle and renders the dry-run preview", async () => {
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t1",
      filename: "ws.zip",
      status: "parsing",
    });
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t1",
      filename: "ws.zip",
      status: "previewed",
      diff: {
        dry_run: true,
        sections: [
          { sheet: "Cards", created: 3, updated: 0, skipped: 1, conflict: 0, failed: 0, errors: [] },
        ],
        totals: { created: 3, updated: 0, skipped: 1, conflict: 0, failed: 0 },
      },
    });

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["zip"], "ws.zip", { type: "application/zip" });
    await userEvent.upload(fileInput, file);

    // Polling resolves to a "previewed" transfer with a diff → Apply appears.
    await waitFor(
      () => expect(screen.getByText("Apply import")).toBeInTheDocument(),
      { timeout: 4000 },
    );
    expect(screen.getByText("Cards")).toBeInTheDocument();
  });

  it("allows discarding an import interrupted while applying", async () => {
    vi.mocked(api.upload).mockResolvedValue({
      id: "t-interrupted",
      filename: "ws.zip",
      status: "parsing",
    });
    vi.mocked(api.get)
      .mockResolvedValueOnce({ id: "t-interrupted", filename: "ws.zip", status: "previewed" })
      .mockRejectedValueOnce(new TypeError("Network unavailable"))
      .mockResolvedValueOnce({
        id: "t-interrupted",
        filename: "ws.zip",
        status: "failed",
        error_message: "Import interrupted. Changes may have been partially applied.",
      });
    vi.mocked(api.post).mockResolvedValue({
      id: "t-interrupted",
      filename: "ws.zip",
      status: "applying",
    });
    vi.mocked(api.delete).mockResolvedValue(undefined);

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await userEvent.click(
      await screen.findByRole("button", { name: /Apply import/ }, { timeout: 4000 }),
    );

    expect(screen.getByRole("button", { name: "Discard" })).toBeDisabled();
    expect(await screen.findByText("Network unavailable", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(
      await screen.findByText(/Changes may have been partially applied/, {}, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Network unavailable")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Choose bundle/ })).toBeEnabled();
    expect(screen.queryByRole("button", { name: /Apply import/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(api.delete).toHaveBeenCalledWith("/admin/workspace/import/t-interrupted");
    expect(screen.queryByText(/Changes may have been partially applied/)).not.toBeInTheDocument();
  }, 12000);

  it("stops polling when access to a transfer is denied", async () => {
    vi.mocked(api.upload).mockResolvedValue({ id: "t-denied", filename: "ws.zip", status: "parsing" });
    vi.mocked(api.get).mockRejectedValue(new ApiError("Access denied", 403, null));

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    expect(await screen.findByText("Access denied", {}, { timeout: 4000 })).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 2200));
    expect(api.get).toHaveBeenCalledTimes(1);
  }, 8000);

  it("ignores a pending poll when its import is discarded", async () => {
    vi.mocked(api.upload).mockResolvedValue({ id: "t-discarded", filename: "ws.zip", status: "parsing" });
    let resolvePoll!: (value: unknown) => void;
    vi.mocked(api.get).mockReturnValue(new Promise((resolve) => { resolvePoll = resolve; }));
    vi.mocked(api.delete).mockResolvedValue(undefined);

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1), { timeout: 4000 });
    await userEvent.click(screen.getByRole("button", { name: "Discard" }));
    await act(async () => resolvePoll({ id: "t-discarded", filename: "ws.zip", status: "previewed" }));
    expect(screen.queryByText("ws.zip")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Apply import/ })).not.toBeInTheDocument();
  }, 8000);

  it("explains skips and shows an advisory when the bundle's version differs", async () => {
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t2",
      filename: "ws.zip",
      status: "parsing",
    });
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t2",
      filename: "ws.zip",
      status: "previewed",
      source_app_version: "0.0.1-other",
      diff: {
        dry_run: true,
        sections: [
          {
            sheet: "StakeholderRoles",
            created: 0,
            updated: 0,
            skipped: 30,
            conflict: 0,
            failed: 0,
            errors: [],
            skip_reasons: { identical: 30 },
          },
        ],
        totals: { created: 0, updated: 0, skipped: 30, conflict: 0, failed: 0 },
      },
    });

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));

    // Version advisory (source ≠ current build version).
    await waitFor(
      () =>
        expect(
          screen.getByText(/exported from Turbo EA 0\.0\.1-other/),
        ).toBeInTheDocument(),
      { timeout: 4000 },
    );

    // Skipped legend + expandable skip-reason breakdown.
    expect(
      screen.getAllByText(/items already present and data that stays local/).length,
    ).toBeGreaterThan(0);
    await userEvent.click(screen.getByLabelText("Toggle details"));
    expect(screen.getByText(/Already present — identical/)).toBeInTheDocument();
    expect(screen.getByText(/× 30/)).toBeInTheDocument();
  });

  async function previewWith(section: Record<string, unknown>) {
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t3",
      filename: "ws.zip",
      status: "parsing",
    });
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t3",
      filename: "ws.zip",
      status: "previewed",
      diff: {
        dry_run: true,
        sections: [
          {
            sheet: "Diagrams",
            created: 2,
            updated: 0,
            skipped: 0,
            conflict: 0,
            failed: 0,
            errors: [],
            ...section,
          },
        ],
        totals: { created: 2, updated: 0, skipped: 0, conflict: 0, failed: 0 },
      },
    });
    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await waitFor(() => expect(screen.getByText("Diagrams")).toBeInTheDocument(), {
      timeout: 4000,
    });
  }

  it("breaks down what translating the ids inside a section did", async () => {
    await previewWith({
      references: { remapped: 12, relinked_by_name: 3, ambiguous: 1 },
      errors: ["diagram card 'CRM' (Application) matches several cards"],
    });
    await userEvent.click(screen.getByLabelText("Toggle details"));
    expect(screen.getByText("References")).toBeInTheDocument();
    expect(
      screen.getByText("Ids translated to this instance's cards, relations and tags × 12"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Diagram cards relinked by card type and name (older bundle) × 3"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Diagram card matching several cards — left unchanged × 1"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("diagram card 'CRM' (Application) matches several cards"),
    ).toBeInTheDocument();
  });

  it("offers details for a section whose only news is its references", async () => {
    await previewWith({ references: { healed: 2 } });
    await userEvent.click(screen.getByLabelText("Toggle details"));
    expect(screen.getByText("Rows from an earlier import repaired × 2")).toBeInTheDocument();
    expect(screen.queryByText("Skip reasons")).not.toBeInTheDocument();
  });

  it("shows no details toggle when nothing was translated", async () => {
    await previewWith({ references: {} });
    expect(screen.queryByLabelText("Toggle details")).not.toBeInTheDocument();
    expect(screen.queryByText("References")).not.toBeInTheDocument();
  });

  it("says how many users the import will create deactivated (#1435)", async () => {
    await previewWith({ notes: { users_deactivated: 3 } });
    expect(
      screen.getByText(
        "3 users will be created deactivated, because passwords are not transferred. Activate them under Admin → Users once the import is applied.",
      ),
    ).toBeInTheDocument();
  });

  it("uses the singular for one deactivated user", async () => {
    await previewWith({ notes: { users_deactivated: 1 } });
    expect(screen.getByText(/^1 user will be created deactivated/)).toBeInTheDocument();
  });

  it("says how many users the applied import created deactivated", async () => {
    const result = {
      dry_run: false,
      sections: [
        {
          sheet: "Users",
          created: 2,
          updated: 0,
          skipped: 1,
          conflict: 0,
          failed: 0,
          errors: [],
          notes: { users_deactivated: 2 },
        },
        { sheet: "Cards", created: 5, updated: 0, skipped: 0, conflict: 0, failed: 0, errors: [] },
      ],
      totals: { created: 7, updated: 0, skipped: 1, conflict: 0, failed: 0 },
    };
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t4",
      filename: "ws.zip",
      status: "parsing",
    });
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t4",
      filename: "ws.zip",
      status: "applied",
      result,
    });
    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await waitFor(
      () =>
        expect(
          screen.getByText(
            "2 users were created deactivated, because passwords are not transferred. Activate them under Admin → Users.",
          ),
        ).toBeInTheDocument(),
      { timeout: 4000 },
    );
    expect(screen.queryByText(/will be created deactivated/)).not.toBeInTheDocument();
  });

  it("uses the singular for one user the applied import created deactivated", async () => {
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t5",
      filename: "ws.zip",
      status: "parsing",
    });
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t5",
      filename: "ws.zip",
      status: "applied",
      result: {
        dry_run: false,
        sections: [
          {
            sheet: "Users",
            created: 1,
            updated: 0,
            skipped: 0,
            conflict: 0,
            failed: 0,
            errors: [],
            notes: { users_deactivated: 1 },
          },
        ],
        totals: { created: 1, updated: 0, skipped: 0, conflict: 0, failed: 0 },
      },
    });
    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await waitFor(
      () =>
        expect(
          screen.getByText(
            "1 user was created deactivated, because passwords are not transferred. Activate it under Admin → Users.",
          ),
        ).toBeInTheDocument(),
      { timeout: 4000 },
    );
  });

  it("shows no deactivated-users notice when no user is created", async () => {
    await previewWith({ notes: { users_deactivated: 0 } });
    expect(screen.queryByText(/created deactivated/)).not.toBeInTheDocument();
  });

  it("re-primes the app caches once the apply completes", { timeout: 15000 }, async () => {
    (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t3",
      filename: "ws.zip",
      status: "parsing",
    });
    const report = {
      dry_run: false,
      sections: [],
      totals: { created: 1, updated: 0, skipped: 0, conflict: 0, failed: 0 },
    };
    (api.get as ReturnType<typeof vi.fn>)
      .mockResolvedValueOnce({ id: "t3", filename: "ws.zip", status: "previewed", diff: report })
      .mockResolvedValue({ id: "t3", filename: "ws.zip", status: "applied", result: report });
    (api.post as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: "t3",
      filename: "ws.zip",
      status: "applying",
    });

    const { container } = render(<WorkspaceTransferAdmin />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
    await waitFor(() => expect(screen.getByText("Apply import")).toBeInTheDocument(), {
      timeout: 4000,
    });

    await userEvent.click(screen.getByText("Apply import"));
    await waitFor(
      () => expect(screen.getByText("Import applied successfully.")).toBeInTheDocument(),
      { timeout: 6000 },
    );

    expect(resetBootstrap).toHaveBeenCalledTimes(1);
    expect(primeBootstrap).toHaveBeenCalledTimes(1);
    expect(invalidateCache).toHaveBeenCalledTimes(1);
    expect(invalidateCalculatedFields).toHaveBeenCalledTimes(1);
  });
  describe("extensions the workspace uses that are not installed here (#1515)", () => {
    function reportWith(missing: string[] | undefined, dryRun = true) {
      return {
        dry_run: dryRun,
        sections: [
          { sheet: "Cards", created: 1, updated: 0, skipped: 0, conflict: 0, failed: 0, errors: [] },
        ],
        ...(missing === undefined ? {} : { missing_extensions: missing }),
        totals: { created: 1, updated: 0, skipped: 0, conflict: 0, failed: 0 },
      };
    }

    async function importWith(status: "previewed" | "applied", report: unknown) {
      (api.upload as ReturnType<typeof vi.fn>).mockResolvedValue({
        id: "tx",
        filename: "ws.zip",
        status: "parsing",
      });
      (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
        id: "tx",
        filename: "ws.zip",
        status,
        ...(status === "previewed" ? { diff: report } : { result: report }),
      });
      const { container } = render(
        <MemoryRouter initialEntries={["/admin/settings"]}>
          <Routes>
            <Route path="/admin/settings" element={<WorkspaceTransferAdmin />} />
            <Route path="/admin/extensions" element={<p>Extensions page</p>} />
          </Routes>
        </MemoryRouter>,
      );
      const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
      await userEvent.upload(fileInput, new File(["zip"], "ws.zip"));
      await waitFor(() => expect(screen.getByText("Cards")).toBeInTheDocument(), {
        timeout: 4000,
      });
    }

    it("names every missing extension in the preview and links to Extensions", async () => {
      mockUser = { permissions: { "admin.manage_extensions": true } };
      await importWith("previewed", reportWith(["dora", "esg-pack"]));

      const alert = screen
        .getAllByRole("alert")
        .find((a) => a.textContent?.includes("not installed on this instance"));
      expect(alert).toBeDefined();
      if (!alert) return;
      expect(alert).toHaveTextContent(
        "Extensions used by this workspace but not installed on this instance: dora, esg-pack. Their fields and values are imported, but their pages and automatic behaviour are unavailable until they are installed under Admin → Extensions.",
      );
      const link = within(alert).getByRole("link", { name: "Open Extensions" });
      expect(link).toHaveAttribute("href", "/admin/extensions");
      await userEvent.click(link);
      expect(await screen.findByText("Extensions page")).toBeInTheDocument();
    });

    it("names a single missing extension in the applied result too", async () => {
      mockUser = { permissions: { "*": true } };
      await importWith("applied", reportWith(["esg-pack"], false));

      expect(
        screen.getByText(
          "Extensions used by this workspace but not installed on this instance: esg-pack. Their fields and values are imported, but their pages and automatic behaviour are unavailable until they are installed under Admin → Extensions.",
        ),
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Open Extensions" })).toHaveAttribute(
        "href",
        "/admin/extensions",
      );
    });

    it("leaves the link out for someone who may not manage extensions", async () => {
      mockUser = { permissions: { "admin.import_workspace": true } };
      await importWith("previewed", reportWith(["esg-pack"]));

      expect(screen.getByText(/not installed on this instance: esg-pack\./)).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Open Extensions" })).not.toBeInTheDocument();
    });

    it("leaves the link out when no user is known", async () => {
      await importWith("previewed", reportWith(["esg-pack"]));

      expect(screen.getByText(/not installed on this instance: esg-pack\./)).toBeInTheDocument();
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    });

    it("sits apart from the report below it", async () => {
      await importWith("previewed", reportWith(["esg-pack"]));

      const alert = screen.getByText(/not installed on this instance: esg-pack\./).closest(
        '[role="alert"]',
      );
      expect(alert).toHaveStyle({ marginBottom: "16px" });
    });

    it("reads the warning and link from translation keys", async () => {
      mockUser = { permissions: { "admin.manage_extensions": true } };
      const keys = [
        "workspaceTransfer.report.missingExtensions",
        "workspaceTransfer.report.missingExtensionsLink",
      ];
      const bundled = keys.map((key) => i18n.getResource("en", "admin", key) as string);
      i18n.addResource("en", "admin", keys[0], "Missing add-ons: {{keys}}");
      i18n.addResource("en", "admin", keys[1], "Manage add-ons");
      try {
        await importWith("previewed", reportWith(["dora", "esg-pack"]));
        expect(screen.getByText("Missing add-ons: dora, esg-pack")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Manage add-ons" })).toHaveAttribute(
          "href", "/admin/extensions",
        );
      } finally {
        keys.forEach((key, index) => i18n.addResource("en", "admin", key, bundled[index]));
      }
    });

    it("falls back to its inline English when no bundle has text for the keys", async () => {
      mockUser = { permissions: { "*": true } };
      const keys = [
        "workspaceTransfer.report.missingExtensions",
        "workspaceTransfer.report.missingExtensionsLink",
      ];
      const bundled = keys.map((k) => i18n.getResource("en", "admin", k) as string);
      // An empty string counts as missing (returnEmptyString: false).
      keys.forEach((k) => i18n.addResource("en", "admin", k, ""));
      try {
        await importWith("previewed", reportWith(["esg-pack"]));

        expect(
          screen.getByText(
            "Extensions used by this workspace but not installed on this instance: esg-pack. Their fields and values are imported, but their pages and automatic behaviour are unavailable until they are installed under Admin → Extensions.",
          ),
        ).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Open Extensions" })).toBeInTheDocument();
      } finally {
        keys.forEach((k, i) => i18n.addResource("en", "admin", k, bundled[i]));
      }
    });

    it.each([
      ["an empty list", []],
      ["a result from before the field existed", undefined],
    ])("says nothing for %s", async (_label, missing) => {
      mockUser = { permissions: { "*": true } };
      await importWith("previewed", reportWith(missing));

      expect(screen.queryByText(/not installed on this instance/)).not.toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Open Extensions" })).not.toBeInTheDocument();
    });
  });
});
