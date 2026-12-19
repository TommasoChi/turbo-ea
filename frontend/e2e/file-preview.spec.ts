import { randomUUID } from "node:crypto";
import type { APIRequestContext, Browser, Download, Page } from "@playwright/test";
import * as XLSX from "xlsx";
import { BASE_URL, expect, gotoApp, STORAGE_STATE, test as base } from "./fixtures";
import { t } from "./i18n";
import { contextAs, json, requireDisposableStack, Scratch } from "./ppm-support";

type Surface = "card" | "admin" | "decision";
type PreviewFixture = {
  api: APIRequestContext;
  card: string;
  decision: string;
  type: string;
  role: string;
  permissions: Record<string, boolean>;
  reader: { email: string; password: string };
  upload: (name: string, bytes: Buffer, surface?: Surface) => Promise<Attachment>;
  uploads: (enabled: boolean) => Promise<void>;
};
type Attachment = { id: string; name: string; path: string; bytes: Buffer };
const uploadButtonName = (label: string) =>
  new RegExp(`^(?:upload\\s*)?${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`);
const uploadSetting = "/api/v1/settings/file-uploads-enabled";

// Only the disposable E2E database is changed. No deployment configuration is read or written.
const test = base.extend<{ preview: PreviewFixture }>({
  preview: async ({ playwright }, run) => {
    requireDisposableStack();
    const api = await playwright.request.newContext({
      baseURL: BASE_URL,
      storageState: STORAGE_STATE,
    });
    const scratch = new Scratch(api);
    const suffix = randomUUID().replaceAll("-", "");
    const type = `Preview${suffix}`;
    const role = `preview_${suffix}`;
    const before = await json<{ enabled: boolean }>(await api.get(uploadSetting));
    let typeCreated = false;
    let roleCreated = false;
    let decision: string | undefined;
    const uploads = async (enabled: boolean) => {
      await json(await api.patch(uploadSetting, { data: { enabled } }));
      expect(await json(await api.get(uploadSetting))).toEqual({ enabled });
    };
    try {
      await uploads(true);
      const roles = await json<{ key: string; permissions: Record<string, boolean> }[]>(
        await api.get("/api/v1/roles"),
      );
      const viewer = roles.find((item) => item.key === "viewer");
      expect(viewer).toBeDefined();
      const permissions = { ...viewer!.permissions };
      await json(
        await api.post("/api/v1/roles", {
          data: { key: role, label: `E2E preview ${suffix}`, permissions },
        }),
      );
      roleCreated = true;
      await json(
        await api.post("/api/v1/metamodel/types", {
          data: {
            key: type,
            label: `E2E preview ${suffix}`,
            fields_schema: [],
            stakeholder_roles: [],
          },
        }),
      );
      typeCreated = true;
      const card = await scratch.card(type, `E2E preview ${suffix}`);
      decision = (
        await json<{ id: string }>(
          await api.post("/api/v1/adr", {
            data: { title: `E2E preview ${suffix}` },
          }),
        )
      ).id;
      const reader = await scratch.user(role);
      await run({
        api,
        card,
        decision,
        type,
        role,
        permissions,
        reader,
        uploads,
        upload: async (name, bytes, surface = "card") => {
          const endpoint =
            surface === "decision"
              ? `/api/v1/adr/${decision}/files`
              : `/api/v1/cards/${card}/file-attachments`;
          const attachment = await json<{ id: string; name: string }>(
            await api.post(endpoint, {
              multipart: { file: { name, mimeType: "application/octet-stream", buffer: bytes } },
            }),
          );
          return {
            ...attachment,
            bytes,
            path:
              surface === "decision"
                ? `/api/v1/adr/${decision}/files/${attachment.id}/download`
                : `/api/v1/file-attachments/${attachment.id}/download`,
          };
        },
      });
    } finally {
      const failures: string[] = [];
      const cleanup = [
        () => uploads(before.enabled),
        async () => {
          if (decision) expect((await api.delete(`/api/v1/adr/${decision}`)).ok()).toBe(true);
        },
        () => scratch.dispose(),
        async () => {
          if (typeCreated)
            expect(
              (await api.delete(`/api/v1/metamodel/types/${type}?delete_cards=true`)).ok(),
            ).toBe(true);
        },
        // Roles are archived, rather than deleted, by the public API.
        async () => {
          if (roleCreated) await json(await api.post(`/api/v1/roles/${role}/archive`));
        },
        () => api.dispose(),
      ];
      for (const action of cleanup) {
        try {
          await action();
        } catch (error) {
          failures.push(String(error));
        }
      }
      expect(failures, "restore settings and remove synthetic preview fixtures").toEqual([]);
    }
  },
});

