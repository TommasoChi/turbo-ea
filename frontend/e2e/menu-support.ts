import type { Page } from "@playwright/test";
import { expect } from "./fixtures";

/** Clicks an item of the open MUI menu once its Grow transition has ended: mid-grow the items are shrunken and a click lands on the wrong one or none. */
export async function clickMenuItem(page: Page, name: string | RegExp) {
  await expect(page.getByRole("menu").locator("..")).toHaveCSS("transform", "none");
  await page.getByRole("menuitem", { name }).click();
}
