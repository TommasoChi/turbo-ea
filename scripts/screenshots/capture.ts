#!/usr/bin/env npx tsx
/**
 * Screenshot capture automation for Turbo EA documentation and marketing site.
 *
 * Capture from the repository root with scripts/docs/docker-docs.sh capture.
 * Only --dry-run and --help work outside the isolated docs runner.
 */

import { chromium, type Browser, type Page } from "playwright";
import * as path from "path";
import * as fs from "fs";
import { fileURLToPath } from "node:url";
import {
  DOC_PAGES,
  LOCALES,
  MARKETING_PAGES,
  CARD_LOOKUPS,
  DIAGRAM_LOOKUPS,
  RISK_LOOKUPS,
  BOOKMARK_LOOKUPS,
  type PageDef,
  type ScreenshotAction,
} from "./pages.js";

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

interface Config {
  baseUrl: string;
  email: string;
  password: string;
  locales: string[];
  captureDocs: boolean;
  captureMarketing: boolean;
  only: string[];
  dryRun: boolean;
  viewport: { width: number; height: number };
}

const DOCS_ORIGIN = "http://tea-docs-nginx:8080";

const DEFAULT_CONFIG: Config = {
  baseUrl: DOCS_ORIGIN,
  email: process.env.SCREENSHOT_EMAIL || "admin@turboea.demo",
  password: process.env.SCREENSHOT_PASSWORD || "TurboEA!2025",
  locales: [...LOCALES],
  captureDocs: true,
  captureMarketing: false,
  only: [],
  dryRun: false,
  viewport: { width: 1280, height: 800 },
};

// ---------------------------------------------------------------------------
// CLI argument parsing
// ---------------------------------------------------------------------------

function parseArgs(): Config {
  const args = process.argv.slice(2);
  if (args.some((arg) => arg === "--base-url" || arg.startsWith("--base-url="))) {
    throw new Error("Capture refuses --base-url. Use scripts/docs/docker-docs.sh capture.");
  }
  const config = { ...DEFAULT_CONFIG };

  for (let i = 0; i < args.length; i++) {
    switch (args[i]) {
      case "--email":
        config.email = args[++i];
        break;
      case "--password":
        config.password = args[++i];
        break;
      case "--locale":
        config.locales = [args[++i]];
        break;
      case "--marketing":
        config.captureMarketing = true;
        config.captureDocs = false;
        break;
      case "--docs":
        config.captureDocs = true;
        break;
      case "--all":
        config.captureDocs = true;
        config.captureMarketing = true;
        break;
      case "--only": {
        const prefixes = (args[++i] ?? "").split(",").map((s) => s.trim());
        if (prefixes.includes("")) throw new Error("--only requires non-empty ID prefixes");
        config.only = config.only.concat(prefixes);
        break;
      }
      case "--dry-run":
        config.dryRun = true;
        break;
      case "--help":
        printUsage();
        process.exit(0);
        break;
    }
  }

  // If --marketing is passed without --docs, only do marketing
  // If --docs is passed with --marketing, do both
  return config;
}

function printUsage(): void {
  console.log(`
Turbo EA Screenshot Capture

Usage: scripts/docs/docker-docs.sh capture [options]

Options:
  --email <email>      Login email (default: admin@turboea.demo)
  --password <pw>      Login password (default: TurboEA!2025)
  --locale <code>      Capture only this locale (default: all 10 supported)
  --marketing          Capture marketing screenshots
  --docs               Capture documentation screenshots (default)
  --all                Capture both docs and marketing
  --only <ids>         Comma-separated ID prefixes to capture (e.g., "01,03,10")
  --dry-run            Print planned captures without taking screenshots
  --help               Show this help

Environment variables:
  SCREENSHOT_EMAIL     Same as --email
  SCREENSHOT_PASSWORD  Same as --password
`);
}

// ---------------------------------------------------------------------------
// Root directory detection
// ---------------------------------------------------------------------------

function getProjectRoot(): string {
  // Walk up from this script to find VERSION file
  let dir = path.dirname(fileURLToPath(import.meta.url));
  for (let i = 0; i < 10; i++) {
    if (fs.existsSync(path.join(dir, "VERSION"))) return dir;
    dir = path.dirname(dir);
  }
  throw new Error("Could not find project root (no VERSION file found)");
}

// ---------------------------------------------------------------------------
// Authentication
// ---------------------------------------------------------------------------