async function openSurface(page: Page, fixture: PreviewFixture, surface: Surface) {
  const path =
    surface === "card"
      ? `/cards/${fixture.card}?tab=resources`
      : surface === "decision"
        ? `/ea-delivery/adr/${fixture.decision}`
        : "/admin/settings?tab=resources";
  const listPath =
    surface === "card"
      ? `/api/v1/cards/${fixture.card}/file-attachments`
      : surface === "decision"
        ? `/api/v1/adr/${fixture.decision}/files`
        : "/api/v1/resources";
  const loaded = page.waitForResponse(
    (response) =>
      response.request().method() === "GET" && new URL(response.url()).pathname === listPath,
  );
  await gotoApp(page, path);
  expect((await loaded).ok()).toBe(true);
  if (surface === "admin") {
    await expect(
      page.getByRole("heading", { name: t("admin:resources.title"), exact: true }),
    ).toBeVisible();
  }
}

const dialogFor = (page: Page, file: Attachment) =>
  page.getByRole("dialog", { name: file.name, exact: true });
const fileRow = (page: Page, file: Attachment, surface: Surface) =>
  page.getByRole(surface === "admin" ? "row" : "listitem").filter({ hasText: file.name });

async function actionRow(page: Page, file: Attachment, surface: Surface) {
  if (surface !== "admin") return fileRow(page, file, surface);
  // Filter through the real UI before scrolling: only the fixture row remains,
  // even when AG Grid virtualises the filename column outside the viewport.
  const filtered = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return (
      response.request().method() === "GET" &&
      url.pathname === "/api/v1/resources" &&
      url.searchParams.get("search") === file.name
    );
  });
  await page.getByPlaceholder(t("admin:resources.filters.searchPlaceholder")).fill(file.name);
  const response = await filtered;
  expect(response.ok()).toBe(true);
  const result = (await response.json()) as { items: { id: string }[]; total: number };
  expect(result.total).toBe(1);
  expect(result.items.map((item) => item.id)).toEqual([file.id]);
  await expect(page.getByRole("button", { name: file.name, exact: true })).toBeVisible();
  await page.getByRole("grid").hover();
  await page.mouse.wheel(5000, 0);
  const row = page.getByRole("row").filter({
    has: page.getByRole("button", { name: t("admin:resources.actions.download"), exact: true }),
  });
  await expect(row).toHaveCount(1);
  return row;
}

async function openPreview(page: Page, file: Attachment) {
  await page.getByRole("button", { name: file.name, exact: true }).click();
  const dialog = dialogFor(page, file);
  await expect(dialog).toBeVisible();
  return dialog;
}

async function downloadedBytes(download: Download) {
  const stream = await download.createReadStream();
  expect(stream).not.toBeNull();
  const chunks: Buffer[] = [];
  for await (const chunk of stream!) chunks.push(Buffer.from(chunk));
  return Buffer.concat(chunks);
}

async function expectDownload(page: Page, file: Attachment, action: () => Promise<void>) {
  const pending = page.waitForEvent("download");
  await action();
  const download = await pending;
  expect(download.suggestedFilename()).toBe(file.name);
  expect(await downloadedBytes(download)).toEqual(file.bytes);
}

async function asReader(page: Page, browser: Browser, fixture: PreviewFixture) {
  const reader = await contextAs(browser, fixture.reader);
  try {
    await page.context().clearCookies();
    await page.context().addCookies(await reader.cookies());
  } finally {
    await reader.close();
  }
}

