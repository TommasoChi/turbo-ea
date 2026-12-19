import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { iconButtonName } from "./archimate-profile-support";
import { ADMIN, BASE_URL, STORAGE_STATE, expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { Scratch, installChartTextProbe, chartTexts, json, requireDisposableStack } from "./ppm-support";

type Widget = {
  id: string;
  type: string;
  title: string;
  config: Record<string, unknown>;
  layout: { x: number; y: number; w: number; h: number };
  map_unavailable?: boolean;
};
type Dashboard = { id: string; key: string; name: string; widgets: Widget[] };
type Places = {
  places: { name: string; count: number; value: number; cards: { id: string; name: string }[] }[];
  total: number;
  unplaced: { count: number; samples: string[] };
  no_location: number;
};
type Circle = { x: number; y: number };
const NEW_KINDS = ["radar", "stacked_bar", "area", "bubble", "calendar", "map"];
const OLD_KINDS = ["bar", "column", "line", "pie", "donut", "gauge", "heatmap", "treemap", "sankey", "stacked_column"];
let api: APIRequestContext;
let scratch: Scratch;
let typeKey: string;
let rootName: string;
let leafName: string;
let leafId: string;
let rootId: string;
let roleKey: string;
let roleId: string;
const dashboards: string[] = [];

function widget(kind: string, index = 0, patch: Record<string, unknown> = {}): Widget {
  const query = { card_type: typeKey, group_by: "subtype" };
  let config: Record<string, unknown> = { chart: kind, query, drill: kind !== "radar" };
  if (["stacked_bar", "stacked_column", "heatmap"].includes(kind)) {
    config.query = { ...query, group_by_2: "approval_status" };
  }
  if (kind === "bubble") config = {
    chart: kind, query: { card_type: typeKey, group_by: "card", metric: "sum", metric_field: "x" },
    y_field: "y", size_field: "headCount", drill: true,
  };
  if (kind === "calendar") config = { chart: kind, query: { card_type: typeKey }, drill: false };
  if (kind === "map") config = {
    chart: kind, query: { card_type: typeKey, group_by: "card" },
    location_field: "location", size_field: "headCount", beneath: rootName, drill: true,
  };
  return {
    id: `w_${randomUUID().replaceAll("-", "").slice(0, 12)}`, type: "chart", title: `Sync ${kind}`,
    config: { ...config, ...patch },
    layout: { x: (index % 2) * 6, y: Math.floor(index / 2) * 6, w: 6, h: 6 },
  };
}

async function createDashboard(widgets: Widget[]): Promise<Dashboard> {
  const dashboard = await json<Dashboard>(await api.post("/api/v1/dashboards", {
    data: { name: `E2E charts ${randomUUID().slice(0, 8)}`, widgets },
  }));
  dashboards.push(dashboard.id);
  return dashboard;
}

async function readDashboard(id: string, request = api): Promise<Dashboard> {
  const rows = await json<Dashboard[]>(await request.get("/api/v1/dashboards"));
  const found = rows.find((row) => row.id === id);
  expect(found, "the synthetic dashboard should remain accessible").toBeDefined();
  return found!;
}

async function open(page: Page, dashboard: Dashboard) {
  await gotoApp(page, `/?tab=${dashboard.key}`);
  await expect(page.getByRole("tab", { name: dashboard.name })).toHaveAttribute("aria-selected", "true");
}

function chart(page: Page, title: string): Locator {
  return page.getByRole("img", { name: title, exact: true });
}

async function rendered(page: Page, title: string) {
  const image = chart(page, title);
  await image.scrollIntoViewIfNeeded();
  await expect(image).toBeVisible();
  await expect.poll(() => image.evaluate((element) => element.querySelectorAll("canvas").length)).toBeGreaterThan(0);
  return image;
}

// Like installChartTextProbe, observe canvas drawing without exposing an app test API.
// Real pointer events still exercise ECharts hit testing and the app's navigation.
async function installCircleProbe(page: Page) {
  await page.addInitScript(() => {
    const drawn: Record<string, { x: number; y: number }[]> = {};
    (window as unknown as { __syncCircles: typeof drawn }).__syncCircles = drawn;
    const original = CanvasRenderingContext2D.prototype.arc;
    CanvasRenderingContext2D.prototype.arc = function (x, y, radius, start, end, counterclockwise) {
      const host = this.canvas.closest('[role="img"]');
      const title = host?.getAttribute("aria-label");
      const matrix = this.getTransform();
      const scale = this.canvas.width / this.canvas.getBoundingClientRect().width || 1;
      const radiusX = radius * Math.hypot(matrix.a, matrix.b) / scale;
      const radiusY = radius * Math.hypot(matrix.c, matrix.d) / scale;
      if (title && Math.min(radiusX, radiusY) >= 2 && Math.max(radiusX, radiusY) <= 40) {
        const point = matrix.transformPoint(new DOMPoint(x, y));
        const circles = (drawn[title] ??= []);
        circles.push({ x: point.x / scale, y: point.y / scale });
        if (circles.length > 200) circles.splice(0, circles.length - 200);
      }
      return original.call(this, x, y, radius, start, end, counterclockwise);
    };
  });
}

async function circles(page: Page, title: string): Promise<Circle[]> {
  return page.evaluate((name) => {
    const hits = (window as unknown as { __syncCircles?: Record<string, Circle[]> }).__syncCircles?.[name] ?? [];
    return [...new Map(hits.map((hit) => [`${Math.round(hit.x)},${Math.round(hit.y)}`, hit])).values()].reverse();
  }, title);
}

async function hoverCardDot(page: Page, title: string, name: string, mapTooltip = false): Promise<Circle> {
  const image = await rendered(page, title);
  await expect.poll(async () => (await circles(page, title)).length).toBeGreaterThan(0);
  const tooltip = image.getByText(mapTooltip ? `• ${name}` : name, { exact: !mapTooltip });
  for (const point of await circles(page, title)) {
    // A previous marker tooltip must disappear before this hit can qualify.
    await page.mouse.move(0, 0);
    await expect(tooltip).toBeHidden();
    await image.hover({ position: point });
    try {
      await expect(tooltip).toBeVisible({ timeout: 1_000 });
      return point;
    } catch { /* Another real dot: inspect its tooltip before selecting the next one. */ }
  }
  throw new Error(`No rendered dot exposes the permitted card ${name}`);
}

test.beforeAll(async ({ playwright }) => {
  requireDisposableStack();
  api = await playwright.request.newContext({ baseURL: BASE_URL, storageState: STORAGE_STATE });
  scratch = new Scratch(api);
  const suffix = randomUUID().replaceAll("-", "").slice(0, 10);
  typeKey = `E2eChart${suffix}`;
  roleKey = `charts_${suffix}`;
  const role = await json<{ id: string }>(await api.post("/api/v1/roles", { data: {
    key: roleKey, label: roleKey,
    permissions: { "admin.dashboards": true, "reports.ea_dashboard": true, "inventory.view": true },
  } }));
  roleId = role.id;
  await json(await api.post("/api/v1/metamodel/types", { data: {
    key: typeKey, label: typeKey,
    subtypes: ["a", "b", "c"].map((key) => ({ key, label: `Axis ${key}` })),
    fields_schema: [{ section: "Synthetic chart data", fields: [
      { key: "location", label: "Synthetic location", type: "text" },
      { key: "headCount", label: "Synthetic headcount", type: "number" },
      { key: "x", label: "Synthetic X", type: "number" },
      { key: "y", label: "Synthetic Y", type: "number" },
    ] }],
  } }));
  rootName = `E2E map root ${suffix}`;
  const root = await scratch.card(typeKey, rootName, { subtype: "a", attributes: { location: "Rome, Italy", headCount: 100 } });
  rootId = root;
  await scratch.card(typeKey, `E2E Paris ${suffix}`, { parent_id: root, subtype: "a", attributes: { location: "Paris, France", headCount: 60, x: 0, y: 10 } });
  leafName = `E2E Tokyo ${suffix}`;
  leafId = await scratch.card(typeKey, leafName, { parent_id: root, subtype: "b", attributes: { location: "Tokyo, Japan", headCount: 40, x: 10, y: 30 } });
  await scratch.card(typeKey, `E2E Paris zero ${suffix}`, { parent_id: root, subtype: "c", attributes: { location: "Paris, France", headCount: 0, x: 20, y: 50 } });
});

test.afterAll(async () => {
  try {
    for (const id of dashboards) expect((await api.delete(`/api/v1/dashboards/${id}`)).ok()).toBe(true);
    dashboards.length = 0;
    await scratch?.dispose();
    if (typeKey) expect((await api.delete(`/api/v1/metamodel/types/${typeKey}`)).ok()).toBe(true);
    if (roleId) expect((await api.post(`/api/v1/roles/${roleKey}/archive`)).ok()).toBe(true);
  } finally { await api?.dispose(); }
});

test.use({ timezoneId: "Pacific/Honolulu" });
test.beforeEach(() => requireDisposableStack());

// Existing real-renderer coverage is retained in ppm-overview (risk centre total),
// ppm-build-cost (legend selection) and cost-report (context menus), run during T30.
for (const mode of ["light", "dark"] as const) {
  for (const viewport of [{ width: 1600, height: 1000 }, { width: 390, height: 844 }]) {
    test(`six new charts reopen in ${mode} at ${viewport.width}`, async ({ page }, info) => {
      test.setTimeout(120_000);
      await page.setViewportSize(viewport);
      await page.addInitScript((theme) => localStorage.setItem("turboea-theme-mode", theme), mode);
      const dashboard = await createDashboard(NEW_KINDS.map((kind, index) => widget(kind, index)));
      const before = (await readDashboard(dashboard.id)).widgets;
      await open(page, dashboard);
      for (const item of before) {
        const image = await rendered(page, item.title);
        await expect(image).toBeInViewport();
        const bounds = await image.boundingBox();
        expect(bounds!.width).toBeGreaterThan(100);
        expect(bounds!.x).toBeGreaterThanOrEqual(0);
        expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width);
        await page.screenshot({ path: info.outputPath(`${item.config.chart}-${mode}-${viewport.width}.png`) });
      }
      await page.reload({ waitUntil: "domcontentloaded" });
      await rendered(page, "Sync radar");
      expect((await readDashboard(dashboard.id)).widgets).toEqual(before);
    });
  }
}

