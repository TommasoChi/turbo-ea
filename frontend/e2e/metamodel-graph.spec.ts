/**
 * The metamodel graph (a hand-rolled SVG): the Graph tab draws the relation
 * types as edges, and clicking a type opens its drawer.
 */
import { makeCardType, makeRelationType } from "../src/test/fixtures/metamodel";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test("the metamodel graph draws the relation types and opens a type on click", async ({ page }) => {
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();
  await expect.poll(() => page.locator("svg g.mm-edge").count()).toBeGreaterThan(0);
  await page.locator("svg text", { hasText: /^Application$/ }).first().click();
  await expect(page.getByRole("heading", { name: "Application", exact: true })).toBeVisible();
});

test("a relation crossing two gaps is labelled halfway along the second horizontal track", async ({ page }, testInfo) => {
  // The aligned ports force a detour around Capability. With just one edge,
  // both horizontal tracks span its full width and no other label can displace it.
  const types = [
    makeCardType({ key: "Objective", category: "Strategy & Transformation", icon: "flag" }),
    makeCardType({ key: "Capability", category: "Business Architecture", icon: "account_tree" }),
    makeCardType({ key: "Application", category: "Application & Data" }),
  ];
  const relation = makeRelationType({
    key: "requires", label: "requires", source_type_key: "Objective", target_type_key: "Application",
  });
  await page.route("**/metamodel/types?include_hidden=true", route => route.fulfill({ json: types }));
  await page.route("**/metamodel/relation-types?include_hidden=true", route => route.fulfill({ json: [relation] }));
  await page.setViewportSize({ width: 1600, height: 1000 });
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();

  const label = page.getByText(relation.label, { exact: true });
  await expect(label).toBeVisible();
  const edge = await label.evaluate((node) => {
    const svg = (node as SVGTextElement).ownerSVGElement!;
    const { x, width, bottom } = svg.querySelector("path[marker-end]")!.getBoundingClientRect();
    return { x, width, bottom };
  });
  const text = (await label.boundingBox())!;
  const middle = (await page.getByRole("button", { name: "Capability", exact: true }).boundingBox())!;
  expect(edge.width).toBeGreaterThan(text.width);
  expect(Math.abs(text.x + text.width / 2 - (edge.x + edge.width / 2))).toBeLessThan(1);
  // Allow for the font baseline when comparing the text to the centre of the gap.
  const trackY = (middle.y + middle.height + edge.bottom) / 2;
  expect(Math.abs(text.y + text.height / 2 - trackY)).toBeLessThan(3);
  await page.screenshot({ path: testInfo.outputPath("metamodel-two-gaps-desktop.png") });

  await page.setViewportSize({ width: 390, height: 844 });
  await label.scrollIntoViewIfNeeded();
  await expect(label).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("metamodel-two-gaps-mobile.png") });
});