for (const surface of ["card", "admin", "decision"] as const) {
  for (const enabled of [true, false]) {
    test(`${surface}: preview and independent download, uploads ${enabled}`, async ({
      page,
      preview,
    }, testInfo) => {
      const bytes = Buffer.from(
        `Synthetic ${surface} content\n<script>window.previewExecuted=true</script>`,
      );
      const file = await preview.upload(`preview-${randomUUID()}.txt`, bytes, surface);
      await preview.uploads(enabled);
      await page.setViewportSize({ width: 1600, height: 1000 });
      await openSurface(page, preview, surface);
      if (surface !== "admin") {
        await expect(
          page.getByRole("button", { name: uploadButtonName(t("cards:resources.uploadFile")) }),
        ).toHaveCount(enabled ? 1 : 0);
      }
      const name = page.getByRole("button", { name: file.name, exact: true });
      await name.focus();
      await expect(name).toBeFocused();
      await name.press("Enter");
      const dialog = dialogFor(page, file);
      await expect(dialog.getByText(bytes.toString(), { exact: true })).toBeVisible();
      expect(await page.evaluate(() => "previewExecuted" in window)).toBe(false);
      for (const viewport of [
        { width: 1600, height: 1000 },
        { width: 390, height: 844 },
      ]) {
        await page.setViewportSize(viewport);
        await expect(
          dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }),
        ).toBeVisible();
        await expect(
          dialog.getByRole("button", { name: t("common:actions.close"), exact: true }),
        ).toBeVisible();
        await page.screenshot({
          path: testInfo.outputPath(`${surface}-preview-uploads-${enabled}-${viewport.width}.png`),
        });
      }
      await page.setViewportSize({ width: 1600, height: 1000 });
      await expectDownload(page, file, () =>
        dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
      );
      await page.keyboard.press("Escape");
      await expect(dialog).toHaveCount(0);
      const row = await actionRow(page, file, surface);
      const downloadLabel =
        surface === "admin"
          ? t("admin:resources.actions.download")
          : t("cards:resources.downloadFile");
      await expectDownload(page, file, () =>
        row.getByRole("button", { name: downloadLabel, exact: true }).click(),
      );
      await row.getByRole("button", { name: t("common:filePreview.preview"), exact: true }).click();
      await expect(dialog.getByText(bytes.toString(), { exact: true })).toBeVisible();
      await dialog.getByRole("button", { name: t("common:actions.close"), exact: true }).click();
      await expect(dialog).toHaveCount(0);
      if (!enabled) {
        const endpoint =
          surface === "decision"
            ? `/api/v1/adr/${preview.decision}/files`
            : `/api/v1/cards/${preview.card}/file-attachments`;
        expect(
          (
            await preview.api.post(endpoint, {
              multipart: { file: { name: "blocked.txt", mimeType: "text/plain", buffer: bytes } },
            })
          ).status(),
        ).toBe(403);
        if (surface !== "decision") {
          expect(
            (
              await preview.api.put(`/api/v1/file-attachments/${file.id}/content`, {
                multipart: { file: { name: file.name, mimeType: "text/plain", buffer: bytes } },
              })
            ).status(),
          ).toBe(403);
        }
      }
    });
  }
}

