import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import i18n from "@/i18n";
import en from "@/i18n/locales/en/nav.json";
import { itSourceScan } from "@/test/sourceScan";

import {
  MAX_SUBJECT_LENGTH,
  ROUTE_TITLES,
  UNTITLED_ROUTES,
  composeTitle,
  titleKeyForPath,
} from "./pageTitle";

const APP = "Turbo EA";

function appSource(): string {
  return fs.readFileSync(path.resolve(__dirname, "../App.tsx"), "utf-8");
}

/**
 * A `<Route>`'s `path`, wherever it sits among the tag's attributes and on
 * whichever line — `<Route path="/x"`, `<Route\n  path="/x"`, or
 * `<Route index\n  path="/x"`. `[^>]` keeps a match inside one tag; a `path`
 * written after an `element={<X />}` is still missed, so keep `path` first.
 */
const ROUTE_PATH = /<Route\s[^>]*?\bpath="([^"]+)"/g;

describe("titleKeyForPath", () => {
  it("navigation hierarchy gives Customer Journey an exact canonical route title", () => {
    expect(ROUTE_TITLES).toContainEqual({
      path: "/business-architecture/customer-journey",
      titleKey: "customerJourney",
    });
    expect(titleKeyForPath("/business-architecture/customer-journey")).toBe("customerJourney");
    expect(i18n.t("customerJourney", { lng: "en", ns: "nav" })).toBe("Customer Journey");
  });
  it("resolves a concrete path", () => {
    expect(titleKeyForPath("/inventory")).toBe("inventory");
    expect(titleKeyForPath("/cards/abc-123")).toBe("pageTitles.card");
  });

  it("titles the Building cost report from the nav namespace", () => {
    const key = titleKeyForPath("/reports/build-cost");
    expect(key).toBe("reports.buildCost");
    expect(i18n.t(key!, { lng: "en", ns: "nav" })).toBe("Building Cost");
  });

  it("titles both ArchiMate sandbox routes from the archimate namespace", () => {
    for (const p of ["/admin/architectureStudio", "/admin/architectureStudio/abc"]) {
      const key = titleKeyForPath(p);
      expect(key).toBe("archimate:sandbox.title");
      // DocumentTitle resolves it with t = useTranslation("nav").t
      expect(i18n.t(key!, { lng: "en", ns: "nav" })).toBe("Architecture Studio");
    }
  });

  it("prefers the more specific pattern", () => {
    expect(titleKeyForPath("/diagrams/abc")).toBe("diagrams");
    expect(titleKeyForPath("/diagrams/abc/edit")).toBe("diagrams");
    expect(titleKeyForPath("/ea-delivery/soaw/abc")).toBe("pageTitles.soaw");
    expect(titleKeyForPath("/ea-delivery/adr/abc/preview")).toBe("pageTitles.decision");
    expect(titleKeyForPath("/turbolens/assessments/abc")).toBe("turbolens.assessments");
    expect(titleKeyForPath("/grc/risks/abc")).toBe("pageTitles.risk");
  });

  it("titles the Automations templates page like the rest of Automations", () => {
    expect(titleKeyForPath("/admin/automations/templates")).toBe("admin.automations");
  });

  it("returns undefined for a route that is bare on purpose", () => {
    expect(titleKeyForPath("/")).toBeUndefined();
    expect(titleKeyForPath("/auth/reset-password")).toBeUndefined();
    expect(titleKeyForPath("/portal/acme")).toBeUndefined();
    expect(titleKeyForPath("/embed/diagram/acme")).toBeUndefined();
    expect(titleKeyForPath("/admin/eol")).toBeUndefined();
    expect(titleKeyForPath("/nonsense")).toBeUndefined();
  });
});