async function login(
  page: Page,
  config: Config
): Promise<{ token: string; userId: string }> {
  console.log(`  Logging in as ${config.email}...`);

  const resp = await page.request.post(`${config.baseUrl}/api/v1/auth/login`, {
    maxRedirects: 0,
    data: {
      email: config.email,
      password: config.password,
    },
  });

  if (!resp.ok()) {
    throw new Error(
      `Login failed (${resp.status()}): ${await resp.text()}`
    );
  }

  const body = await resp.json();
  const token = body.access_token;
  if (!token) throw new Error("No access_token in login response");

  // Fetch user ID via /auth/me (needed for locale switching)
  const meResp = await page.request.get(`${config.baseUrl}/api/v1/auth/me`, {
    maxRedirects: 0,
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!meResp.ok()) throw new Error("Failed to fetch user profile");
  const me = await meResp.json();
  const userId = me.id;

  // Inject token into sessionStorage so the SPA picks it up
  await page.goto(config.baseUrl, { waitUntil: "domcontentloaded" });
  await page.evaluate((t: string) => {
    sessionStorage.setItem("token", t);
  }, token);

  console.log("  Login successful.");
  return { token, userId };
}

// ---------------------------------------------------------------------------
// Optional modules
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Locale switching
// ---------------------------------------------------------------------------

/**
 * localStorage key the SPA's language detector actually reads — see
 * `detection.lookupLocalStorage` in frontend/src/i18n/index.ts. Writing
 * i18next's default `i18nextLng` key is inert here, and that was the bug:
 * every authenticated page still rendered correctly because useAuth calls
 * i18n.changeLanguage(user.locale) after /auth/me, but the login page — the
 * one page with no authenticated user — fell back to `en`, so all ten
 * locales captured the same English screenshot (and `ar` lost RTL with it).
 */
const LOCALE_STORAGE_KEY = "turboea-locale";

async function switchLocale(
  page: Page,
  config: Config,
  token: string,
  userId: string,
  locale: string
): Promise<void> {
  console.log(`  Switching locale to "${locale}"...`);

  // Update user locale via PATCH /users/{id}
  const resp = await page.request.patch(
    `${config.baseUrl}/api/v1/users/${userId}`,
    {
      maxRedirects: 0,
      headers: { Authorization: `Bearer ${token}` },
      data: { locale },
    }
  );

  if (!resp.ok()) {
    console.log(`  API locale switch returned ${resp.status()}, using localStorage fallback.`);
  }

  // Also set the detector's localStorage key so the SPA picks up the locale
  // immediately — and so pages with no authenticated user (the login page)
  // render in the right language too.
  await page.evaluate(
    ([loc, key]: [string, string]) => {
      localStorage.setItem(key, loc);
    },
    [locale, LOCALE_STORAGE_KEY] as [string, string]
  );
}

// ---------------------------------------------------------------------------
// Card ID resolution
// ---------------------------------------------------------------------------

async function resolveCardIds(
  page: Page,
  config: Config,
  token: string
): Promise<Record<string, string>> {
  const resolved: Record<string, string> = {};

  for (const [key, lookup] of Object.entries(CARD_LOOKUPS)) {
    console.log(`  Resolving card "${lookup.name}" (${lookup.type})...`);

    const resp = await page.request.get(
      `${config.baseUrl}/api/v1/cards?type=${lookup.type}&search=${encodeURIComponent(lookup.name)}&page_size=1`,
      { maxRedirects: 0, headers: { Authorization: `Bearer ${token}` } }
    );

    if (!resp.ok()) {
      console.warn(`  WARNING: Could not search for card "${lookup.name}": ${resp.status()}`);
      continue;
    }

    const body = await resp.json();
    const items = body.items || body;
    if (Array.isArray(items) && items.length > 0) {
      resolved[key] = items[0].id;
      console.log(`  Resolved "${lookup.name}" → ${items[0].id}`);
    } else {
      console.warn(`  WARNING: Card "${lookup.name}" not found. Screenshots referencing it will be skipped.`);
    }
  }

  return resolved;
}

// ---------------------------------------------------------------------------
// Draft flow resolution
// ---------------------------------------------------------------------------

/**
 * Resolve `{{draftId:<cardKey>}}` — the id of a *draft* flow version.
 *
 * A published flow is read-only in the modeller, and the card-link rows only
 * appear when there is a draft to store the links in (the editor takes the
 * version from `?versionId=`). So a shot of those rows needs a draft: reuse
 * one the demo data already carries, otherwise branch one off the published
 * version the way the Edit button does.
 */
async function resolveDraftIds(
  page: Page,
  config: Config,
  token: string,
  cardIds: Record<string, string>,
  pageDefs: PageDef[]
): Promise<Record<string, string>> {
  const headers = { Authorization: `Bearer ${token}` };

  const wanted = new Set<string>();
  for (const def of pageDefs) {
    for (const match of def.route.matchAll(/\{\{draftId:(\w+)\}\}/g)) {
      wanted.add(match[1]);
    }
  }

  const resolved: Record<string, string> = {};
  for (const key of wanted) {
    const processId = cardIds[key];
    // The card lookup already warned; the route will skip on __MISSING__.
    if (!processId) continue;

    const base = `${config.baseUrl}/api/v1/bpm/processes/${processId}/flow`;

    const drafts = await page.request.get(`${base}/drafts`, { headers, maxRedirects: 0 });
    if (drafts.ok()) {
      const rows = await drafts.json();
      if (Array.isArray(rows) && rows.length > 0) {
        resolved[key] = rows[0].id;
        console.log(`  Reusing draft ${rows[0].id} for "${key}"`);
        continue;
      }
    }

    const published = await page.request.get(`${base}/published`, { headers, maxRedirects: 0 });
    const publishedVersion = published.ok() ? await published.json() : null;
    if (!publishedVersion) {
      console.warn(`  WARNING: no published flow for "${key}" — draft shots will be skipped.`);
      continue;
    }

    // An empty `bpmn_xml` tells the backend to clone the base version's.
    const created = await page.request.post(`${base}/drafts`, {
      maxRedirects: 0,
      headers,
      data: { bpmn_xml: "", based_on_id: publishedVersion.id },
    });
    if (!created.ok()) {
      console.warn(`  WARNING: could not create a draft for "${key}": ${created.status()}`);
      continue;
    }
    const draft = await created.json();
    resolved[key] = draft.id;
    console.log(`  Created draft ${draft.id} for "${key}"`);
  }

  return resolved;
}

// ---------------------------------------------------------------------------
// Diagram / risk / saved-view resolution
// ---------------------------------------------------------------------------

/**
 * Resolve `{{diagramId:<key>}}`, `{{riskId:<key>}}` and `{{bookmarkId:<key>}}` —
 * a demo diagram by its exact name (DIAGRAM_LOOKUPS), a demo risk by its
 * reference (RISK_LOOKUPS) and a demo saved inventory view by its exact name
 * (BOOKMARK_LOOKUPS). Only the tokens some route actually uses are looked up.
 * Keys in the returned map are `<kind>:<key>`, as written in the route.
 */
async function resolveNamedIds(
  page: Page,
  config: Config,
  token: string,
  pageDefs: PageDef[]
): Promise<Record<string, string>> {
  const headers = { Authorization: `Bearer ${token}` };
  const resolved: Record<string, string> = {};

  const wanted = new Set<string>();
  for (const def of pageDefs) {
    for (const match of def.route.matchAll(/\{\{(diagramId|riskId|bookmarkId):(\w+)\}\}/g)) {
      wanted.add(`${match[1]}:${match[2]}`);
    }
  }

  for (const ref of wanted) {
    const [kind, key] = ref.split(":");
    try {
      if (kind === "diagramId") {
        const name = DIAGRAM_LOOKUPS[key as keyof typeof DIAGRAM_LOOKUPS];
        const res = await page.request.get(
          `${config.baseUrl}/api/v1/diagrams?search=${encodeURIComponent(name)}`,
          { headers, maxRedirects: 0 }
        );
        const rows = res.ok() ? await res.json() : [];
        const hit = Array.isArray(rows) ? rows.find((d) => d.name === name) : undefined;
        if (hit) resolved[ref] = hit.id;
      } else if (kind === "bookmarkId") {
        const name = BOOKMARK_LOOKUPS[key as keyof typeof BOOKMARK_LOOKUPS];
        const res = await page.request.get(`${config.baseUrl}/api/v1/bookmarks`, { headers, maxRedirects: 0 });
        const rows = res.ok() ? await res.json() : [];
        const hit = Array.isArray(rows)
          ? rows.find((b: { name: string }) => b.name === name)
          : undefined;
        if (hit) resolved[ref] = hit.id;
      } else {
        const reference = RISK_LOOKUPS[key as keyof typeof RISK_LOOKUPS];
        const res = await page.request.get(
          `${config.baseUrl}/api/v1/risks?search=${encodeURIComponent(reference)}&page_size=20`,
          { headers, maxRedirects: 0 }
        );
        const data = res.ok() ? await res.json() : { items: [] };
        const hit = (data.items || []).find((r: { reference: string }) => r.reference === reference);
        if (hit) resolved[ref] = hit.id;
      }
    } catch (e) {
      console.warn(`  WARNING: lookup failed for ${ref}: ${e}`);
    }
    if (resolved[ref]) {
      console.log(`  Resolved ${ref} → ${resolved[ref]}`);
    } else {
      console.warn(`  WARNING: ${ref} not found — its shots will be skipped.`);
    }
  }

  return resolved;
}

// ---------------------------------------------------------------------------
// Survey that proposes cost and licence changes
// ---------------------------------------------------------------------------

/**
 * Resolve `{{surveyId:costsLicenses}}` (answered) and `{{surveyId:costsLicensesOpen}}` (not answered): two surveys that ask
 * the Application `cardId` for its costs and licences, as the demo admin. The
 * answer proposes a new amount and a licence, so the respond page shows its
 * pending-changes boxes and the results page lists the changes. Demo stack only.
 */
async function resolveCostsLicensesSurvey(
  page: Page,
  config: Config,
  token: string,
  cardId: string,
  userId: string,
  pageDefs: PageDef[]
): Promise<Record<string, string>> {
  if (!pageDefs.some((d) => d.route.includes("{{surveyId:costsLicenses"))) return {};
  const headers = { Authorization: `Bearer ${token}` };
  const api = `${config.baseUrl}/api/v1`;
  const get = async (url: string) => {
    const r = await page.request.get(`${api}${url}`, { headers, maxRedirects: 0 });
    if (!r.ok()) throw new Error(`GET ${url}: ${r.status()}`);
    return r.json();
  };
  const send = async (method: "post" | "put", url: string, data: unknown, okStatuses: number[] = []) => {
    const r = await page.request[method](`${api}${url}`, { headers, data, maxRedirects: 0 });
    if (!r.ok() && !okStatuses.includes(r.status())) {
      throw new Error(`${method.toUpperCase()} ${url}: ${r.status()} ${await r.text()}`);
    }
    return r.ok() ? r.json() : undefined;
  };

  try {
    const costKey = "softwareLicensingCost";
    const fy = (await get("/reports/licensing")).current_fiscal_year;
    const role = (await get("/metamodel/types/Application/stakeholder-roles"))[0];
    const metrics = await get("/metamodel/license-metrics");
    const metric = metrics.find(
      (m: { archived: boolean; types: { archived: boolean }[] }) =>
        !m.archived && m.types.some((x) => !x.archived)
    );
    const licenseType = metric.types.find((x: { archived: boolean }) => !x.archived);

    await send("put", `/cards/${cardId}/costs/${fy}/items/${costKey}`, { amount: 12000 });
    // 409 when the admin already holds a role on the card: the survey still reaches them.
    await send("post", `/cards/${cardId}/stakeholders`, { user_id: userId, role: role.key }, [409]);
    const create = async (name: string) => {
      const survey = await send("post", "/surveys", {
        name,
        message: "Please check the costs and licenses of your application.",
        target_type_key: "Application",
        target_filters: { card_ids: [cardId] },
        target_roles: [role.key],
        fields: [
          { key: "costs:items", section: "", label: "Costs", type: "cost_items", kind: "cost_items", action: "maintain" },
          { key: "licenses:items", section: "", label: "Licensing", type: "licenses", kind: "licenses", action: "maintain" },
        ],
      });
      await send("post", `/surveys/${survey.id}/send`, {});
      return survey.id as string;
    };
    const open = await create("Quarterly costs and licenses check");
    const answered = await create("Annual costs and licenses review");
    // The responses are created in the background after the send.
    for (let i = 0; i < 20; i++) {
      const r = await page.request.post(`${api}/surveys/${answered}/respond/${cardId}`, {
        maxRedirects: 0,
        headers,
        data: {
          responses: {
            "costs:items": { new_value: { ops: [{ op: "set", year: fy, key: costKey, amount: 15000 }] } },
            "licenses:items": {
              new_value: {
                ops: [{ op: "set", year: fy, metric: metric.key, key: licenseType.key, licensed: 25 }],
              },
            },
          },
        },
      });
      if (r.ok()) return { costsLicenses: answered, costsLicensesOpen: open };
      if (r.status() !== 404) throw new Error(`${r.status()} ${await r.text()}`);
      await page.waitForTimeout(500);
    }
    throw new Error("the survey response was never created");
  } catch (e) {
    console.warn(`  WARNING: could not set up the costs and licenses survey: ${e}`);
    return {};
  }
}

// ---------------------------------------------------------------------------
// Route interpolation
// ---------------------------------------------------------------------------

function interpolateRoute(
  route: string,
  cardIds: Record<string, string>,
  draftIds: Record<string, string> = {},
  namedIds: Record<string, string> = {}
): string | null {
  return route
    .replace(/\{\{surveyId:(\w+)\}\}/g, (_match, key) => namedIds[`surveyId:${key}`] || "__MISSING__")
    .replace(/\{\{cardId:(\w+)\}\}/g, (_match, key) => cardIds[key] || "__MISSING__")
    .replace(/\{\{draftId:(\w+)\}\}/g, (_match, key) => draftIds[key] || "__MISSING__")
    .replace(
      /\{\{(diagramId|riskId|bookmarkId|nativeId):(\w+)\}\}/g,
      (_match, kind, key) => namedIds[`${kind}:${key}`] || "__MISSING__"
    );
}

// ---------------------------------------------------------------------------
// Screenshot actions
// ---------------------------------------------------------------------------

async function executeActions(
  page: Page,
  actions: ScreenshotAction[],
  baseUrl: string
): Promise<void> {
  for (const action of actions) {
    switch (action.type) {
      case "requireVisible":
        await page.locator(action.selector).first().waitFor({ state: "visible", timeout: 15000 });
        break;
      case "openCardType": {
        const response = await page.request.get(`${baseUrl}/api/v1/metamodel/types/${encodeURIComponent(action.key)}`, { maxRedirects: 0 });
        if (!response.ok()) throw new Error(`Card type lookup failed: ${response.status()}`);
        const type = await response.json() as { label: string };
        await page.locator("main .MuiCard-root").filter({ has: page.getByText(type.label, { exact: true }) }).first().click({ timeout: 15000 });
        break;
      }
      case "scroll":
        if (typeof action.pixels === "number") {
          // Absolute pixel scroll — use when neither "bottom" nor a selector
          // give us the right framing.
          const y = action.pixels;
          await page.evaluate((py) => window.scrollTo(0, py), y);
        } else if (action.target === "bottom") {
          await page.evaluate(() =>
            window.scrollTo(0, document.body.scrollHeight)
          );
        } else if (action.target === "top") {
          await page.evaluate(() => window.scrollTo(0, 0));
        } else if (action.align === "start") {
          // Put the element at the top of whatever scrolls it, leaving room
          // for the fixed app bar above the page content.
          await page
            .locator(action.target)
            .first()
            .evaluate((el) => {
              el.scrollIntoView({ block: "start" });
              let p = el.parentElement;
              while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) {
                p = p.parentElement;
              }
              (p ?? document.scrollingElement)?.scrollBy(0, -88);
            })
            .catch(() => {});
        } else {
          // Scroll to a specific element
          await page
            .locator(action.target)
            .first()
            .scrollIntoViewIfNeeded()
            .catch(() => {});
        }
        break;

      case "click":
      case "rightClick":
        try {
          // Try each comma-separated selector (fallback chain). The optional
          // `nth` field picks the Nth match of the *first* selector that
          // resolves — useful when a page has multiple identical widgets
          // (e.g. two MUI Select dropdowns).
          const selectors = action.selector.split(",").map((s) => s.trim());
          let clicked = false;
          for (const sel of selectors) {
            const base = page.locator(sel);
            const loc =
              typeof action.nth === "number" ? base.nth(action.nth) : base.first();
            if ((await loc.count()) > 0) {
              await loc.click({
                timeout: 3000,
                button: action.type === "rightClick" ? "right" : "left",
              });
              clicked = true;
              break;
            }
          }
          if (!clicked) {
            console.warn(`    WARNING: No clickable element found for: ${action.selector}`);
          }
        } catch (e) {
          console.warn(`    WARNING: Click failed for "${action.selector}": ${e}`);
        }
        break;

      case "hover":
        try {
          await page.locator(action.selector).first().hover({ timeout: 3000 });
        } catch (e) {
          console.warn(`    WARNING: Hover failed for "${action.selector}": ${e}`);
        }
        break;

      case "type":
        try {
          // pressSequentially (not fill) so each keystroke fires the page's
          // key handlers — required for MUI Autocomplete to open its popup.
          const input = page.locator(action.selector).first();
          await input.click({ timeout: 3000 });
          await input.pressSequentially(action.text, { timeout: 3000 });
        } catch (e) {
          console.warn(`    WARNING: Type failed for "${action.selector}": ${e}`);
        }
        break;

      case "fill":
        try {
          await page.locator(action.selector).first().fill(action.text, { timeout: 3000 });
        } catch (e) {
          console.warn(`    WARNING: Fill failed for "${action.selector}": ${e}`);
        }
        break;

      case "wait":
        await page.waitForTimeout(action.ms);
        break;

      case "waitFor":
        // Wait until any of the comma-separated selectors is visible — for
        // state that takes an unpredictable time to appear (an LLM answer,
        // an iframe editor booting). Like the page-level waitFor, a timeout
        // only warns.
        try {
          const selectors = action.selector.split(",").map((s) => s.trim());
          await Promise.race(
            selectors.map((sel) =>
              page
                .locator(sel)
                .first()
                .waitFor({ state: "visible", timeout: action.timeout ?? 15000 })
            )
          );
        } catch {
          console.warn(`    WARNING: waitFor action timed out for: ${action.selector}`);
        }
        break;
    }
  }
}