for (const surface of ["card", "decision"] as const) {
  test(`${surface}: read-only reader can preview and download with uploads off`, async ({
    page,
    browser,
    preview,
  }) => {
    const file = await preview.upload(
      `reader-${randomUUID()}.txt`,
      Buffer.from("Synthetic reader bytes"),
      surface,
    );
    await preview.uploads(false);
    await asReader(page, browser, preview);
    await openSurface(page, preview, surface);
    const dialog = await openPreview(page, file);
    await expect(dialog.getByText(file.bytes.toString(), { exact: true })).toBeVisible();
    await expectDownload(page, file, () =>
      dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
    );
    await page.keyboard.press("Escape");
    await expect(
      page.getByRole("button", { name: uploadButtonName(t("cards:resources.uploadFile")) }),
    ).toHaveCount(0);
    await expect(
      fileRow(page, file, surface).getByRole("button", {
        name: t("cards:resources.deleteFile"),
        exact: true,
      }),
    ).toHaveCount(0);
  });

  test(`${surface}: test_preview_revoked refetches and never displays previous bytes`, async ({
    page,
    browser,
    preview,
  }) => {
    const file = await preview.upload(
      `revoked-${randomUUID()}.txt`,
      Buffer.from("Synthetic previously authorized bytes"),
      surface,
    );
    await preview.uploads(false);
    await asReader(page, browser, preview);
    await openSurface(page, preview, surface);
    const dialog = await openPreview(page, file);
    await expect(dialog.getByText(file.bytes.toString(), { exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    const permission = surface === "decision" ? "adr.view" : "documents.view";
    await json(
      await preview.api.patch(`/api/v1/roles/${preview.role}`, {
        data: { permissions: { ...preview.permissions, [permission]: false } },
      }),
    );
    let requestsOnReopen = 0;
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === file.path) requestsOnReopen++;
    });
    const denied = page.waitForResponse(
      (response) => new URL(response.url()).pathname === file.path,
    );
    await openPreview(page, file);
    expect((await denied).status()).toBe(403);
    await expect(
      dialog.getByText(t("common:filePreview.loadFailed"), { exact: true }),
    ).toBeVisible();
    const visiblePriorBytes = await dialog
      .getByText(file.bytes.toString(), { exact: true })
      .isVisible();
    const uploadEnabled = (await json<{ enabled: boolean }>(await preview.api.get(uploadSetting)))
      .enabled;
    expect([requestsOnReopen, visiblePriorBytes, uploadEnabled]).toEqual([1, false, false]);
    await page.keyboard.press("Escape");
  });
}

test("hidden card does not disclose its attachment in resources or direct download", async ({
  page,
  browser,
  preview,
}) => {
  const file = await preview.upload(
    `hidden-${randomUUID()}.txt`,
    Buffer.from("Synthetic hidden bytes"),
  );
  await json(
    await preview.api.patch(`/api/v1/metamodel/types/${preview.type}`, {
      data: { role_permissions: { [preview.role]: { "inventory.view": false } } },
    }),
  );
  await asReader(page, browser, preview);
  expect((await page.request.get(file.path)).status()).toBe(404);
  await gotoApp(page, `/cards/${preview.card}?tab=resources`);
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("button", { name: file.name, exact: true })).toHaveCount(0);
  const resources = await json<{ items: { id: string }[] }>(
    await page.request.get(`/api/v1/resources?search=${encodeURIComponent(file.name)}`),
  );
  expect(resources.items.some((item) => item.id === file.id)).toBe(false);
});