test("editor adds, edits and reopens charts while every legacy configuration stays intact", async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1600, height: 1000 });
  const landscapeBefore = await json<Dashboard[]>(await api.get("/api/v1/dashboards"));
  const relations = await json<{ key: string }[]>(await api.get("/api/v1/metamodel/relation-types"));
  expect(relations.length).toBeGreaterThan(0);
  const legacy = OLD_KINDS.map((kind, index) => widget(kind, index,
    kind === "sankey" ? { query: { relation_type: relations[0].key } } : {}));
  const dashboard = await createDashboard([...legacy, ...NEW_KINDS.map((kind, index) => widget(kind, index + legacy.length))]);
  const before = (await readDashboard(dashboard.id)).widgets;
  await open(page, dashboard);
  await page.getByRole("button", { name: iconButtonName(t("dashboard.customize.customize"), "dashboard_customize") }).click();
  // Configure buttons are ordered exactly as the persisted widgets; titles are synthetic.
  for (const item of before.filter((entry) => NEW_KINDS.includes(String(entry.config.chart)))) {
    const index = before.findIndex((entry) => entry.id === item.id);
    await page.getByRole("button", { name: t("dashboard.widgets.configure"), exact: true }).nth(index).click();
    const dialog = page.getByRole("dialog", { name: t("dashboard.config.editTitle"), exact: true });
    await dialog.getByRole("textbox", { name: t("dashboard.config.title"), exact: true }).fill(`${item.title} edited`);
    if (item.config.chart === "map") {
      await expect(dialog.getByRole("combobox", { name: `${t("dashboard.config.locationField")} Synthetic location`, exact: true })).toHaveText("Synthetic location");
      await expect(dialog.getByText(rootName, { exact: true })).toBeVisible();
      await dialog.getByTitle(t("dashboard.config.beneathClear"), { exact: true }).press("Delete");
      const branchesLoaded = page.waitForResponse((response) => {
        const url = new URL(response.url());
        return url.pathname === "/api/v1/dashboards/places/branches" && url.searchParams.get("search") === rootName && response.ok();
      });
      await dialog.getByRole("combobox", { name: t("dashboard.config.beneath"), exact: true }).fill(rootName);
      const branches = await (await branchesLoaded).json() as { id: string; name: string; type: string; path: string }[];
      expect(branches.find((branch) => branch.id === rootId)).toMatchObject({ name: rootName, type: typeKey, path: rootName });
      await page.getByRole("option").filter({ has: page.getByText(rootName, { exact: true }) }).click();
      await expect(dialog.getByText(rootName, { exact: true })).toBeVisible();
    }
    await dialog.getByRole("button", { name: t("actions.apply"), exact: true }).click();
  }
  await page.getByRole("button", { name: iconButtonName(t("dashboard.customize.addWidget"), "add") }).click();
  await page.getByText(t("dashboard.customize.customChart"), { exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox", { name: t("dashboard.config.title"), exact: true }).fill("E2E added radar");
  const kind = dialog.getByRole("combobox", { name: `${t("dashboard.config.chartKind")} ${t("dashboard.query.chart.bar")}`, exact: true });
  await expect(kind).toHaveText(t("dashboard.query.chart.bar"));
  await kind.click();
  await page.getByRole("option", { name: t("dashboard.query.chart.radar"), exact: true }).click();
  await dialog.getByRole("button", { name: t("actions.add"), exact: true }).click();
  const saved = page.waitForResponse((response) => response.request().method() === "PATCH" && new URL(response.url()).pathname === `/api/v1/dashboards/${dashboard.id}`);
  await page.getByRole("button", { name: t("actions.save"), exact: true }).click();
  expect((await saved).ok()).toBe(true);
  await page.reload({ waitUntil: "domcontentloaded" });
  await rendered(page, "E2E added radar");
  const after = await readDashboard(dashboard.id);
  expect(after.widgets.slice(0, legacy.length)).toEqual(before.slice(0, legacy.length));
  for (const item of before.slice(legacy.length)) {
    expect(after.widgets.find((entry) => entry.id === item.id)).toEqual({ ...item, title: `${item.title} edited` });
  }
  for (const existing of landscapeBefore) expect((await readDashboard(existing.id)).widgets).toEqual(existing.widgets);
  await page.screenshot({ path: info.outputPath("editor-saved-new-radar.png") });
});