// ---------------------------------------------------------------------------
// Core capture loop
// ---------------------------------------------------------------------------

// Only called with the validated origin of the disposable docs stack. Keep the
// sample small enough for both the canvas and the open properties pane.
function orderModel(cardId: string, hiddenCardId?: string): string {
  const appearance = {
    v: 1, views: { "id-view": {
      nodes: { "id-n1": { font: "Arial", size: 16, color: [21, 68, 110], horizontal: "center", vertical: "middle" } },
      connections: { "id-c1": { dx: 19, dy: -6, orientation: "vertical" } },
    } },
  };
  return `<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="id-orders">
    <name xml:lang="en">Order processing</name>
    <properties><property propertyDefinitionRef="propid-turboea-viewAppearance"><value xml:lang="en">${JSON.stringify(appearance)}</value></property></properties>
    <elements>
      <element identifier="id-app" xsi:type="ApplicationComponent"><name xml:lang="en">ERP</name>
        <properties><property propertyDefinitionRef="propid-turboea-cardId"><value xml:lang="en">${cardId}</value></property></properties>
      </element>
      <element identifier="id-data" xsi:type="DataObject"><name xml:lang="en">Sales order</name></element>
      <element identifier="id-shop" xsi:type="ApplicationComponent"><name xml:lang="en">Web shop</name>${hiddenCardId ? `<properties><property propertyDefinitionRef="propid-turboea-cardId"><value xml:lang="en">${hiddenCardId}</value></property></properties>` : ""}</element>
    </elements>
    <relationships>
      <relationship identifier="id-read" source="id-app" target="id-data" xsi:type="Access" accessType="Read"><name xml:lang="en">reads</name></relationship>
      <relationship identifier="id-write" source="id-shop" target="id-data" xsi:type="Access" accessType="Write"><name xml:lang="en">creates</name></relationship>
    </relationships>
    <propertyDefinitions>
      <propertyDefinition identifier="propid-turboea-cardId" type="string"><name xml:lang="en">turboea:cardId</name></propertyDefinition>
      <propertyDefinition identifier="propid-turboea-viewAppearance" type="string"><name xml:lang="en">turboea:viewAppearance</name></propertyDefinition>
    </propertyDefinitions>
    <views><diagrams><view identifier="id-view" xsi:type="Diagram"><name xml:lang="en">Order processing</name>
      <node identifier="id-n1" xsi:type="Element" elementRef="id-app" x="165" y="85" w="180" h="80">
        <style><fillColor r="211" g="237" b="252"/><lineColor r="24" g="91" b="153"/></style>
      </node>
      <node identifier="id-n2" xsi:type="Element" elementRef="id-data" x="165" y="295" w="180" h="80"/>
      <node identifier="id-n3" xsi:type="Element" elementRef="id-shop" x="500" y="295" w="180" h="80"/>
      <connection identifier="id-c1" xsi:type="Relationship" relationshipRef="id-read" source="id-n1" target="id-n2">
        <style><lineColor r="24" g="91" b="153"/></style>
      </connection>
      <connection identifier="id-c2" xsi:type="Relationship" relationshipRef="id-write" source="id-n3" target="id-n2"/>
    </view></diagrams></views>
  </model>`;
}