test("removed attachment cannot reopen cached preview and disappears after reload", async ({
  page,
  preview,
}) => {
  const file = await preview.upload(
    `removed-${randomUUID()}.txt`,
    Buffer.from("Synthetic removed bytes"),
  );
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(dialog.getByText(file.bytes.toString(), { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  expect((await preview.api.delete(`/api/v1/file-attachments/${file.id}`)).ok()).toBe(true);
  const missing = page.waitForResponse(
    (response) => new URL(response.url()).pathname === file.path,
  );
  await openPreview(page, file);
  expect((await missing).status()).toBe(404);
  await expect(dialog.getByText(t("common:filePreview.loadFailed"), { exact: true })).toBeVisible();
  await expect(dialog.getByText(file.bytes.toString(), { exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await openSurface(page, preview, "card");
  await expect(page.getByRole("button", { name: file.name, exact: true })).toHaveCount(0);
});

for (const extension of ["txt", "csv"] as const) {
  test(`closing a delayed ${extension} preview and opening another ignores the obsolete response`, async ({
    page,
    preview,
  }) => {
    const slow = await preview.upload(
      `slow-${randomUUID()}.${extension}`,
      Buffer.from("Synthetic obsolete bytes"),
    );
    const current = await preview.upload(
      `current-${randomUUID()}.${extension}`,
      Buffer.from("Synthetic current bytes"),
    );
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let started!: () => void;
    const pending = new Promise<void>((resolve) => {
      started = resolve;
    });
    let finished!: () => void;
    const settled = new Promise<void>((resolve) => {
      finished = resolve;
    });
    await page.route(`**${slow.path}`, async (route) => {
      const response = await route.fetch();
      started();
      await gate;
      try {
        await route.fulfill({ response });
      } finally {
        finished();
      }
    });
    try {
      await openSurface(page, preview, "card");
      await openPreview(page, slow);
      await pending;
      await expect(dialogFor(page, slow).getByRole("progressbar")).toBeVisible();
      await page.keyboard.press("Escape");
      const dialog = await openPreview(page, current);
      await expect(dialog.getByText(current.bytes.toString(), { exact: true })).toBeVisible();
      release();
      await settled;
      await expect(dialog.getByText(current.bytes.toString(), { exact: true })).toBeVisible();
      await expect(dialog.getByText(slow.bytes.toString(), { exact: true })).toHaveCount(0);
      await expectDownload(page, current, () =>
        dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
      );
    } finally {
      release();
      await page.unroute(`**${slow.path}`);
    }
  });
}

test("text is visibly truncated at 1 MiB while download keeps every byte", async ({
  page,
  preview,
}) => {
  const file = await preview.upload(
    `large-${randomUUID()}.txt`,
    Buffer.from("x".repeat(1024 * 1024) + "SYNTHETIC_TAIL"),
  );
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(
    dialog.getByText(t("common:filePreview.textTruncated"), { exact: true }),
  ).toBeVisible();
  await expect(dialog.getByText(/SYNTHETIC_TAIL/)).toHaveCount(0);
  await expectDownload(page, file, () =>
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
  );
});

test("CSV preview limits rows and columns with visible warnings", async ({ page, preview }) => {
  const csv = Array.from({ length: 1001 }, (_, row) =>
    Array.from({ length: 101 }, (_, col) => `r${row + 1}c${col + 1}`).join(","),
  ).join("\n");
  const file = await preview.upload(`limits-${randomUUID()}.csv`, Buffer.from(csv));
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(dialog.getByRole("alert")).toContainText(
    t("common:filePreview.rowsTruncated", { rows: "1,000" }),
  );
  await expect(dialog.getByRole("alert")).toContainText(
    t("common:filePreview.columnsTruncated", { columns: "100" }),
  );
  await expect(dialog.getByRole("row")).toHaveCount(1001);
  await expect(dialog.getByRole("columnheader")).toHaveCount(101);
  await expect(dialog.getByRole("cell", { name: "r1000c100", exact: true })).toHaveCount(1);
  await expect(dialog.getByRole("cell", { name: "r1001c1", exact: true })).toHaveCount(0);
  await expect(dialog.getByRole("cell", { name: "r1c101", exact: true })).toHaveCount(0);
});

test("CSV decoding stops at 8 MiB and warns while download keeps every byte", async ({
  page,
  preview,
}) => {
  const file = await preview.upload(
    `decode-limit-${randomUUID()}.csv`,
    Buffer.from("safe,first\n" + "x".repeat(8 * 1024 * 1024) + "\nSYNTHETIC_TAIL,hidden"),
  );
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(dialog.getByRole("alert")).toContainText(t("common:filePreview.textTruncated"));
  await expect(dialog.getByRole("row")).toHaveCount(2);
  await expect(dialog.getByRole("cell", { name: "safe", exact: true })).toBeVisible();
  await expect(dialog.getByRole("cell", { name: "SYNTHETIC_TAIL", exact: true })).toHaveCount(0);
  await expectDownload(page, file, () =>
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
  );
});

test("CSV renders synthetic cells through the real preview and keeps its download intact", async ({ page, preview }, testInfo) => {
  const workers: string[] = [];
  const external: string[] = [];
  const blockedFonts: string[] = [];
  const origin = new URL(BASE_URL).origin;
  const fontStylesheets = new Set([
    "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200",
    "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap",
  ]);
  page.on("worker", (worker) => workers.push(worker.url()));
  await page.context().route("**/*", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (["http:", "https:"].includes(url.protocol) && url.origin !== origin) {
      if (request.resourceType() === "stylesheet" && fontStylesheets.has(url.href)) blockedFonts.push(url.href);
      else external.push(`${request.resourceType()} ${url.href}`);
      await route.abort("blockedbyclient");
    } else await route.continue();
  });
  await page.setViewportSize({ width: 1600, height: 1000 });
  const file = await preview.upload(`valid-${randomUUID()}.csv`, Buffer.from('Name,Code\nSynthetic CSV,007\n"Comma, value",plain'));
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  for (const value of ["Synthetic CSV", "007", "Comma, value"]) {
    await expect(dialog.getByRole("cell", { name: value, exact: true })).toBeVisible();
  }
  await page.screenshot({ path: testInfo.outputPath("csv-valid-desktop.png") });
  expect(workers.length).toBeGreaterThan(0);
  for (const worker of workers) {
    const url = new URL(worker);
    expect(url.origin).toBe(origin);
    expect(url.pathname).toMatch(/\/assets\/sheetPreview\.worker-[^/]+\.js$/);
  }
  expect(external).toEqual([]);
  await testInfo.attach("sheet-worker-network", { body: JSON.stringify({ workers, external, blockedFonts }), contentType: "application/json" });
  await expectDownload(page, file, () =>
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
  );
});

for (const bookType of ["xls", "xlsx", "ods"] as const) {
  test(`${bookType} spreadsheet tabs switch locally between synthetic sheets and keep downloads intact`, async ({ page, preview }, testInfo) => {
    await page.setViewportSize({ width: 1600, height: 1000 });
    const book = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(book, XLSX.utils.aoa_to_sheet([["Synthetic first sheet"]]), "First");
    XLSX.utils.book_append_sheet(
      book,
      XLSX.utils.aoa_to_sheet([["Synthetic second sheet"]]),
      "Second",
    );
    const file = await preview.upload(
      `sheets-${randomUUID()}.${bookType}`,
      Buffer.from(XLSX.write(book, { type: "buffer", bookType })),
    );
    await openSurface(page, preview, "card");
    const dialog = await openPreview(page, file);
    await expect(
      dialog.getByRole("cell", { name: "Synthetic first sheet", exact: true }),
    ).toBeVisible();
    await dialog.getByRole("tab", { name: "Second", exact: true }).click();
    await expect(
      dialog.getByRole("cell", { name: "Synthetic second sheet", exact: true }),
    ).toBeVisible();
    await expect(
      dialog.getByRole("cell", { name: "Synthetic first sheet", exact: true }),
    ).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath(`${bookType}-second-sheet-desktop.png`) });
    await expectDownload(page, file, () =>
      dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
    );
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await openPreview(page, file);
    await expect(dialog.getByRole("cell", { name: "Synthetic first sheet", exact: true })).toBeVisible();
    await expect(dialog.getByRole("cell", { name: "Synthetic second sheet", exact: true })).toHaveCount(0);
  });
}

test("a synthetic workbook above the sheet budget fails harmlessly and remains downloadable", async ({ page, preview }, testInfo) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  const book = XLSX.utils.book_new();
  for (let index = 0; index < 65; index++) {
    XLSX.utils.book_append_sheet(book, XLSX.utils.aoa_to_sheet([["Synthetic budget cell"]]), `Sheet${index + 1}`);
  }
  const file = await preview.upload(`budget-${randomUUID()}.xlsx`, XLSX.write(book, { type: "buffer", bookType: "xlsx" }));
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(dialog.getByText(t("common:filePreview.unavailable"), { exact: true })).toBeVisible();
  await expect(dialog.getByRole("progressbar")).toHaveCount(0);
  await expect(dialog.getByRole("cell")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("workbook-sheet-budget-unavailable-desktop.png") });
  await expectDownload(page, file, () =>
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
  );
});

test("unreadable image shows recovery and leaves explicit download usable", async ({
  page,
  preview,
}, testInfo) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  const file = await preview.upload(
    `unreadable-${randomUUID()}.png`,
    Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0uUAAAAASUVORK5CYII=",
      "base64",
    ),
  );
  await page.route(`**${file.path}`, (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: "not an image" }),
  );
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  await expect(
    dialog.getByText(t("common:filePreview.unavailable"), { exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("card-preview-unreadable-1600.png") });
  await expect(
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }),
  ).toBeEnabled();
  await page.keyboard.press("Escape");
  await page.unroute(`**${file.path}`);
  await expectDownload(page, file, () =>
    fileRow(page, file, "card")
      .getByRole("button", { name: t("cards:resources.downloadFile"), exact: true })
      .click(),
  );
});