describe("composeTitle", () => {
  it("puts the subject in front of the app title", () => {
    expect(composeTitle("SAP S/4HANA", APP)).toBe("SAP S/4HANA | Turbo EA");
  });

  it("leaves the app title alone when there is no subject", () => {
    expect(composeTitle(null, APP)).toBe(APP);
    expect(composeTitle(undefined, APP)).toBe(APP);
    expect(composeTitle("", APP)).toBe(APP);
    expect(composeTitle("   ", APP)).toBe(APP);
    expect(composeTitle([], APP)).toBe(APP);
    expect(composeTitle(["", null as unknown as string], APP)).toBe(APP);
  });

  it("joins a multi-part subject with a middle dot", () => {
    expect(composeTitle(["GRC", "Risk"], APP)).toBe("GRC · Risk | Turbo EA");
    // A page that has a name but no active section, and vice versa.
    expect(composeTitle(["Apollo", ""], APP)).toBe("Apollo | Turbo EA");
    expect(composeTitle(["", "Store"], APP)).toBe("Store | Turbo EA");
  });

  it("does not say the same thing twice", () => {
    // `/todos` on its default tab: the route label and the tab share a name.
    expect(composeTitle(["Todos", "Todos"], APP)).toBe("Todos | Turbo EA");
  });

  it("honours a customised application title", () => {
    expect(composeTitle("Inventory", "Acme EA")).toBe("Inventory | Acme EA");
  });

  it("never repeats the app title", () => {
    // An admin who named the instance «TurboLens» browsing /turbolens.
    expect(composeTitle("TurboLens", "TurboLens")).toBe("TurboLens");
  });

  it("survives an empty app title", () => {
    expect(composeTitle("Inventory", "")).toBe("Inventory");
    expect(composeTitle("", "")).toBe("");
  });

  it("clamps a long subject so the app title stays visible", () => {
    const long = "A".repeat(200);
    const out = composeTitle(long, APP);
    expect(out.endsWith(" | Turbo EA")).toBe(true);
    expect(out).toContain("…");
    expect(Array.from(out.replace(" | Turbo EA", "")).length).toBe(MAX_SUBJECT_LENGTH);
  });

  it("does not cut a clamped subject through a surrogate pair", () => {
    const out = composeTitle("🚀".repeat(80), APP);
    const subject = out.replace(" | Turbo EA", "");
    // Emoji are surrogate pairs by nature; what must never appear is a LONE
    // surrogate, which is what slicing by UTF-16 unit would leave behind.
    const loneSurrogate =
      /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
    expect(subject).not.toMatch(loneSurrogate);
    expect(subject.endsWith("…")).toBe(true);
    expect(Array.from(subject).length).toBe(MAX_SUBJECT_LENGTH);
  });

  it("keeps the same structure in an RTL locale", () => {
    // No bidi control characters: they would leak into copied bookmark titles.
    const out = composeTitle(["الحوكمة", "المخاطر"], "تيربو");
    expect(out).toBe("الحوكمة · المخاطر | تيربو");
    expect(out).not.toMatch(/[‎‏\u202A-\u202E\u2066-\u2069]/);
  });
});

/** Does the title key resolve to a real string (`ns:key` is looked up in that namespace)? */
function titleKeyResolves(titleKey: string, navKeys: Record<string, string>): boolean {
  return titleKey.includes(":")
    ? i18n.exists(titleKey, { lng: "en", ns: "nav" })
    : typeof navKeys[titleKey] === "string" && navKeys[titleKey].length > 0;
}

describe("ROUTE_PATH", () => {
  it("finds a path on the tag's line, on a later line, or after another attribute", () => {
    const src = [
      '<Route path="/a" element={<A />} />',
      "<Route",
      '  path="/b"',
      "  element={<B />}",
      "/>",
      '<Route caseSensitive\n  path="/c" element={<C />} />',
      '<Route index element={<D />} />',
      '<RouteGuard path="/e" />',
    ].join("\n");
    expect([...src.matchAll(ROUTE_PATH)].map((m) => m[1])).toEqual(["/a", "/b", "/c"]);
  });
});

describe("parity", () => {
  /**
   * Every route declared in `App.tsx` — the authenticated table AND the
   * public/unauthenticated blocks — has to be either titled or explicitly
   * listed as bare. A new route added without a decision fails here rather
   * than silently shipping a tab that just repeats the app title.
   */
  itSourceScan("covers every route in App.tsx", () => {
    const declared = new Set(
      [...appSource().matchAll(ROUTE_PATH)].map((m) => m[1]),
    );
    expect(declared.size).toBeGreaterThan(50);

    const known = new Set([...ROUTE_TITLES.map((r) => r.path), ...UNTITLED_ROUTES]);
    const unreviewed = [...declared].filter((p) => !known.has(p));
    expect(unreviewed).toEqual([]);
  });

  itSourceScan("has no stale entries pointing at routes that no longer exist", () => {
    const declared = new Set(
      [...appSource().matchAll(ROUTE_PATH)].map((m) => m[1]),
    );
    const stale = [...ROUTE_TITLES.map((r) => r.path), ...UNTITLED_ROUTES].filter(
      (p) => !declared.has(p),
    );
    expect(stale).toEqual([]);
  });

  it("never titles and un-titles the same route", () => {
    const titled = new Set(ROUTE_TITLES.map((r) => r.path));
    expect(UNTITLED_ROUTES.filter((p) => titled.has(p))).toEqual([]);
  });

  /**
   * i18next renders an unknown key as the key itself, so a typo would ship a
   * tab reading «pageTitles.crad | Turbo EA» with nothing to catch it.
   */
  it("only names keys the nav namespace (or the namespace they are prefixed with) defines", () => {
    const keys = en as Record<string, string>;
    for (const { path: routePath, titleKey } of ROUTE_TITLES) {
      expect(titleKeyResolves(titleKey, keys), `${routePath} names unknown title key "${titleKey}"`).toBe(true);
    }
  });

  // i18n.t() of a missing prefixed key answers with the key minus its prefix, which looks like a
  // translation: the guard above must use exists(), and must be able to fail.
  it("rejects a mistyped title key, prefixed or not", () => {
    const keys = en as Record<string, string>;
    expect(i18n.exists("archimate:nope.nope", { lng: "en", ns: "nav" })).toBe(false);
    expect(titleKeyResolves("archimate:sandbox.titel", keys)).toBe(false);
    expect(titleKeyResolves("archimate:sandbox.title", keys)).toBe(true);
    expect(titleKeyResolves("pageTitles.crad", keys)).toBe(false);
    expect(titleKeyResolves("pageTitles.card", keys)).toBe(true);
  });
});
