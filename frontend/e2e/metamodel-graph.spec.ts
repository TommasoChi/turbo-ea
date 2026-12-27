/**
 * The metamodel graph (a hand-rolled SVG): the Graph tab draws the relation
 * types as edges, and clicking a type opens its drawer.
 */
import type { Locator, Page } from "@playwright/test";
import { makeDenseMetamodel } from "../src/test/fixtures/denseMetamodel";
import { makeCardType, makeRelationType } from "../src/test/fixtures/metamodel";
import type { CardType, RelationType } from "../src/types";
import { captureProfile } from "./archimate-profile-support";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";

test("the metamodel graph draws the relation types and opens a type on click", async ({ page }) => {
  await gotoApp(page, "/admin/metamodel");
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();
  await expect.poll(() => page.locator("svg g.mm-edge").count()).toBeGreaterThan(0);
  await page
    .locator("svg text", { hasText: /^Application$/ })
    .first()
    .click();
  await expect(page.getByRole("heading", { name: "Application", exact: true })).toBeVisible();
});

async function openGraph(
  page: Page,
  types: CardType[],
  relations: RelationType[],
  settleFonts = false,
) {
  await page.route("**/metamodel/types?include_hidden=true", (route) =>
    route.fulfill({ json: types }),
  );
  await page.route("**/metamodel/relation-types?include_hidden=true", (route) =>
    route.fulfill({ json: relations }),
  );
  await page.setViewportSize({ width: 1600, height: 1000 });
  await gotoApp(page, "/admin/metamodel");
  if (settleFonts) {
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
  }
  await page.getByRole("tab", { name: t("admin:metamodel.tabs.graph") }).click();
}

async function openDenseGraph(page: Page, layerLabel?: string) {
  const { types, categories, edges } = makeDenseMetamodel();
  if (layerLabel) categories[0].translations = { en: layerLabel };
  await page.route("**/api/v1/settings/bootstrap", async (route) => {
    const response = await route.fetch({ maxRedirects: 0 });
    await route.fulfill({
      response,
      json: { ...(await response.json()), card_type_categories: categories },
    });
  });
  await openGraph(page, types, edges, Boolean(layerLabel));
}