test("radar fallback bars never drill and the horizontal stacks retain their axes", async ({ page }, info) => {
  await installChartTextProbe(page);
  const one = widget("radar", 0, { query: { card_type: typeKey, subtype: "b", group_by: "subtype" } });
  one.title = "One radar axis";
  const two = widget("radar", 1, { query: { card_type: typeKey, group_by: "approval_status", group_by_2: "subtype" } });
  two.title = "Stacked radar fallback";
  const dashboard = await createDashboard([one, two, widget("stacked_bar", 2)]);
  await open(page, dashboard);
  for (const item of [one, two]) {
    const image = await rendered(page, item.title);
    await expect.poll(async () => (await chartTexts(page, item.title)).length).toBeGreaterThan(0);
    await image.click({ position: { x: 140, y: 100 } });
    await expect(page).toHaveURL(new RegExp(`tab=${dashboard.key}`));
  }
  await rendered(page, "Sync stacked_bar");
  await expect.poll(async () => (await chartTexts(page, "Sync stacked_bar")).map((hit) => hit.text)).toContain("Axis b");
  await page.screenshot({ path: info.outputPath("radar-fallbacks-and-stacks.png"), fullPage: true });
});

test("bubble keeps zero measures and a real point opens its card", async ({ page }, info) => {
  await installCircleProbe(page);
  const dashboard = await createDashboard([widget("bubble")]);
  const received = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/dashboards/points" && response.ok());
  await open(page, dashboard);
  const data = await (await received).json() as { points: { card: string; x: number; size: number | null }[] };
  expect(data.points).toHaveLength(3);
  expect(data.points.some((point) => point.x === 0)).toBe(true);
  expect(data.points.some((point) => point.size === 0)).toBe(true);
  const point = await hoverCardDot(page, "Sync bubble", leafName);
  await page.screenshot({ path: info.outputPath("bubble-permitted-card-tooltip.png") });
  await chart(page, "Sync bubble").click({ position: point });
  await expect(page).toHaveURL(new RegExp(`/cards/${leafId}`));
  await expect(page.getByRole("heading", { name: leafName, exact: true })).toBeVisible();
});