async function nativeFixture(page: Page, filtered: boolean, sampleApp?: string) {
  const api = DOCS_ORIGIN + "/api/v1";
  if (!sampleApp || !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(sampleApp)) {
    throw new Error("Missing docs application");
  }
  let cardId = sampleApp;
  const name = "Docs • retired ERP";
  if (filtered) {
    const created = await page.request.post(api + "/cards", {
      data: { type: "Application", name }, maxRedirects: 0,
    });
    if (!created.ok()) throw new Error(`Docs sample card failed: ${created.status()}`);
    const card = await created.json();
    if (card.name !== name || card.id === sampleApp) throw new Error("Unexpected sample card");
    cardId = card.id;
  }
  if (!cardId || !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(cardId)) {
    throw new Error("Missing docs application");
  }
  const diagram = await page.request.post(api + "/diagrams", {
    data: {
      name: filtered ? "Online sales" : "Order processing", kind: "archimate", viewpoint_key: "layered",
      data: { format: "archimate-exchange-3.1", xml: orderModel(filtered ? sampleApp : cardId, filtered ? cardId : undefined) },
    },
    maxRedirects: 0,
  });
  if (!diagram.ok()) throw new Error(`Docs diagram failed: ${diagram.status()} ${await diagram.text()}`);
  if (filtered) {
    // Drop only the synthetic application just created. Its missing reference
    // exercises the server's real filtered projection without changing a role.
    const removed = await page.request.delete(api + "/cards/" + cardId, { maxRedirects: 0 });
    if (!removed.ok()) throw new Error(`Docs sample removal failed: ${removed.status()}`);
  }
  return (await diagram.json()).id;
}

