import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import * as XLSX from "xlsx";
import { ADMIN, expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

type Item = {
  id: string;
  name: string;
  visibility: string;
  shared_with: unknown[];
  owner_id: string;
  config?: unknown;
  columns?: unknown;
  is_default?: boolean;
  odata_enabled?: boolean;
};

function legacyBundle(sheets: Record<string, Record<string, unknown>[]>): Buffer {
  const workbook = XLSX.utils.book_new();
  for (const [name, rows] of Object.entries(sheets)) {
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet(rows), name);
  }
  const archive = XLSX.CFB.utils.cfb_new();
  XLSX.CFB.utils.cfb_add(archive, "manifest.json", Buffer.from(JSON.stringify({ format_version: "1" })));
  XLSX.CFB.utils.cfb_add(
    archive,
    "workspace.xlsx",
    XLSX.write(workbook, { type: "buffer", bookType: "xlsx" }),
  );
  return XLSX.CFB.write(archive, { fileType: "zip", type: "buffer" });
}

test("Workspace Transfer downloads safe copies and keeps destination access on legacy apply", async ({ page }, testInfo) => {
  requireDisposableStack();
  test.setTimeout(180_000);
  const request = page.request;
  const scratch = new Scratch(request);
  const prefix = `E2E transfer ${randomUUID()}`;
  const reportId = randomUUID();
  const viewId = randomUUID();
  const excludedId = randomUUID();
  const cleanup = [`/api/v1/saved-reports/${reportId}`, `/api/v1/saved-reports/${excludedId}`, `/api/v1/bookmarks/${viewId}`];
  let transferId: string | undefined;
  try {
    const recipient = await scratch.user("viewer");
    const owner = await json<{ id: string }>(await request.get("/api/v1/auth/me"));
    const existingReport = await json<Item>(await request.post("/api/v1/saved-reports", {
      data: { name: `${prefix} local report`, report_type: "matrix", config: {}, visibility: "shared", shared_with: [recipient.id] },
    }));
    cleanup.push(`/api/v1/saved-reports/${existingReport.id}`);
    const existingView = await json<Item>(await request.post("/api/v1/bookmarks", {
      data: { name: `${prefix} local view`, card_type: "Application", columns: ["name"], visibility: "shared", odata_enabled: true, shared_with: [{ user_id: recipient.id, can_edit: true }] },
    }));
    cleanup.push(`/api/v1/bookmarks/${existingView.id}`);

    await gotoApp(page, "/admin/settings");
    await expect(page.getByRole("heading", { name: t("admin:settings.title"), exact: true })).toBeVisible();
    await page.getByRole("tab", { name: t("admin:settings.tabs.migration"), exact: true }).click();
    await page.getByRole("tab", { name: t("admin:settings.tabs.workspaceTransfer"), exact: true }).click();
    await expect(page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.export.button") })).toBeEnabled();
    await expect(page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.import.choose") })).toBeEnabled();

    const downloading = page.waitForEvent("download");
    await page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.export.button") }).click();
    const download = await downloading;
    expect(download.suggestedFilename()).toMatch(/\.zip$/);
    const exportedPath = testInfo.outputPath("workspace-export.zip");
    await download.saveAs(exportedPath);
    const archive = XLSX.CFB.read(await readFile(exportedPath), { type: "buffer" });
    const entry = XLSX.CFB.find(archive, "workspace.xlsx");
    expect(entry).not.toBeNull();
    const workbook = XLSX.read(entry!.content, { type: "buffer" });
    for (const excluded of ["CardFavorites", "DiagramFavorites", "BookmarkShares", "SavedReportShares"]) {
      expect(workbook.SheetNames).not.toContain(excluded);
    }
    for (const [sheet, id] of [["SavedReports", existingReport.id], ["Bookmarks", existingView.id]]) {
      const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(workbook.Sheets[sheet]);
      const copy = rows.find((row) => row.id === id);
      expect(copy).toMatchObject({ workspace_content: true, visibility: "private" });
      if (sheet === "Bookmarks") expect(copy).toMatchObject({ is_default: false, odata_enabled: false });
    }

    const reportRow = { id: reportId, name: `${prefix} new report`, report_type: "matrix", config: "{}", visibility: "public", owner_id__email: ADMIN.email };
    const viewRow = { id: viewId, name: `${prefix} new view`, card_type: "Application", filters: "{}", columns: '["name"]', sort: "{}", visibility: "shared", user_id__email: ADMIN.email, is_default: true, odata_enabled: true };
    const bundle = legacyBundle({
      SavedReports: [reportRow, { ...reportRow, id: existingReport.id, name: `${prefix} source report` }, { ...reportRow, id: excludedId, visibility: "private" }],
      Bookmarks: [viewRow, { ...viewRow, id: existingView.id, name: `${prefix} source view`, visibility: "public", columns: '["description"]' }],
      BookmarkShares: [{ bookmark_id: viewId, user_email: recipient.email, can_edit: true }],
      SavedReportShares: [{ saved_report_id: reportId, user_email: recipient.email }],
    });
    const chooser = page.waitForEvent("filechooser");
    await page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.import.choose") }).click();
    const uploaded = page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/admin/workspace/import"));
    await (await chooser).setFiles({ name: "legacy-workspace.zip", mimeType: "application/zip", buffer: bundle });
    const uploadResponse = await uploaded;
    expect(uploadResponse.ok()).toBe(true);
    transferId = ((await uploadResponse.json()) as { id: string }).id;
    const apply = page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.import.apply") });
    await expect(apply).toBeEnabled({ timeout: 60_000 });
    const reportRowUI = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "SavedReports", exact: true }) });
    await reportRowUI.getByRole("button", { name: t("admin:workspaceTransfer.report.toggleDetails"), exact: true }).click();
    await expect(page.getByText(`${t("admin:workspaceTransfer.report.reason.instance_local")} × 1`, { exact: true })).toBeVisible();
    const reportsBefore = await json<Item[]>(await request.get("/api/v1/saved-reports?filter=my"));
    const viewsBefore = await json<Item[]>(await request.get("/api/v1/bookmarks?filter=my"));
    expect(reportsBefore.some((item) => item.id === reportId)).toBe(false);
    expect(viewsBefore.some((item) => item.id === viewId)).toBe(false);
    const preview = await json<{ diff: { totals: { failed: number; conflict: number } } }>(await request.get(`/api/v1/admin/workspace/import/${transferId}`));
    expect(preview.diff.totals).toMatchObject({ failed: 0, conflict: 0 });

    await apply.click();
    await expect(page.getByText(t("admin:workspaceTransfer.import.done"), { exact: true })).toBeVisible({ timeout: 60_000 });
    await page.reload({ waitUntil: "domcontentloaded" });
    const reports = await json<Item[]>(await request.get("/api/v1/saved-reports?filter=my"));
    const views = await json<Item[]>(await request.get("/api/v1/bookmarks?filter=my"));
    expect(reports.find((item) => item.id === reportId)).toMatchObject({ name: reportRow.name, owner_id: owner.id, visibility: "private", shared_with: [] });
    expect(views.find((item) => item.id === viewId)).toMatchObject({ name: viewRow.name, owner_id: owner.id, visibility: "private", shared_with: [], is_default: false, odata_enabled: false });
    expect(reports.some((item) => item.id === excludedId)).toBe(false);
    for (const [items, before] of [[reports, existingReport], [views, existingView]] as const) {
      const retained = items.find((item) => item.id === before.id);
      expect(retained).toMatchObject({ name: before.name, owner_id: before.owner_id, visibility: before.visibility, shared_with: before.shared_with });
      if (before.id === existingView.id) expect(retained).toMatchObject({ columns: before.columns, is_default: before.is_default, odata_enabled: before.odata_enabled });
      else expect(retained?.config).toEqual(before.config);
    }
  } finally {
    let stillApplying = false;
    if (transferId) {
      const response = await request.delete(`/api/v1/admin/workspace/import/${transferId}`);
      stillApplying = response.status() === 409;
      if (!stillApplying) expect(response.ok()).toBe(true);
    }
    // The disposable stack owns cleanup while an apply job is still running.
    if (!stillApplying) {
      for (const path of cleanup.reverse()) {
        const response = await request.delete(path);
        expect([204, 404], `cleanup ${path}`).toContain(response.status());
      }
      await scratch.dispose();
    }
  }
});