test("calendar counts repeated real changes once per UTC day without drill-through", async ({ page }, info) => {
  await json(await api.patch(`/api/v1/cards/${leafId}`, { data: { description: "Synthetic first calendar change" } }));
  await json(await api.patch(`/api/v1/cards/${leafId}`, { data: { description: "Synthetic second calendar change" } }));
  const dashboard = await createDashboard([widget("calendar")]);
  const received = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/dashboards/calendar" && response.ok());
  await open(page, dashboard);
  const response = await received;
  // This API groups event dates in UTC, independently of the browser timezone.
  const serverTimestamp = new Date(response.headers().date).toISOString();
  const serverDay = serverTimestamp.slice(0, 10);
  const data = await response.json() as { rows: { key: string; value: number }[]; total: number; days: number };
  expect(data.days).toBe(92);
  expect(data.rows).toHaveLength(92);
  const cards = await json<{ items: { id: string; created_at: string }[] }>(await api.get(`/api/v1/cards?type=${typeKey}&page_size=100`));
  const expected = new Map<string, Set<string>>();
  for (const card of cards.items) {
    const day = card.created_at.slice(0, 10);
    if (!expected.has(day)) expected.set(day, new Set());
    expected.get(day)!.add(card.id);
  }
  if (!expected.has(serverDay)) expected.set(serverDay, new Set());
  expected.get(serverDay)!.add(leafId);
  expect(data.rows.at(-1)?.key).toBe(serverDay);
  for (const row of data.rows) expect(row.value).toBe(expected.get(row.key)?.size ?? 0);
  expect(data.total).toBe(4);
  const image = await rendered(page, "Sync calendar");
  await expect(page.getByText(t("dashboard.chart.calendarTotal", { count: 4 }), { exact: true })).toBeVisible();
  await image.click({ position: { x: 100, y: 100 } });
  await expect(page).toHaveURL(new RegExp(`tab=${dashboard.key}`));
  await page.screenshot({ path: info.outputPath("calendar-UTC-distinct-total.png") });
});

