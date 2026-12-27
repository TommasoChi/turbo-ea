import type { Locator, Page } from "@playwright/test";
import { expect, gotoApp, test } from "./fixtures";

const slug = "nexatech-application-catalogue";
const catalogue = `/api/v1/web-portals/public/${slug}/cards`;

type Card = { id: string; name: string; logo_updated_at: string | null };

function cardWithLogo({ items }: { items: Card[] }) {
  const card = items.find((item) => item.logo_updated_at);
  if (!card) throw new Error("The demo catalogue needs an approved application with a logo");
  return card;
}

// The decorative image is aria-hidden and has an empty alt next to the card name.
// Check the decoded image itself: a visible fallback icon is not a successful load.
async function expectLogo(scope: Page | Locator, path: string) {
  const images = scope.getByAltText("", { exact: true });
  await expect
    .poll(() =>
      images.evaluateAll(
        (nodes, expected) =>
          nodes.some(
            (image) =>
              image instanceof HTMLImageElement &&
              image.complete &&
              image.naturalWidth > 0 &&
              image.checkVisibility() &&
              new URL(image.currentSrc).pathname === expected,
          ),
        path,
      ),
    )
    .toBe(true);
}

test.describe("public application catalogue", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("loads portal logos in the list and detail without requesting private card logos", async ({
    page,
  }) => {
    const privateRequests: string[] = [];
    page.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if (/^\/api\/v1\/cards\/[^/]+\/logo$/.test(path)) privateRequests.push(path);
    });

    const [list] = await Promise.all([
      page.waitForResponse((response) => new URL(response.url()).pathname === catalogue),
      gotoApp(page, `/portal/${slug}`),
    ]);
    expect(list.status()).toBe(200);
    const card = cardWithLogo(await list.json());
    const path = `${catalogue}/${card.id}/logo`;
    const tile = page.getByRole("button").filter({ has: page.getByText(card.name, { exact: true }) });
    await tile.scrollIntoViewIfNeeded();
    await expectLogo(tile, path);
    await tile.click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText(card.name, { exact: true })).toBeVisible();
    await expectLogo(dialog, path);
    expect(privateRequests).toEqual([]);
  });
});

test("signed-in card details still load the internal logo", async ({ page }) => {
  const list = await page.request.get(catalogue);
  expect(list.status()).toBe(200);
  const card = cardWithLogo(await list.json());
  const path = `/api/v1/cards/${card.id}/logo`;
  const [logo] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname === path),
    gotoApp(page, `/cards/${card.id}`),
  ]);
  expect(logo.status()).toBe(200);
  await expectLogo(page, path);
});