test("SVG is an image and does not execute its embedded script", async ({ page, preview }) => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><script>window.svgExecuted=true</script><rect width="40" height="40" fill="orange"/></svg>';
  const file = await preview.upload(`safe-${randomUUID()}.svg`, Buffer.from(svg));
  await openSurface(page, preview, "card");
  const dialog = await openPreview(page, file);
  const image = dialog.getByRole("img", { name: file.name, exact: true });
  await expect(image).toBeVisible();
  await expect(image).toHaveAttribute("src", /^data:image\/svg\+xml;base64,/);
  await expect
    .poll(() => image.evaluate((element) => (element as HTMLImageElement).naturalWidth))
    .toBe(40);
  expect(await page.evaluate(() => "svgExecuted" in window)).toBe(false);
});

for (const extension of ["docx", "pptx"] as const) {
  test(`${extension} remains download-only on all entry points`, async ({ page, preview }) => {
    // The upload validator checks the zip container, not the Office document model.
    const book = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(
      book,
      XLSX.utils.aoa_to_sheet([["Synthetic Office container"]]),
      "Sheet",
    );
    const bytes = XLSX.write(book, { type: "buffer", bookType: "xlsx" });
    for (const surface of ["card", "admin", "decision"] as const) {
      const file = await preview.upload(`unsupported-${randomUUID()}.${extension}`, bytes, surface);
      await openSurface(page, preview, surface);
      await expect(fileRow(page, file, surface)).toBeVisible();
      const row = await actionRow(page, file, surface);
      await expect(
        row.getByRole("button", { name: t("common:filePreview.preview"), exact: true }),
      ).toHaveCount(0);
      const label =
        surface === "admin"
          ? t("admin:resources.actions.download")
          : t("cards:resources.downloadFile");
      await expectDownload(page, file, () =>
        row.getByRole("button", { name: label, exact: true }).click(),
      );
      await expect(page.getByRole("dialog", { name: file.name, exact: true })).toHaveCount(0);
    }
  });
}

