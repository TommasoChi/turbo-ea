import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";
import * as XLSX from "xlsx";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

const setting = "/api/v1/settings/organization-visibility-cones";
type Root = { id: string; name: string; confirmed: boolean };

async function openRoots(page: Page) {
  const types = await json<{ key: string; label: string }[]>(
    await page.request.get("/api/v1/metamodel/types"),
  );
  const organization = types.find((type) => type.key === "Organization");
  expect(organization).toBeDefined();
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();
  await page.getByRole("button", { name: organization!.label, exact: true }).click();
  await page.getByRole("tab", { name: t("admin:metamodel.stakeholderPanel.title") }).click();
  await expect(visibilityToggle(page)).toBeEnabled();
}

function visibilityToggle(page: Page) {
  return page.getByRole("checkbox", { name: t("admin:metamodel.visibilityCones.enable") });
}

async function showRoot(page: Page, root: { id: string }) {
  const link = page.getByRole("link", { name: root.id, exact: true });
  const previous = page.getByRole("button", {
    name: t("admin:metamodel.visibilityCones.previous"),
    exact: true,
  });
  while ((await previous.isVisible()) && (await previous.isEnabled())) {
    const loaded = page.waitForResponse(
      (response) => response.request().method() === "GET" && response.url().includes(`${setting}?`),
    );
    await previous.click();
    expect((await loaded).ok()).toBe(true);
    await expect(visibilityToggle(page)).toBeEnabled();
  }
  while (!(await link.isVisible())) {
    const next = page.getByRole("button", {
      name: t("admin:metamodel.visibilityCones.next"),
      exact: true,
    });
    await expect(next).toBeEnabled();
    const loaded = page.waitForResponse(
      (response) => response.request().method() === "GET" && response.url().includes(`${setting}?`),
    );
    await next.click();
    expect((await loaded).ok()).toBe(true);
    await expect(visibilityToggle(page)).toBeEnabled();
  }
  await expect(link).toBeVisible();
}

function rootAction(page: Page, root: { id: string; name: string }, action: string) {
  return page.getByRole("button", {
    name: t(`admin:metamodel.visibilityCones.${action}Label`, {
      name: `${root.name} (${root.id})`,
    }),
    exact: true,
  });
}

async function rootChanged(page: Page, id: string, action: () => Promise<void>) {
  const updated = page.waitForResponse(
    (response) =>
      response.request().method() === "PATCH" && response.url().endsWith(`${setting}/roots/${id}`),
  );
  await action();
  const response = await updated;
  expect(response.status()).toBe(204);
  expect(await response.text()).toBe("");
  await expect(visibilityToggle(page)).toBeEnabled();
}

async function reviewedRoots(page: Page, search: string) {
  return json<{ roots: Root[]; enabled: boolean }>(
    await page.request.get(
      `${setting}?include_confirmed=true&limit=100&search=${encodeURIComponent(search)}`,
    ),
  );
}