async function capturePage(
  page: Page,
  pageDef: PageDef,
  outputPath: string,
  cardIds: Record<string, string>,
  draftIds: Record<string, string>,
  namedIds: Record<string, string>,
  config: Config,
  locale: string
): Promise<boolean> {
  // Resolve route
  const route = interpolateRoute(pageDef.route, cardIds, draftIds, namedIds);
  if (!route || route.includes("__MISSING__") || route.includes("{{")) {
    console.warn(`  SKIP ${locale}/${pageDef.id}: unresolved route ${pageDef.route}`);
    return false;
  }

  const fullUrl = new URL(route, DOCS_ORIGIN);
  if (fullUrl.origin !== DOCS_ORIGIN) throw new Error("Screenshot route leaves the docs stack");

  // Set viewport
  const vp = pageDef.viewport || config.viewport;
  await page.setViewportSize(vp);

  // For the login page, log the browser out so the app renders the login form
  // instead of redirecting to the dashboard.
  //
  // Auth is an httpOnly `access_token` cookie set by the backend (see
  // `AUTH_COOKIE` in backend/app/api/v1/auth.py); the frontend's `setToken` is a
  // no-op that only flips an in-memory flag. Clearing sessionStorage therefore
  // does NOT log the SPA out — doing so silently captured the dashboard under
  // the name `24_login.png`. The cookie is httpOnly, so it can only be dropped
  // from the Playwright context, not from page JS.
  const isLoginPage = route === "/login";
  const savedCookies = isLoginPage ? await page.context().cookies() : null;
  if (isLoginPage) {
    await page.context().clearCookies();
  }

  // Reset persisted UI state before navigating so every screenshot starts from
  // pristine app defaults. Inventory filters and report configs (portfolio
  // grouping, dependency LDV toggle + focus card, …) are persisted to
  // localStorage; in this shared browser context they would otherwise bleed
  // across pages and locales — e.g. the Application filter set by
  // 23_inventory_filters leaks into the next locale's 03_inventory, and the
  // dependency C4 view (13b) leaks into 13. Preserve the i18n locale key so the
  // page still renders in the locale we switched to.
  await page.evaluate((key: string) => {
    try {
      const lng = localStorage.getItem(key);
      localStorage.clear();
      if (lng !== null) localStorage.setItem(key, lng);
    } catch {
      // about:blank / no document origin yet — nothing to clear.
    }
  }, LOCALE_STORAGE_KEY);

  // Navigate
  // Use "domcontentloaded" instead of "networkidle" because the app opens an
  // SSE connection (/events/stream) that keeps the network permanently active.
  await page.goto(fullUrl.href, { waitUntil: "domcontentloaded", timeout: 30000 });

  // Wait for target element
  if (pageDef.id === "95d_mcp_consent") {
    const dir = locale === "ar" ? "rtl" : "ltr";
    await page.locator(`html[lang="${locale}"][dir="${dir}"] ${pageDef.waitFor}`).waitFor({ state: "visible" });
  } else if (pageDef.waitFor) {
    try {
      // Wait for any of the comma-separated selectors
      const selectors = pageDef.waitFor.split(",").map((s) => s.trim());
      await Promise.race(
        selectors.map((sel) =>
          page.locator(sel).first().waitFor({ state: "visible", timeout: 15000 })
        )
      );
    } catch {
      console.warn(`  WARNING: waitFor selector not found for ${pageDef.id}: ${pageDef.waitFor}`);
      // Continue anyway — page may still be usable
    }
  }

  // Execute actions
  if (pageDef.actions) {
    await executeActions(page, pageDef.actions, config.baseUrl);
  }

  // Baseline settling wait — guarantees at least 2s between the page reaching
  // its final state and the screenshot capture, so loading spinners, MUI
  // ripples, chart animations, AG Grid row entry transitions, and lazy-loaded
  // images all settle even when a page's `actions` list doesn't include an
  // explicit `wait`. Per-page `actions` may add additional waits on top.
  await page.waitForTimeout(2000);

  // Determine filename
  const filename = (pageDef.filenames[locale] || pageDef.id) + ".png";
  const fullPath = path.join(outputPath, filename);

  // Ensure output directory exists
  fs.mkdirSync(path.dirname(fullPath), { recursive: true });

  // Capture
  if (pageDef.clipSelector) {
    const el = page.locator(pageDef.clipSelector).first();
    await el.screenshot({ path: fullPath, type: "png" });
  } else {
    await page.screenshot({ path: fullPath, fullPage: false, type: "png" });
  }

  // Restore the auth cookie after the login-page screenshot so subsequent
  // captures are authenticated again.
  if (savedCookies) {
    await page.context().addCookies(savedCookies);
  }

  return true;
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

async function docsPage(browser: Browser, config: Config, locale?: string) {
  const context = await browser.newContext({
    locale,
    viewport: config.viewport,
    deviceScaleFactor: 2, // Retina-quality screenshots
    colorScheme: "light",
    serviceWorkers: "block",
  });
  // The synthetic consent page needs no external resources.
  const allowedOrigins = new Set(locale ? [DOCS_ORIGIN] : [DOCS_ORIGIN, "https://fonts.googleapis.com", "https://fonts.gstatic.com"]);
  await context.route("**/*", (route) =>
    allowedOrigins.has(new URL(route.request().url()).origin) ? route.continue() : route.abort()
  );
  const page = await context.newPage();
  // Playwright routing sees only the first URL in a redirect chain.
  const cdp = await context.newCDPSession(page);
  cdp.on("Fetch.requestPaused", ({ requestId, request }) => {
    if (locale && new URL(request.url).origin === DOCS_ORIGIN) {
      void cdp.send("Fetch.continueRequest", { requestId });
      return;
    }
    void cdp.send("Fetch.failRequest", { requestId, errorReason: "BlockedByClient" });
  });
  await cdp.send("Fetch.enable", {
    patterns: locale ? [{ urlPattern: "*" }] : [{ urlPattern: "*:8920/*" }, { urlPattern: "*:9443/*" }],
  });
  return { context, page };
}

async function main(): Promise<void> {
  const config = parseArgs();
  const root = getProjectRoot();

  console.log("Turbo EA Screenshot Capture");
  console.log("===========================");
  console.log(`Base URL:  ${config.baseUrl}`);
  console.log(`Locales:   ${config.locales.join(", ")}`);
  console.log(`Docs:      ${config.captureDocs}`);
  console.log(`Marketing: ${config.captureMarketing}`);
  if (config.only.length) console.log(`Only:      ${config.only.join(", ")}`);
  if (config.dryRun) console.log("DRY RUN — no screenshots will be saved.\n");
  console.log();

  // Filter pages by --only
  const filterPages = (pages: PageDef[]): PageDef[] => {
    if (!config.only.length) return pages;
    return pages.filter((p) =>
      config.only.some((prefix) => p.id.startsWith(prefix))
    );
  };

  let docPages = config.captureDocs ? filterPages(DOC_PAGES) : [];
  const mktPages = config.captureMarketing ? filterPages(MARKETING_PAGES) : [];
  const selected = [...docPages, ...mktPages];
  for (const prefix of config.only) {
    if (!selected.some((p) => p.id.startsWith(prefix))) {
      throw new Error(`No screenshot matches --only prefix "${prefix}"`);
    }
  }
  const totalCount =
    docPages.length * config.locales.length + mktPages.length;

  if (totalCount === 0) {
    throw new Error("Nothing to capture. Check your --only filter or --locale.");
  }

  console.log(`Planned: ${totalCount} screenshots\n`);

  if (config.dryRun) {
    for (const locale of config.locales) {
      for (const p of docPages) {
        const filename = (p.filenames[locale] || p.id) + ".png";
        console.log(`  [docs/${locale}] ${filename}  ←  ${p.route}`);
      }
    }
    for (const p of mktPages) {
      const filename = (p.filenames.en || p.id) + ".png";
      console.log(`  [marketing] ${filename}  ←  ${p.route}`);
    }
    return;
  }

  // Every real capture logs in and can change preferences, even without fixtures.
  if (process.env.BASE_URL !== DOCS_ORIGIN || process.env.TURBOEA_DOCS_FIXTURE_ORIGIN !== DOCS_ORIGIN) {
    throw new Error("Capture requires the isolated docs runner. Use scripts/docs/docker-docs.sh capture.");
  }
  const fixtureIds = new Set(["archimate_type_shape_picker", "archimate_shared_card_mapping", "archimate_type_colour_preview"]);
  const needsShapes = selected.some((p) => fixtureIds.has(p.id));
  const needsNative = selected.some((p) => p.route.includes("{{nativeId:"));
  const browser: Browser = await chromium.launch({ headless: true });
  try {
    let captured = 0;
    let skipped = 0;
    const consent = docPages.find((p) => p.id === "95d_mcp_consent");
    if (consent) {
      // Capture before signing in. Each context gets its own cookies and Accept-Language.
      for (const locale of config.locales) {
        const { page, context } = await docsPage(browser, config, locale);
        try {
          const output = path.join(root, "docs", "assets", "img", locale);
          if (!await capturePage(page, consent, output, {}, {}, {}, config, locale)) {
            throw new Error("Missing MCP consent capture for " + locale);
          }
          captured++;
        } finally {
          await context.close();
        }
      }
      docPages = docPages.filter((p) => p !== consent);
      if (!docPages.length && !mktPages.length) {
        console.log(`Captured: ${captured}, Skipped: 0`);
        return;
      }
    }
    const { page } = await docsPage(browser, config);
    // Login
    const { token, userId } = await login(page, config);

    if (needsNative || selected.some((p) => p.id.startsWith("archimate_") || p.id === "110_admin_archimate_viewpoints")) {
      const enabled = await page.request.patch(`${DOCS_ORIGIN}/api/v1/settings/archimate-enabled`, { data: { enabled: true }, maxRedirects: 0 });
      if (!enabled.ok()) throw new Error(`Docs module setup failed: ${enabled.status()} ${await enabled.text()}`);
    }
    if (needsShapes) {
      const response = await page.request.get(`${DOCS_ORIGIN}/api/v1/metamodel/archimate-ldv/scopes`, { maxRedirects: 0 });
      if (!response.ok()) throw new Error(`Docs scope lookup failed: ${response.status()}`);
      const scopes = await response.json() as Array<{ card_type_key: string; card_subtype_key: string | null; default_mapping_id: string | null }>;
      const scope = scopes.find((s) => s.card_type_key === "ITComponent" && s.card_subtype_key === "hardware");
      const setup = await page.request.patch(`${DOCS_ORIGIN}/api/v1/metamodel/types/ITComponent`, {
        data: { archimate_shape_choice: { subtype_key: "hardware", element_key: "Device", expected_default_mapping_id: scope?.default_mapping_id ?? null } },
        maxRedirects: 0,
      });
      if (!setup.ok()) throw new Error(`Docs shape setup failed: ${setup.status()} ${await setup.text()}`);
    }

    // Resolve card IDs from demo data
    const cardIds = await resolveCardIds(page, config, token);

    // Draft flows for the editor shots (only touched when a route asks).
    const draftIds = await resolveDraftIds(page, config, token, cardIds, selected);
    const namedIds = await resolveNamedIds(page, config, token, selected);
    if (needsNative) {
      for (const key of ["sync", "filtered"]) {
        if (selected.some((p) => p.route.includes(`{{nativeId:${key}}}`))) {
          namedIds[`nativeId:${key}`] = await nativeFixture(page, key === "filtered", cardIds.sampleApp);
        }
      }
    }
    if (cardIds.sampleApp) {
      const surveys = await resolveCostsLicensesSurvey(page, config, token, cardIds.sampleApp, userId, selected);
      for (const [key, id] of Object.entries(surveys)) namedIds[`surveyId:${key}`] = id;
    }

    // ── Documentation screenshots ──────────────────────────────────────
    for (const locale of config.locales) {
      if (!docPages.length) continue;

      console.log(`\n--- Documentation screenshots (${locale}) ---\n`);
      await switchLocale(page, config, token, userId, locale);

      // Reload to pick up locale change
      await page.goto(config.baseUrl, { waitUntil: "domcontentloaded" });
      await page.evaluate((t: string) => {
        sessionStorage.setItem("token", t);
      }, token);

      const outDir = path.join(root, "docs", "assets", "img", locale);

      for (const pageDef of docPages) {
        const filename = (pageDef.filenames[locale] || pageDef.id) + ".png";
        process.stdout.write(`  Capturing ${filename}...`);

        const capture = () => capturePage(
          page, pageDef, outDir, cardIds, draftIds, namedIds, config, locale
        );
        const ok = await (pageDef.fixture ? pageDef.fixture(page, config.baseUrl, capture) : capture());

        if (ok) {
          captured++;
          console.log(" done");
        } else {
          skipped++;
          console.log(" skipped");
        }
      }
    }

    // ── Marketing screenshots ──────────────────────────────────────────
    if (mktPages.length) {
      console.log("\n--- Marketing screenshots ---\n");

      // Marketing screenshots are always in English
      await switchLocale(page, config, token, userId, "en");
      await page.goto(config.baseUrl, { waitUntil: "domcontentloaded" });
      await page.evaluate((t: string) => {
        sessionStorage.setItem("token", t);
      }, token);

      const outDir = path.join(root, "marketing-site", "assets", "screenshots");

      for (const pageDef of mktPages) {
        const filename = (pageDef.filenames.en || pageDef.id) + ".png";
        process.stdout.write(`  Capturing ${filename}...`);

        const ok = await capturePage(
          page, pageDef, outDir, cardIds, draftIds, namedIds, config, "en"
        );

        if (ok) {
          captured++;
          console.log(" done");
        } else {
          skipped++;
          console.log(" skipped");
        }
      }
    }

    console.log(`\nCaptured: ${captured}, Skipped: ${skipped}`);
    if (skipped) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("Fatal error:", err);
  process.exit(1);
});
