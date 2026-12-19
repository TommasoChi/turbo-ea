import { readFileSync } from "node:fs";
import path from "node:path";
import type { Locator, Page, TestInfo } from "@playwright/test";
import { expect } from "./fixtures";
import { t } from "./i18n";

/** Successful AS-BUILT evidence in the host-mounted test-results output; stack teardown retains it. */
export async function captureProfile(page: Page, info: TestInfo, state: string, landmark: Locator, options: { reveal?: () => Promise<void> } = {}) {
  const original = page.viewportSize();
  for (const [label, viewport] of [["desktop", { width: 1600, height: 1000 }], ["mobile", { width: 390, height: 844 }]] as const) {
    await page.setViewportSize(viewport);
    await expect(landmark).toBeVisible();
    if (options.reveal) {
      await options.reveal();
      await landmark.scrollIntoViewIfNeeded();
      await expect(landmark).toBeInViewport();
    }
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    const filename = `${state}-${label}-${viewport.width}x${viewport.height}.png`;
    const output = info.outputPath(filename);
    await page.screenshot({ path: output, animations: "disabled" });
    await info.attach(filename, { path: output, contentType: "image/png" });
  }
  if (original) await page.setViewportSize(original);
}

export function watchVersion4(page: Page) {
  const requests: string[] = [];
  page.on("request", (request) => {
    if (!request.url().includes("/api/v1/")) return;
    const query = new URL(request.url()).searchParams.getAll("archimate_version");
    if (query.includes("4.0") || /"archimate_version"\s*:\s*"4\.0"/.test(request.postData() ?? "")) requests.push(request.url());
  });
  return requests;
}

export async function blockedCreator(form: Locator) {
  const versions = form.getByRole("group", { name: t("archimate:version.label"), exact: true });
  await expect(versions.getByRole("button", { name: "3.2", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(versions.getByRole("button", { name: "4.0", exact: true })).toBeDisabled();
  await expect(form.getByText(t("archimate:version.createUnavailable"), { exact: true })).toBeVisible();
}

export async function storedProfile(page: Page) {
  const label = page.getByText(t("archimate:version.readOnly", { version: "3.2" }), { exact: true });
  await expect(label).toBeVisible();
  await expect(page.getByRole("group", { name: t("archimate:version.label"), exact: true })).toHaveCount(0);
  return label;
}

/** Read the real translated labels; missing keys fail rather than falling back to English. */
export function profileLocale(locale: "de" | "ar", namespace: "admin" | "archimate") {
  const dictionary = JSON.parse(readFileSync(path.resolve("src/i18n/locales", locale, `${namespace}.json`), "utf8")) as Record<string, unknown>;
  return (key: string) => {
    const value = dictionary[key] ?? key.split(".").reduce<unknown>((node, part) => node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined, dictionary);
    expect(typeof value, `${locale}:${namespace}:${key} is translated`).toBe("string");
    return value as string;
  };
}

// MaterialSymbol glyph text participates in names on existing buttons without aria-label.
export const profileName = (name: string) => new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$");

/** Match the translated label with only its known MaterialSymbol prefix, when exposed. */
export function iconButtonName(label: string, icon: string) {
  const escape = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`^(?:${escape(icon)}\\s*)?${escape(label)}$`);
}
