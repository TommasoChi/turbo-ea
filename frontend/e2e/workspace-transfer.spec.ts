import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import type { Page, TestInfo } from "@playwright/test";
import * as XLSX from "xlsx";
import { ADMIN, BASE_URL, expect, gotoApp, STORAGE_STATE, test } from "./fixtures";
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


type ExtensionTransfer = {
  diff?: { dry_run: boolean; missing_extensions: string[]; totals: { failed: number } };
  result?: { dry_run: boolean; missing_extensions: string[]; totals: { failed: number } };
};

async function captureExtensionWarning(page: Page, testInfo: TestInfo, state: string, keys: string[], canManage: boolean) {
  const warning = page.getByRole("alert").filter({ hasText: t("admin:workspaceTransfer.report.missingExtensions", { keys: keys.join(", ") }) });
  const link = warning.getByRole("link", { name: t("admin:workspaceTransfer.report.missingExtensionsLink"), exact: true });
  await expect(warning).toBeVisible();
  await expect(link).toHaveCount(canManage ? 1 : 0);
  if (canManage) await expect(link).toHaveAttribute("href", "/admin/extensions");
  for (const viewport of [{ width: 1600, height: 1000 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await warning.scrollIntoViewIfNeeded();
    await expect(warning).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`${state}-${canManage ? "with" : "without"}-extensions-link-${viewport.width}.png`) });
  }
  await page.setViewportSize({ width: 1600, height: 1000 });
}

for (const canManage of [true, false]) {
  test(`Workspace Transfer warns in preview and successful apply ${canManage ? "with" : "without"} extension administration access`, async ({ page, playwright }, testInfo) => {
    requireDisposableStack();
    test.setTimeout(180_000);
    const admin = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
    const scratch = new Scratch(admin);
    const suffix = randomUUID().replaceAll("-", "");
    const role = `e2e_transfer_${suffix}`;
    const key = `E2eTransfer${suffix}`;
    const keys = [`e2e-a-${suffix}`, `e2e-z-${suffix}`];
    const fields = [{ section: "Synthetic extension", ext: keys[1], fields: [{ key: "synthetic", type: "text", ext: keys[0] }, { key: "duplicate", type: "text", ext: keys[1] }] }];
    let transferId: string | undefined;
    let roleCreated = false;
    try {
      await json(await admin.post("/api/v1/roles", { data: { key: role, label: role, permissions: { "admin.settings": true, "admin.import_workspace": true, "admin.manage_extensions": canManage } } }));
      roleCreated = true;
      const importer = await scratch.user(role);
      await json(await page.request.post("/api/v1/auth/login", { data: { email: importer.email, password: importer.password } }));
      const me = await json<{ id: string; permissions: Record<string, boolean> }>(await page.request.get("/api/v1/auth/me"));
      expect(me.id).toBe(importer.id);
      expect(me.permissions["admin.manage_extensions"]).toBe(canManage);
      await gotoApp(page, "/admin/settings");
      await expect(page.getByRole("heading", { name: t("admin:settings.title"), exact: true })).toBeVisible();
      await page.getByRole("tab", { name: t("admin:settings.tabs.migration"), exact: true }).click();
      await page.getByRole("tab", { name: t("admin:settings.tabs.workspaceTransfer"), exact: true }).click();
      const chooser = page.waitForEvent("filechooser");
      await page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.import.choose") }).click();
      const uploaded = page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/api/v1/admin/workspace/import"));
      await (await chooser).setFiles({ name: "synthetic-missing-extensions.zip", mimeType: "application/zip", buffer: legacyBundle({ CardTypes: [{ key, label: key, fields_schema: JSON.stringify(fields), subtypes: "[]" }] }) });
      const uploadResponse = await uploaded;
      expect(uploadResponse.ok()).toBe(true);
      transferId = ((await uploadResponse.json()) as { id: string }).id;
      const apply = page.getByRole("main").getByRole("button", { name: t("admin:workspaceTransfer.import.apply") });
      await expect(apply).toBeEnabled({ timeout: 60_000 });
      const preview = await json<ExtensionTransfer>(await page.request.get(`/api/v1/admin/workspace/import/${transferId}`));
      expect(preview.diff).toMatchObject({ dry_run: true, missing_extensions: keys, totals: { failed: 0 } });
      expect((await admin.get(`/api/v1/metamodel/types/${key}`)).status()).toBe(404);
      await captureExtensionWarning(page, testInfo, "preview", keys, canManage);
      await apply.click();
      await expect(page.getByText(t("admin:workspaceTransfer.import.done"), { exact: true })).toBeVisible({ timeout: 60_000 });
      const applied = await json<ExtensionTransfer>(await page.request.get(`/api/v1/admin/workspace/import/${transferId}`));
      expect(applied.result).toMatchObject({ dry_run: false, missing_extensions: keys, totals: { failed: 0 } });
      await captureExtensionWarning(page, testInfo, "applied", keys, canManage);
      await page.reload({ waitUntil: "domcontentloaded" });
      const persisted = await json<{ key: string; fields_schema: unknown }>(await admin.get(`/api/v1/metamodel/types/${key}`));
      expect(persisted.key).toBe(key);
      expect(persisted.fields_schema).toEqual([{
        section: "Synthetic extension",
        ext: keys[1],
        fields: [
          { key: "synthetic", type: "text", ext: keys[0], ext_locked: true },
          { key: "duplicate", type: "text", ext: keys[1], ext_locked: true },
        ],
      }]);
    } finally {
      // A running import owns the destination until the disposable stack is torn down.
      const discarded = transferId ? await admin.delete(`/api/v1/admin/workspace/import/${transferId}`) : undefined;
      if (discarded?.status() !== 409) {
        if (discarded) expect(discarded.ok()).toBe(true);
        expect([200, 204, 404]).toContain((await admin.delete(`/api/v1/metamodel/types/${key}`)).status());
        await scratch.dispose();
        if (roleCreated) await json(await admin.post(`/api/v1/roles/${role}/archive`));
      }
      await admin.dispose();
    }
  });
}