for (const mode of ["light", "dark"] as const) {
  test(`a 300-character translated layer fits the left margin in ${mode}`, async ({
    page,
  }, info) => {
    const fullLabel = "Translated product strategy and customer outcomes ".repeat(7).slice(0, 300);
    expect(fullLabel).toHaveLength(300);
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await openDenseGraph(page, fullLabel);
    // SVG title is deliberately queried separately: it must preserve the whole translation.
    const title = page.locator("svg text > title").filter({ hasText: fullLabel });
    await expect(title).toHaveCount(1);
    await expect(title).toHaveText(fullLabel);
    const caption = page.locator("svg text").filter({
      has: page.locator("title").filter({ hasText: fullLabel }),
    });
    for (const viewport of [
      { width: 1600, height: 1000 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await caption.scrollIntoViewIfNeeded();
      await expect(caption).toBeInViewport();
      const geometry = await caption.evaluate((element) => {
        const text = element as SVGTextElement;
        const bounds = text.getBoundingClientRect();
        const layer = text.parentElement!.querySelector("rect")!.getBoundingClientRect();
        const svg = text.ownerSVGElement!.getBoundingClientRect();
        const overlaps = [
          ...text.ownerSVGElement!.querySelectorAll('[role="button"] > rect'),
        ].filter((node) => {
          const box = node.getBoundingClientRect();
          return (
            bounds.left < box.right &&
            bounds.right > box.left &&
            bounds.top < box.bottom &&
            bounds.bottom > box.top
          );
        }).length;
        const visibleText = [...text.childNodes]
          .filter((child) => child.nodeType === Node.TEXT_NODE)
          .map((child) => child.textContent)
          .join("");
        return {
          insideMargin: bounds.left >= svg.left && bounds.right <= layer.left,
          insideLayerHeight: bounds.top >= layer.top && bounds.bottom <= layer.bottom,
          overlaps,
          visibleText,
        };
      });
      expect(geometry.insideMargin, "caption fits before the fixed layer background").toBe(true);
      expect(geometry.insideLayerHeight).toBe(true);
      expect(geometry.overlaps, "caption does not overlap any node").toBe(0);
      expect(geometry.visibleText).toMatch(/…$/);
      expect(fullLabel.startsWith(geometry.visibleText.slice(0, -1))).toBe(true);
      await page.screenshot({
        path: info.outputPath(
          `metamodel-long-layer-${mode}-${viewport.width}x${viewport.height}.png`,
        ),
        animations: "disabled",
      });
    }
  });

  test(`dense metamodel shows custom layers, parallel relations and a self-link in ${mode} mode`, async ({
    page,
  }, testInfo) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await openDenseGraph(page);
    const program = page.getByRole("button", { name: "Program", exact: true });
    await expect(program).toBeVisible();
    await expect(page.getByRole("button", { name: "Archive", exact: true })).toBeVisible();
    for (const label of [
      "Product strategy",
      "Service operations",
      "guides",
      "measures",
      "retries",
    ]) {
      await expect(page.getByText(label, { exact: true })).toBeVisible();
    }
    await captureProfile(page, testInfo, `metamodel-dense-${mode}`, program, {
      reveal: () => program.scrollIntoViewIfNeeded(),
    });
  });
}

// Assert geometry rather than a particular routing track: future routing may
// choose another clear segment, but its label must still belong to that edge.
async function expectRoutedLabel(page: Page, name: string) {
  const label = page.getByLabel(name, { exact: true });
  await expect(label).toBeVisible();
  const geometry = await label.evaluate((node) => {
    const text = node as SVGTextElement;
    const group = text.parentElement!;
    const box = group.querySelector("rect")!.getBoundingClientRect();
    const textBox = text.getBoundingClientRect();
    const edge = group.parentElement!.querySelector("path[marker-end]") as SVGPathElement;
    const matrix = edge.getScreenCTM()!;
    const center = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    let distance = Number.POSITIVE_INFINITY;
    for (let at = 0; at <= edge.getTotalLength(); at += 0.5) {
      const point = edge.getPointAtLength(at).matrixTransform(matrix);
      distance = Math.min(distance, Math.hypot(center.x - point.x, center.y - point.y));
    }
    const overlaps = [...text.ownerSVGElement!.querySelectorAll('[role="button"] > rect')].filter(
      (rect) => {
        const nodeBox = rect.getBoundingClientRect();
        return (
          box.left < nodeBox.right &&
          box.right > nodeBox.left &&
          box.top < nodeBox.bottom &&
          box.bottom > nodeBox.top
        );
      },
    ).length;
    return {
      distance,
      overlaps,
      fits:
        textBox.left >= box.left &&
        textBox.right <= box.right &&
        textBox.top >= box.top &&
        textBox.bottom <= box.bottom,
    };
  });
  expect(geometry.distance).toBeLessThan(2);
  expect(geometry.overlaps).toBe(0);
  expect(geometry.fits).toBe(true);
  return label;
}

// Read actual browser-computed SVG fills, including the translucent label
// plate over the page surface. Never use the product's contrast helper here.
async function expectLabelContrast(label: Locator) {
  const contrast = await label.evaluate((node) => {
    const parse = (value: string) => {
      const context = document.createElement("canvas").getContext("2d")!;
      context.fillStyle = value;
      context.fillRect(0, 0, 1, 1);
      return [...context.getImageData(0, 0, 1, 1).data];
    };
    const blend = (front: number[], back: number[], alpha: number) =>
      front.map((value, i) => value * alpha + back[i] * (1 - alpha));
    const composite = (color: string, background: number[], opacity = 1) => {
      const rgba = parse(color);
      return blend(rgba.slice(0, 3), background, (rgba[3] / 255) * opacity);
    };
    const luminance = (rgb: number[]) =>
      rgb
        .map((value) => {
          const channel = value / 255;
          return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
        })
        .reduce((sum, value, i) => sum + value * [0.2126, 0.7152, 0.0722][i], 0);
    let surface = [255, 255, 255];
    const ancestors: Element[] = [];
    for (let ancestor = node.parentElement; ancestor; ancestor = ancestor.parentElement)
      ancestors.unshift(ancestor);
    for (const ancestor of ancestors) {
      surface = composite(getComputedStyle(ancestor).backgroundColor, surface);
    }
    const rect = node.parentElement!.querySelector("rect")!;
    const plate = getComputedStyle(rect);
    const background = composite(plate.fill, surface, Number(plate.fillOpacity));
    const text = getComputedStyle(node);
    const foreground = composite(text.fill, background, Number(text.fillOpacity));
    const light = Math.max(luminance(foreground), luminance(background));
    const dark = Math.min(luminance(foreground), luminance(background));
    return (light + 0.05) / (dark + 0.05);
  });
  expect(contrast, "rendered relation text meets WCAG AA in this state").toBeGreaterThanOrEqual(
    4.5,
  );
}

for (const mode of ["light", "dark"] as const) {
  test(`a relation crossing two gaps stays on its routed edge and clear of nodes in ${mode}`, async ({
    page,
  }, info) => {
    const types = [
      makeCardType({ key: "Objective", category: "Strategy & Transformation", icon: "flag" }),
      makeCardType({ key: "Capability", category: "Business Architecture", icon: "account_tree" }),
      makeCardType({ key: "Application", category: "Application & Data" }),
    ];
    const relation = makeRelationType({
      key: "requires",
      label: "requires",
      source_type_key: "Objective",
      target_type_key: "Application",
    });
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await openGraph(page, types, [relation]);
    const label = await expectRoutedLabel(page, relation.label);
    await expectLabelContrast(label);
    await captureProfile(page, info, `metamodel-two-gaps-${mode}`, label, {
      reveal: () => label.scrollIntoViewIfNeeded(),
    });
  });

  test(`dense long labels retain accessible names, both highlights and one keyboard drawer in ${mode}`, async ({
    page,
  }, info) => {
    await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
    await openDenseGraph(page);
    const nodeName = "Long-term customer outcome";
    const node = page.getByRole("button", { name: nodeName, exact: true });
    await expect(node).toHaveAccessibleName(nodeName);
    const label = await expectRoutedLabel(page, "sets priorities for");
    await expectLabelContrast(label);
    await captureProfile(page, info, `metamodel-long-label-default-${mode}`, label, {
      reveal: () => label.scrollIntoViewIfNeeded(),
    });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await node.hover();
    await expect
      .poll(() => label.evaluate((element) => getComputedStyle(element).fontWeight))
      .toBe("600");
    await expectLabelContrast(label);
    // Capture each viewport while the intended hover is actually active.
    for (const viewport of [
      { width: 1600, height: 1000 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await node.scrollIntoViewIfNeeded();
      await node.hover();
      await expect
        .poll(() => label.evaluate((element) => getComputedStyle(element).fontWeight))
        .toBe("600");
      await expectLabelContrast(label);
      await page.screenshot({
        path: info.outputPath(
          `metamodel-node-highlight-${mode}-${viewport.width}x${viewport.height}.png`,
        ),
        animations: "disabled",
      });
      await label.scrollIntoViewIfNeeded();
      await label.hover();
      await expect(label).toBeInViewport();
      await expect
        .poll(() => label.evaluate((element) => getComputedStyle(element).fontWeight))
        .toBe("600");
      await expectLabelContrast(label);
      await page.screenshot({
        path: info.outputPath(
          `metamodel-edge-highlight-${mode}-${viewport.width}x${viewport.height}.png`,
        ),
        animations: "disabled",
      });
      await expectRoutedLabel(page, "sets priorities for");
    }
    const captionFits = await node.evaluate((element) => {
      const plate = element.querySelector("rect")!.getBoundingClientRect();
      const caption = [...element.querySelectorAll("text")].at(-1)!.getBoundingClientRect();
      return (
        caption.left >= plate.left &&
        caption.right <= plate.right &&
        caption.top >= plate.top &&
        caption.bottom <= plate.bottom
      );
    });
    expect(captionFits, "the translated node caption stays inside its plate").toBe(true);
    for (const [viewport, key] of [
      [{ width: 1600, height: 1000 }, "Enter"],
      [{ width: 390, height: 844 }, "Space"],
    ] as const) {
      await page.setViewportSize(viewport);
      for (let tabs = 0; tabs < 80; tabs += 1) {
        await page.keyboard.press("Tab");
        if (await node.evaluate((element) => element === document.activeElement)) break;
      }
      await expect(node).toBeFocused();
      await expect(node).toBeInViewport();
      await page.screenshot({
        path: info.outputPath(
          `metamodel-keyboard-focus-${mode}-${viewport.width}x${viewport.height}.png`,
        ),
        animations: "disabled",
      });
      await page.keyboard.press(key);
      await expect(page.getByRole("heading", { name: nodeName, exact: true })).toBeVisible();
      await expect(page.getByRole("dialog")).toHaveCount(1);
      await page.screenshot({
        path: info.outputPath(
          `metamodel-keyboard-drawer-${mode}-${viewport.width}x${viewport.height}.png`,
        ),
        animations: "disabled",
      });
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
    }
  });
}
