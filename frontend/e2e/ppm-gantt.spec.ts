/**
 * The PPM Gantt (gantt-task-react): the demo initiative's timeline renders its
 * bars and both milestones.
 */
import type { Locator, Page } from "@playwright/test";
import { iconButtonName } from "./archimate-profile-support";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { apiBase, json, requireDisposableStack, Scratch } from "./ppm-support";

test("the initiative Gantt renders bars and milestones", async ({ page, demo }) => {
  await gotoApp(page, `/ppm/${demo.migrationId}?tab=gantt`);
  await expect(page.getByTestId("gantt-main")).toBeVisible();
  await expect.poll(() => page.locator('[data-testid^="task-bar-"]').count()).toBeGreaterThan(0);
  await expect(page.getByTestId("task-milestone-Go/No-Go Decision")).toBeVisible();
  await expect(page.getByTestId("task-milestone-Go-Live")).toBeVisible();
});

// Adapted from upstream 44ad51e20 with synthetic reference fixtures.
const referenceUrl = "https://tracker.example.invalid/PROJ-123";

async function checkLink(page: Page, link: Locator) {
  await expect(link).toHaveAttribute("href", referenceUrl);
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer");
  let writes = 0;
  page.on("request", (request) => {
    if (request.url().includes("/api/v1/ppm/") && request.method() !== "GET") writes++;
  });
  for (const activation of ["mouse", "keyboard"] as const) {
    const popupPromise = page.context().waitForEvent("page");
    if (activation === "mouse") {
      await link.click();
    } else {
      await link.focus();
      await expect(link).toBeFocused();
      await link.press("Enter");
    }
    const popup = await popupPromise;
    try {
      await expect(popup).toHaveURL(referenceUrl);
      await expect(popup.getByRole("heading", { name: "Synthetic tracker", exact: true })).toBeVisible();
      await expect(page.getByRole("dialog")).toHaveCount(0);
      await expect(link).toHaveCount(1);
    } finally {
      await popup.close();
    }
  }
  const box = await link.boundingBox();
  expect(box).not.toBeNull();
  if (box) {
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 20, box.y + box.height + 20, { steps: 5 });
    await expect(link).toHaveCount(1);
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.mouse.up();
  }
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await link.focus();
  await expect(link).toBeFocused();
  // Space must not reach dnd-kit's keyboard sensor on the surrounding card.
  await link.press("Space");
  await expect(link).toHaveCount(1); // No DragOverlay clone after Space.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(link).toHaveCount(1); // No DragOverlay clone.
  expect(writes).toBe(0);
}