test("uploads off with no files offers no preview", async ({ page, preview }) => {
  await preview.uploads(false);
  for (const surface of ["card", "decision"] as const) {
    await openSurface(page, preview, surface);
    const empty =
      surface === "card"
        ? page.getByRole("button", { name: t("cards:resources.fileAttachments") })
        : page.getByText(t("delivery:adr.files.empty"), { exact: true });
    if (surface === "decision") await expect(empty).toBeVisible();
    else await expect(empty).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: t("common:filePreview.preview"), exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: uploadButtonName(t("cards:resources.uploadFile")) }),
    ).toHaveCount(0);
  }
});

test("PDF renders locally with a usable page and download", async ({ page, preview }) => {
  // Minimal one-page synthetic PDF with correct byte offsets and no external assets.
  const content = "BT /F1 14 Tf 20 60 Td (Synthetic PDF preview) Tj ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 120] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  for (const [index, object] of objects.entries()) {
    offsets.push(Buffer.byteLength(pdf));
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`;
  }
  const xref = Buffer.byteLength(pdf);
  pdf += `xref\n0 6\n0000000000 65535 f \n${offsets
    .slice(1)
    .map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`)
    .join("")}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  const file = await preview.upload(`local-${randomUUID()}.pdf`, Buffer.from(pdf));
  const external: string[] = [];
  const origin = new URL(BASE_URL).origin;
  page.on("request", (request) => {
    const url = new URL(request.url());
    // The existing application shell loads its two fonts from Google.
    const shellFont = ["fonts.googleapis.com", "fonts.gstatic.com"].includes(url.hostname);
    if (url.protocol.startsWith("http") && url.origin !== origin && !shellFont)
      external.push(request.url());
  });
  await openSurface(page, preview, "card");
  const workerReady = page.waitForEvent("worker");
  const dialog = await openPreview(page, file);
  expect(new URL((await workerReady).url()).origin).toBe(origin);
  await expect(
    dialog.getByText(t("common:filePreview.pageCount", { count: 1 }), { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("img", { name: t("common:filePreview.pageLabel", { page: 1 }), exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: t("common:filePreview.zoomIn"), exact: true }),
  ).toBeEnabled();
  await expectDownload(page, file, () =>
    dialog.getByRole("button", { name: t("common:filePreview.download"), exact: true }).click(),
  );
  expect(external).toEqual([]);
});