test("map pans, allows dashboard wheel scrolling and only single-card dots navigate", async ({ page }, info) => {
  test.setTimeout(120_000);
  await installCircleProbe(page);
  const external: string[] = [];
  const blockedFonts: string[] = [];
  const fontStylesheets = new Set([
    "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200",
    "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap",
  ]);
  const areaOrigin = new URL(BASE_URL).origin;
  await page.route("**/*", async (route) => {
    const target = new URL(route.request().url());
    if (["http:", "https:"].includes(target.protocol) && target.origin !== areaOrigin) {
      if (route.request().resourceType() === "stylesheet" && fontStylesheets.has(target.href)) {
        blockedFonts.push(target.href);
      } else external.push(`${route.request().resourceType()} ${target.href}`);
      await route.abort("blockedbyclient");
      return;
    }
    await route.continue();
  });
  await scratch.card(typeKey, `E2E unresolved ${randomUUID()}`, { attributes: { location: "Unknownville, ZZ", headCount: 7 }, parent_id: rootId });
  await scratch.card(typeKey, `E2E missing ${randomUUID()}`, { attributes: { headCount: 9 }, parent_id: rootId });
  const dashboard = await createDashboard([widget("map"), widget("area", 2)]);
  const received = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/dashboards/places" && response.ok());
  await open(page, dashboard);
  const data = await (await received).json() as Places;
  expect(data.total).toBe(6);
  expect(data.unplaced.count).toBe(1);
  expect(data.no_location).toBe(1);
  expect(data.places.reduce((sum, place) => sum + place.value, 0)).toBe(100);
  expect(data.places.find((place) => place.name === "Paris")?.count).toBe(2);
  const image = await rendered(page, "Sync map");
  const groupedName = data.places.find((place) => place.count === 2)!.cards[0].name;
  const grouped = await hoverCardDot(page, "Sync map", groupedName, true);
  await image.click({ position: grouped });
  await expect(page).toHaveURL(new RegExp(`tab=${dashboard.key}`));
  const before = await circles(page, "Sync map");
  // Discard all pre-pan coordinates; subsequent hit tests use only new drawing.
  await page.evaluate(() => { (window as unknown as { __syncCircles: Record<string, Circle[]> }).__syncCircles["Sync map"] = []; });
  const box = (await image.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2 + 30, { steps: 8 });
  await page.mouse.up();
  await expect.poll(async () => (await circles(page, "Sync map")).some((point) =>
    before.every((old) => Math.hypot(point.x - old.x, point.y - old.y) > 15))).toBe(true);
  await page.screenshot({ path: info.outputPath("map-panned-grouped-dot.png") });
  const scrollBefore = await page.evaluate(() => window.scrollY);
  await image.hover();
  await page.mouse.wheel(0, 400);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(scrollBefore);
  const single = await hoverCardDot(page, "Sync map", leafName, true);
  await image.click({ position: single });
  await expect(page).toHaveURL(new RegExp(`/cards/${leafId}`));
  await info.attach("blocked-font-stylesheets", { body: JSON.stringify(blockedFonts), contentType: "application/json" });
  expect(external).toEqual([]);
});