for (const kind of ["wbs", "tasks"] as const) {
  test(`${kind}: validate, create, rename, retain and remove an external reference`, async ({ page, request }, testInfo) => {
    requireDisposableStack();
    const scratch = new Scratch(request);
    try {
      const initiative = await scratch.initiative(`reference ${kind}`);
      await page.setViewportSize({ width: 1600, height: 1000 });
      await gotoApp(page, `/ppm/${initiative.id}?tab=gantt`);
      const createKey = kind === "wbs" ? "addWbs" : "createTask";
      await page.getByRole("button", { name: iconButtonName(t(`ppm:${createKey}`), kind === "wbs" ? "add" : "add_task") }).click();
      const dialog = page.getByRole("dialog");
      const title = dialog.getByRole("textbox", { name: t(`ppm:${kind === "wbs" ? "wbsTitle" : "taskTitle"}`) });
      const url = dialog.getByLabel(t("ppm:externalRefUrl"), { exact: true });
      const label = dialog.getByLabel(t("ppm:externalRefName"), { exact: true });
      const submit = dialog.getByRole("button", { name: t(`ppm:${createKey}`), exact: true });
      await title.fill("Reference item");
      await label.fill("PROJ-123");
      await expect(dialog.getByText(t("ppm:externalRefNameNeedsUrl"), { exact: true })).toBeVisible();
      await expect(submit).toBeDisabled();
      await url.fill("javascript:alert(1)");
      await expect(dialog.getByText(t("ppm:externalRefUrlInvalid"), { exact: true })).toBeVisible();
      await expect(submit).toBeDisabled();
      await page.screenshot({ path: testInfo.outputPath(`${kind}-reference-validation-desktop.png`) });
      await url.fill(referenceUrl);
      await expect(dialog.getByRole("link", { name: t("ppm:externalRefOpenInNewTab") })).toBeVisible();
      await dialog.getByLabel(t(`ppm:${kind === "wbs" ? "wbsStartDate" : "taskStartDate"}`), { exact: true }).fill("2026-04-01");
      await dialog.getByLabel(t(`ppm:${kind === "wbs" ? "wbsEndDate" : "taskDueDate"}`), { exact: true }).fill("2026-04-30");
      await label.focus(); // Commit the date field on blur.
      await expect(submit).toBeEnabled();
      await submit.click();
      await expect(dialog).toHaveCount(0);
      await page.reload();
      const link = page.getByRole("link", { name: "PROJ-123", exact: true });
      await expect(link).toHaveAttribute("href", referenceUrl);
      await page.screenshot({ path: testInfo.outputPath(`${kind}-reference-created-desktop.png`) });
      await page.getByRole("button", { name: "Reference item", exact: true }).click();
      await expect(url).toHaveValue(referenceUrl);
      await expect(label).toHaveValue("PROJ-123");
      await label.fill("PROJ-456");
      await dialog.getByRole("button", { name: t("common:actions.save"), exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await page.reload();
      await expect(page.getByRole("link", { name: "PROJ-456", exact: true })).toBeVisible();
      await page.getByRole("button", { name: "Reference item", exact: true }).click();
      await title.fill("Renamed reference item");
      await dialog.getByRole("button", { name: t("common:actions.save"), exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await page.reload();
      await expect(page.getByRole("link", { name: "PROJ-456", exact: true })).toHaveAttribute("href", referenceUrl);
      await page.getByRole("button", { name: "Renamed reference item", exact: true }).click();
      await url.clear();
      await expect(label).toHaveValue("");
      await label.fill("Orphan reference name");
      await expect(dialog.getByText(t("ppm:externalRefNameNeedsUrl"), { exact: true })).toBeVisible();
      await expect(dialog.getByRole("button", { name: t("common:actions.save"), exact: true })).toBeDisabled();
      await label.clear();
      await dialog.getByRole("button", { name: t("common:actions.save"), exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await page.reload();
      await expect(page.getByRole("button", { name: "Renamed reference item", exact: true })).toBeVisible();
      await expect(page.getByTestId("external-ref-link")).toHaveCount(0);
      const saved = await json<{ external_url: string | null; external_ref: string | null }[]>(await request.get(`${apiBase(initiative.id)}/${kind}`));
      expect(saved).toHaveLength(1);
      expect(saved[0]).toMatchObject({ external_url: null, external_ref: null });
    } finally {
      await scratch.dispose();
    }
  });
}

for (const surface of ["gantt", "tasks"] as const) {
  for (const labelled of [true, false]) {
    test(`${surface}: ${labelled ? "named" : "icon-only"} reference supports mouse and keyboard without editing or dragging`, async ({ page, request }, testInfo) => {
      requireDisposableStack();
      const scratch = new Scratch(request);
      try {
        const initiative = await scratch.initiative("reference activation");
        const kind = surface === "gantt" ? "wbs" : "tasks";
        await json(await request.post(`${apiBase(initiative.id)}/${kind}`, { data: {
          title: "Linked item", start_date: "2026-04-01",
          ...(kind === "wbs" ? { end_date: "2026-04-30" } : { due_date: "2026-04-30" }),
          external_url: referenceUrl, external_ref: labelled ? "PROJ-123" : null,
        } }));
        await page.setViewportSize({ width: 1600, height: 1000 });
        await gotoApp(page, `/ppm/${initiative.id}?tab=${surface}`);
        if (surface === "gantt") {
          await expect(page.getByRole("button", { name: t("ppm:ganttReference"), exact: true })).toBeVisible();
        }
        // Context routing catches a new tab's initial request before any network call.
        await page.context().route("https://tracker.example.invalid/**", (route) => route.fulfill({
          status: 200,
          contentType: "text/html",
          body: "<!doctype html><meta http-equiv='Content-Security-Policy' content=\"default-src 'none'\"><h1>Synthetic tracker</h1>",
        }));
        const link = page.getByRole("link", { name: labelled ? "PROJ-123" : t("ppm:externalRefOpen", { url: referenceUrl }), exact: true });
        await expect(link).toBeVisible();
        await checkLink(page, link);
        await page.screenshot({ path: testInfo.outputPath(`${surface}-reference-${labelled ? "named" : "icon"}-desktop.png`) });
        await page.reload();
        await expect(link).toHaveAttribute("href", referenceUrl);
      } finally {
        await scratch.dispose();
      }
    });
  }
}

test("mobile Gantt omits the Reference column", async ({ page, demo }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await gotoApp(page, `/ppm/${demo.migrationId}?tab=gantt`);
  await expect(page.getByTestId("gantt-main")).toBeVisible();
  await expect(page.getByRole("button", { name: t("ppm:ganttReference"), exact: true })).toHaveCount(0);
  await expect(page.getByTestId("external-ref-link")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("gantt-reference-omitted-mobile.png") });
});