test("Admin confirms, revokes and changes roots without moving the chart", async ({ page }) => {
  requireDisposableStack();
  test.setTimeout(180_000);
  const request = page.request;
  const before = await json<{ enabled: boolean }>(await request.get(setting));
  const scratch = new Scratch(request);
  const prefix = `E2E visibility root ${randomUUID()}`;
  const name = `${prefix} source`;
  const replacementName = `${prefix} replacement`;
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(
    workbook,
    XLSX.utils.json_to_sheet([
      { type: "Organization", name, status: "ACTIVE" },
      { type: "Organization", name: `${prefix} unrelated`, status: "ACTIVE" },
      { type: "Organization", name: replacementName, status: "ACTIVE" },
    ]),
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
  const cardIds: string[] = [];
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
        `/api/v1/cards?type=Organization&search=${encodeURIComponent(prefix)}&page_size=10`,
      ),
    );
    cardIds.push(...cards.items.map((card) => card.id));
    const source = cards.items.find((card) => card.name === name)!;
    const target = cards.items.find((card) => card.name === replacementName)!;
    const unrelated = cards.items.find((card) => card.name === `${prefix} unrelated`)!;
    expect(source).toBeDefined();
    expect(target).toBeDefined();
    expect(unrelated).toBeDefined();
    await json(
      await request.patch(`/api/v1/cards/${unrelated.id}`, {
        data: { name: replacementName },
      }),
    );
    unrelated.name = replacementName;
    expect(
      (
        await request.patch(`${setting}/roots/${unrelated.id}`, {
          data: { confirmed: true },
        })
      ).status(),
    ).toBe(204);

    await openRoots(page);
    await showRoot(page, source);
    await rootChanged(page, source.id, () => rootAction(page, source, "confirmRoot").click());
    await expect(rootAction(page, source, "revokeRoot")).toBeVisible();

    const me = await json<{ id: string }>(await request.get("/api/v1/auth/me"));
    const childId = await scratch.card("Organization", `${prefix} child`, {
      parent_id: source.id,
      position_responsible_user_id: me.id,
    });
    const toggle = visibilityToggle(page);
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

    await rootAction(page, source, "revokeRoot").click();
    const revokeDialog = page.getByRole("dialog", {
      name: t("admin:metamodel.visibilityCones.revokeRoot"),
      exact: true,
    });
    await expect(revokeDialog).toContainText(source.id);
    await revokeDialog
      .getByRole("button", { name: t("common:actions.cancel"), exact: true })
      .click();
    expect(
      (await reviewedRoots(page, name)).roots.find((root) => root.id === source.id)?.confirmed,
    ).toBe(true);
    await rootAction(page, source, "revokeRoot").click();
    await rootChanged(page, source.id, () =>
      revokeDialog
        .getByRole("button", {
          name: t("admin:metamodel.visibilityCones.revokeRoot"),
          exact: true,
        })
        .click(),
    );
    await expect(rootAction(page, source, "confirmRoot")).toBeVisible();
    expect(
      (await reviewedRoots(page, name)).roots.find((root) => root.id === source.id)?.confirmed,
    ).toBe(false);
    await expect(toggle).toBeChecked();
    await rootChanged(page, source.id, () => rootAction(page, source, "confirmRoot").click());

    await rootAction(page, source, "changeRoot").click();
    const changeDialog = page.getByRole("dialog", {
      name: t("admin:metamodel.visibilityCones.changeRoot"),
      exact: true,
    });
    const picker = changeDialog.getByRole("combobox", {
      name: t("admin:metamodel.visibilityCones.replacementRoot"),
      exact: true,
    });
    await picker.fill(replacementName);
    await expect(
      page.getByRole("option", { name: `${replacementName} (${unrelated.id})`, exact: true }),
    ).toBeVisible();
    await page
      .getByRole("option", { name: `${replacementName} (${target.id})`, exact: true })
      .click();
    await expect(changeDialog).toContainText(source.id);

    const failure = "E2E temporary root update failure";
    await page.route(
      `**${setting}/roots/${source.id}`,
      (route) =>
        route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ detail: failure }),
        }),
      { times: 1 },
    );
    const changeButton = changeDialog.getByRole("button", {
      name: t("admin:metamodel.visibilityCones.changeRoot"),
      exact: true,
    });
    await changeButton.click();
    await expect(changeDialog.getByRole("alert")).toContainText(failure);
    expect(
      (await reviewedRoots(page, name)).roots.find((root) => root.id === source.id)?.confirmed,
    ).toBe(true);
    await rootChanged(page, source.id, () => changeButton.click());
    await expect(changeDialog).not.toBeVisible();
    const after = await reviewedRoots(page, prefix);
    expect(after.enabled).toBe(true);
    expect(after.roots.find((root) => root.id === source.id)?.confirmed).toBe(false);
    expect(after.roots.find((root) => root.id === target.id)?.confirmed).toBe(true);
    expect(after.roots.find((root) => root.id === unrelated.id)?.confirmed).toBe(true);
    for (const id of [source.id, target.id, unrelated.id]) {
      expect(
        (await json<{ parent_id: string | null }>(await request.get(`/api/v1/cards/${id}`)))
          .parent_id,
      ).toBeNull();
    }
    expect(
      (await json<{ parent_id: string | null }>(await request.get(`/api/v1/cards/${childId}`)))
        .parent_id,
    ).toBe(source.id);
    await page.reload({ waitUntil: "domcontentloaded" });
    await openRoots(page);
    await showRoot(page, source);
    await expect(rootAction(page, source, "confirmRoot")).toBeVisible();
    await showRoot(page, target);
    await expect(rootAction(page, target, "revokeRoot")).toBeVisible();
    await expect(toggle).toBeChecked();
    await toggle.click();
    await expect(toggle).not.toBeChecked();
    expect((await json<{ enabled: boolean }>(await request.get(setting))).enabled).toBe(false);
  } finally {
    try {
      await scratch.dispose();
      for (const id of cardIds)
        expect((await request.delete(`/api/v1/cards/${id}`)).ok()).toBe(true);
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
