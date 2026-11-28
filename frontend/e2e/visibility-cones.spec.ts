import { randomUUID } from "node:crypto";
import * as XLSX from "xlsx";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack } from "./ppm-support";

test("Admin reviews a legacy root and activates and disables visibility cones", async ({
  page,
}) => {
  requireDisposableStack();
  test.setTimeout(120_000);
  const request = page.request;
  const setting = "/api/v1/settings/organization-visibility-cones";
  const before = await json<{ enabled: boolean }>(await request.get(setting));
  const name = `E2E visibility root ${randomUUID()}`;
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(
    workbook,
    XLSX.utils.json_to_sheet([{ type: "Organization", name, status: "ACTIVE" }]),
    "Cards",
  );
  const archive = XLSX.CFB.utils.cfb_new();
  XLSX.CFB.utils.cfb_add(
    archive,
    "manifest.json",
    Buffer.from(JSON.stringify({ format_version: "1" })),
  );
  XLSX.CFB.utils.cfb_add(
    archive,
    "workspace.xlsx",
    XLSX.write(workbook, { type: "buffer", bookType: "xlsx" }),
  );
  const bundle = XLSX.CFB.write(archive, { fileType: "zip", type: "buffer" });
  let transferId: string | undefined;
  let cardId: string | undefined;
  try {
    await json(await request.patch(setting, { data: { enabled: false } }));
    const transfer = await json<{ id: string }>(
      await request.post("/api/v1/admin/workspace/import", {
        multipart: {
          file: { name: "visibility-root.zip", mimeType: "application/zip", buffer: bundle },
        },
      }),
    );
    transferId = transfer.id;
    const transferPath = `/api/v1/admin/workspace/import/${transferId}`;
    const waitForTransfer = async (expected: "previewed" | "applied") => {
      let latest: { status: string; error_message?: string } = { status: "pending" };
      await expect
        .poll(
          async () => {
            latest = await json<typeof latest>(await request.get(transferPath));
            return latest.status;
          },
          { timeout: 45_000, message: "Workspace transfer should finish its background job" },
        )
        .toMatch(new RegExp(`^(?:${expected}|failed)$`));
      expect(latest.status, latest.error_message ?? "Workspace transfer failed").toBe(expected);
    };
    await waitForTransfer("previewed");
    await json(await request.post(`${transferPath}/apply`));
    await waitForTransfer("applied");
    const cards = await json<{ items: { id: string; name: string }[] }>(
      await request.get(
        `/api/v1/cards?type=Organization&search=${encodeURIComponent(name)}&page_size=10`,
      ),
    );
    cardId = cards.items.find((card) => card.name === name)?.id;
    expect(cardId).toBeTruthy();

    await gotoApp(page, "/admin/metamodel");
    await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();
    await page
      .locator("svg text", { hasText: /^Organization$/ })
      .first()
      .click();
    await page.getByRole("tab", { name: t("admin:metamodel.stakeholderPanel.title") }).click();
    const confirmRoot = page.getByRole("button", {
      name: t("admin:metamodel.visibilityCones.confirmRootLabel", { name: `${name} (${cardId})` }),
    });
    const confirmed = page.waitForResponse(
      (response) =>
        response.request().method() === "PATCH" &&
        response.url().endsWith(`/api/v1/cards/${cardId}`),
    );
    await confirmRoot.click();
    expect((await confirmed).ok()).toBe(true);
    await expect(confirmRoot).not.toBeVisible();

    const toggle = page.getByRole("checkbox", {
      name: t("admin:metamodel.visibilityCones.enable"),
    });
    await expect(toggle).toBeEnabled();
    await toggle.click();
    const confirmation = page.getByRole("dialog", {
      name: t("admin:metamodel.visibilityCones.enable"),
    });
    await expect(confirmation).toBeVisible();
    expect((await json<{ enabled: boolean }>(await request.get(setting))).enabled).toBe(false);
    await confirmation
      .getByRole("button", { name: t("admin:metamodel.visibilityCones.enable") })
      .click();
    await expect(toggle).toBeChecked();
    expect((await json<{ enabled: boolean }>(await request.get(setting))).enabled).toBe(true);
    await toggle.click();
    await expect(toggle).not.toBeChecked();
    expect((await json<{ enabled: boolean }>(await request.get(setting))).enabled).toBe(false);
  } finally {
    try {
      if (cardId) expect((await request.delete(`/api/v1/cards/${cardId}`)).ok()).toBe(true);
      if (transferId)
        expect((await request.delete(`/api/v1/admin/workspace/import/${transferId}`)).ok()).toBe(
          true,
        );
    } finally {
      await json(
        await request.patch(setting, { data: { enabled: before.enabled, reviewed: true } }),
      );
    }
  }
});