for (const revokedAfterLoad of [false, true]) {
  test(`unavailable saved map preserves its branch ${revokedAfterLoad ? "when access is revoked after GET" : "for a restricted manager"}`, async ({ page }, info) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width: 1600, height: 1000 });
    const movable = widget("area", 1);
    movable.layout.w = 3;
    const dashboard = await createDashboard([widget("map"), movable]);
    const original = (await readDashboard(dashboard.id)).widgets;
    const account = await scratch.user(roleKey);
    await json(await page.request.post("/api/v1/auth/login", { data: { email: account.email, password: account.password } }));
    const deny = async () => json(await api.patch(`/api/v1/metamodel/types/${typeKey}`, { data: {
      role_permissions: { [roleKey]: { "inventory.view": false } },
    } }));
    const placesRequests: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === "/api/v1/dashboards/places") placesRequests.push(request.url());
    });
    try {
      if (!revokedAfterLoad) await deny();
      await open(page, dashboard);
      if (revokedAfterLoad) {
        await rendered(page, "Sync map");
        await deny();
      } else {
        const projected = await readDashboard(dashboard.id, page.request);
        expect(projected.widgets.find((item) => item.id === original[0].id)?.map_unavailable).toBe(true);
        expect(projected.widgets.find((item) => item.id === original[0].id)?.config).not.toHaveProperty("beneath");
        expect(JSON.stringify(projected)).not.toContain(rootName);
        await expect(chart(page, "Sync map")).toHaveCount(0);
        expect(projected.widgets.find((item) => item.id === original[0].id)?.title).toBeNull();
        await expect(page.getByRole("alert").filter({ hasText: t("dashboard.chart.mapUnavailable") })).toBeVisible();
        await expect(page.getByText(rootName, { exact: true })).toHaveCount(0);
        expect(placesRequests).toEqual([]);
        await page.screenshot({ path: info.outputPath("map-unavailable-redacted-manager.png") });
      }
      placesRequests.length = 0;
      await page.getByRole("button", { name: iconButtonName(t("dashboard.customize.customize"), "dashboard_customize") }).click();
      // A three-column widget can move horizontally from x=6 to x=9 without
      // collisions or vertical compaction returning it to its original position.
      const gridItem = page.getByTestId(`grid-item-${movable.id}`);
      const mapBounds = (await page.getByTestId(`grid-item-${original[0].id}`).boundingBox())!;
      const initialBounds = (await gridItem.boundingBox())!;
      const columnPitch = (initialBounds.x - mapBounds.x) / original[1].layout.x;
      expect(original[1].layout.x).toBe(6);
      const currentX = async () => Math.round(((await gridItem.boundingBox())!.x - mapBounds.x) / columnPitch);
      await expect.poll(currentX).toBe(6);
      const handle = page.getByTitle(t("dashboard.widgets.dragToMove"), { exact: true }).nth(1);
      await handle.scrollIntoViewIfNeeded();
      const bounds = (await handle.boundingBox())!;
      await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
      await page.mouse.down();
      await page.mouse.move(bounds.x + bounds.width / 2 + columnPitch * 3, bounds.y + bounds.height / 2, { steps: 10 });
      await page.mouse.up();
      await expect.poll(currentX).toBe(9);
      const saved = page.waitForResponse((response) => response.request().method() === "PATCH" && new URL(response.url()).pathname === `/api/v1/dashboards/${dashboard.id}`);
      await page.getByRole("button", { name: t("actions.save"), exact: true }).click();
      expect((await saved).ok()).toBe(true);
      await page.reload({ waitUntil: "domcontentloaded" });
      await expect(page.getByRole("tab", { name: dashboard.name })).toHaveAttribute("aria-selected", "true");
      await expect(chart(page, "Sync map")).toHaveCount(0);
      await expect(page.getByRole("alert").filter({ hasText: t("dashboard.chart.mapUnavailable") })).toBeVisible();
      await expect(page.getByText(rootName, { exact: true })).toHaveCount(0);
      const projected = await readDashboard(dashboard.id, page.request);
      expect(projected.widgets.find((item) => item.id === original[0].id)?.map_unavailable).toBe(true);
      expect(JSON.stringify(projected)).not.toContain(rootName);
      expect(placesRequests).toEqual([]);
      const authorized = await readDashboard(dashboard.id);
      expect(authorized.widgets.find((item) => item.id === original[0].id)).toEqual(original[0]);
      expect(authorized.widgets.find((item) => item.id === movable.id)?.layout).toEqual({ ...original[1].layout, x: 9 });
      await expect.poll(currentX).toBe(9);
      await json(await page.request.post("/api/v1/auth/login", { data: { email: ADMIN.email, password: ADMIN.password } }));
      await page.reload({ waitUntil: "domcontentloaded" });
      await rendered(page, "Sync map");
      expect((await readDashboard(dashboard.id, page.request)).widgets[0].config.beneath).toBe(rootName);
    } finally {
      await json(await api.patch(`/api/v1/metamodel/types/${typeKey}`, { data: { role_permissions: {} } }));
    }
  });
}

test("all new charts keep readable geometry in RTL without changing their saved layout", async ({ page }, info) => {
  test.setTimeout(120_000);
  const account = await scratch.user("admin");
  await json(await api.patch(`/api/v1/users/${account.id}`, { data: { locale: "ar" } }));
  await json(await page.request.post("/api/v1/auth/login", { data: { email: account.email, password: account.password } }));
  await page.addInitScript(() => localStorage.setItem("turboea-locale", "ar"));
  const dashboard = await createDashboard(NEW_KINDS.map((kind, index) => widget(kind, index)));
  const before = (await readDashboard(dashboard.id)).widgets;
  await open(page, dashboard);
  await expect.poll(() => page.evaluate(() => document.documentElement.dir)).toBe("rtl");
  for (const width of [1600, 390]) {
    await page.setViewportSize({ width, height: width === 1600 ? 1000 : 844 });
    for (const item of before) {
      await rendered(page, item.title);
      await page.screenshot({ path: info.outputPath(`${item.config.chart}-rtl-${width}.png`) });
    }
  }
  expect((await readDashboard(dashboard.id)).widgets).toEqual(before);
});
