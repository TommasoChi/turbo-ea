import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { tsImport } from "tsx/esm/api";

const origin = "http://tea-docs-nginx:8080";
const isolated = { BASE_URL: origin, TURBOEA_DOCS_FIXTURE_ORIGIN: origin };
const locales = ["en", "de", "fr", "es", "it", "pt", "zh", "ru", "da", "ar"];
const nativeShots = ["116_archimate_sync_review", "117_archimate_sync_confirm", "118_archimate_object_style", "119_archimate_relationship_name", "120_archimate_filtered_view"];

// Drive the CLI with two demo pages and a local Playwright stand-in. Real output files
// and process exit codes exercise the same contract as the isolated capture container.
function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), "tea-capture-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  writeFileSync(join(root, "VERSION"), "test");
  writeFileSync(join(root, "package.json"), '{"type":"module"}');
  copyFileSync(new URL("./capture.ts", import.meta.url), join(root, "capture.ts"));
  writeFileSync(join(root, "pages.js"), `
    export const LOCALES = ${JSON.stringify(locales)};
    export const DOC_PAGES = [
      { id: "95d_mcp_consent", route: process.env.CONSENT_ROUTE || "/mcp/fixture/start", waitFor: 'main button[value="allow"]', filenames: {} },
      { id: "01_ok", route: "/ok", filenames: { de: "01_gut" } },
      { id: "02_missing", route: "/cards/{{cardId:absent}}", filenames: {} },
      { id: "archimate_create_version", route: "/admin/architectureStudio", filenames: {} },
      { id: "archimate_catalog_preview", route: "/admin/metamodel?tab=architectureStudio", filenames: {} },
      { id: "archimate_type_shape_picker", route: "/shape", filenames: {} },
      { id: "archimate_shared_card_mapping", route: "/mapping", filenames: {} },
      { id: "archimate_type_colour_preview", route: "/colour", filenames: {} },
      ...${JSON.stringify(nativeShots)}.map(id => ({ id, route: "/admin/architectureStudio/{{nativeId:" + (id.startsWith("120_") ? "filtered" : "sync") + "}}", filenames: {} })),
    ];
    export const MARKETING_PAGES = [{ id: "03_marketing", route: "/marketing", filenames: {} }], CARD_LOOKUPS = process.env.DOCS_SAMPLE_ID ? { sampleApp: { type: "Application", name: "ERP" } } : {}, DIAGRAM_LOOKUPS = {},
      RISK_LOOKUPS = {}, BOOKMARK_LOOKUPS = {};
  `);
  const lib = join(root, "node_modules", "playwright");
  mkdirSync(lib, { recursive: true });
  writeFileSync(join(lib, "package.json"), '{"type":"module","main":"index.js"}');
  writeFileSync(join(lib, "index.js"), `
    import { writeFileSync, appendFileSync } from "node:fs";
    const record = (method, url, options) => { if (url.includes("archimate-enabled") || url.includes("archimate-ldv/scopes") || url.includes("metamodel/types/ITComponent") || url.endsWith("/diagrams") || url.includes("/cards")) appendFileSync("fixture.log", JSON.stringify({ method, url, options }) + "\\n"); };
    const ok = { ok: () => true };
    function checkRequest(url, options) {
      if (new URL(url).origin !== "${origin}" || options.maxRedirects !== 0) throw new Error("Unrestricted API request");
    }
    const page = {
      request: {
        post: (url, options) => {
          checkRequest(url, options);
          record("post", url, options);
          if (url.endsWith("/cards") || url.endsWith("/diagrams")) return { ...ok, json: () => ({ id: "11111111-1111-4111-8111-111111111111", name: options.data.name }) };
          appendFileSync("login.log", "login\\n");
          return { ...ok, json: () => ({ access_token: "test" }) };
        },
        delete: (url, options) => { checkRequest(url, options); record("delete", url, options); return ok; },
        get: (url, options) => {
          checkRequest(url, options);
          if (url.includes("/cards?")) return { ...ok, json: () => [{ id: process.env.DOCS_SAMPLE_ID }] };
          record("get", url, options);
          return { ...ok, json: () => url.includes("archimate-ldv/scopes") ? [{ card_type_key: "ITComponent", card_subtype_key: "hardware", default_mapping_id: "old" }] : ({ id: "user" }) };
        },
        patch: (url, options) => { checkRequest(url, options); record("patch", url, options); return ok; },
      },
      goto(url) { if (new URL(url).origin !== "${origin}") throw new Error("Wrong target"); }, evaluate() {}, setViewportSize() {}, waitForTimeout() {},
      screenshot: ({ path }) => writeFileSync(path, "fresh"),
    };
    export const chromium = { launch: () => (appendFileSync("launch.log", "launch\\n"), {
      newContext: ({ locale, serviceWorkers }) => ({
        close() {},
        newPage: () => locale ? {
          ...page,
          goto(url) {
            if (serviceWorkers !== "block" || url !== "${origin}/mcp/fixture/start") throw new Error("Wrong consent target");
            appendFileSync("consent.log", locale + "\\n");
          },
          locator(selector) {
            const dir = locale === "ar" ? "rtl" : "ltr";
            return { waitFor() {
              if (selector !== 'html[lang="' + locale + '"][dir="' + dir + '"] main button[value="allow"]') throw new Error("Wrong consent state");
            } };
          },
        } : page,
        newCDPSession: () => ({
          on(event, handler) {
            if (event === "Fetch.requestPaused") this.pause = handler;
          },
          send(method, options) {
            if (method === "Fetch.enable") {
              writeFileSync("blocked.json", JSON.stringify(options.patterns.map(({ urlPattern }) => urlPattern)));
              if (locale && !options.patterns.some(({ urlPattern }) => urlPattern === "*")) {
                throw new Error("Consent must check every redirect");
              }
              this.pause({ requestId: "redirect", request: { url: "https://other.invalid/" } });
            }
            if (method === "Fetch.failRequest") {
              if (locale) appendFileSync("denied.log", locale + ":" + options.errorReason + "\\n");
              else writeFileSync("denied.json", JSON.stringify(options));
            }
          },
        }),
        async route(pattern, handle) {
          for (const url of ["${origin}/", "http://localhost:8920/", "http://127.0.0.1:8920/", "http://host.docker.internal:18920/"]) {
            const action = await handle({ request: () => ({ url: () => url }), continue: () => "allow", abort: () => "deny" });
            if (action !== (url.startsWith("${origin}/") ? "allow" : "deny")) throw new Error("Unexpected route for " + url);
          }
        },
      }), close() {},
    }) };
  `);
  function runWithEnv(env, ...args) {
    const result = spawnSync(process.execPath, ["--import", import.meta.resolve("tsx"), "capture.ts", ...args],
      { cwd: root, encoding: "utf8", env: { ...process.env, ...env } });
    assert.ifError(result.error);
    return { status: result.status, log: result.stdout + result.stderr };
  }
  const run = (...args) => runWithEnv(isolated, ...args);
  return { run, runWithEnv, root, image: (locale, name) => join(root, "docs", "assets", "img", locale, name + ".png") };
}

test("consent rejects an external starting address", (t) => {
  const { root, runWithEnv } = fixture(t);
  const external = runWithEnv({ ...isolated, CONSENT_ROUTE: "https://other.invalid/" }, "--only", "95d");
  assert.equal(external.status, 1, external.log);
  assert.throws(() => readFileSync(join(root, "consent.log")));
});

test("consent checks redirects in a fresh anonymous browser for each language", (t) => {
  const { root, run, image } = fixture(t);
  const { status, log } = run("--only", "95d");
  assert.equal(status, 0, log);
  assert.throws(() => readFileSync(join(root, "login.log")));
  assert.deepEqual(readFileSync(join(root, "consent.log"), "utf8").trim().split("\n"), locales);
  for (const locale of locales) assert.equal(readFileSync(image(locale, "95d_mcp_consent"), "utf8"), "fresh");
  assert.deepEqual(readFileSync(join(root, "denied.log"), "utf8").trim().split("\n"), locales.map((locale) => locale + ":BlockedByClient"));
});

test("a targeted capture writes the selected screenshot in all ten locales", (t) => {
  const { run, image } = fixture(t);
  const { status, log } = run("--only", "01");
  assert.equal(status, 0, log);
  for (const locale of locales) {
    assert.equal(readFileSync(image(locale, locale === "de" ? "01_gut" : "01_ok"), "utf8"), "fresh");
  }
});

test("a skipped request fails the capture even alongside successes and an old PNG", (t) => {
  const { run, image } = fixture(t);
  const stale = image("en", "02_missing");
  mkdirSync(dirname(stale), { recursive: true });
  writeFileSync(stale, "old");
  const { status, log } = run("--only", "01,02");
  assert.equal(status, 1, log);
  assert.match(log, /02_missing/);
  assert.equal(readFileSync(stale, "utf8"), "old");
  assert.equal(readFileSync(image("ar", "01_ok"), "utf8"), "fresh");
});

test("empty or unmatched ID prefixes fail before capture", (t) => {
  const { run } = fixture(t);
  for (const filter of ["", "01,", "missing", "01,missing"]) {
    const { status, log } = run("--dry-run", "--only", filter);
    assert.equal(status, 1, `filter ${JSON.stringify(filter)}\n${log}`);
    assert.match(log, /--only/);
  }
});


test("protected captures reject absent or blank fixture origins before browser launch", (t) => {
  const { runWithEnv, root, image } = fixture(t);
  for (const id of ["archimate_type_shape_picker", "archimate_shared_card_mapping", "archimate_type_colour_preview"]) {
    for (const marker of [undefined, "", "   "]) {
      const args = ["--only", id, "--locale", "en"];
      const result = runWithEnv({ ...isolated, TURBOEA_DOCS_FIXTURE_ORIGIN: marker }, ...args);
      assert.equal(result.status, 1, `${id} marker ${JSON.stringify(marker)}\n${result.log}`);
      for (const file of ["launch.log", "login.log", "fixture.log"]) assert.throws(() => readFileSync(join(root, file)));
      assert.throws(() => readFileSync(image("en", id)));
      assert.equal(runWithEnv({ ...isolated, TURBOEA_DOCS_FIXTURE_ORIGIN: marker }, "--dry-run", ...args).status, 0);
    }
  }
});

test("the native captures resolve selectors for both flat and nested translation keys", async () => {
  const { DOC_PAGES } = await tsImport("./pages.ts", import.meta.url);
  for (const id of nativeShots) {
    const definition = DOC_PAGES.find(page => page.id === id);
    assert.match(definition.route, /\{\{nativeId:/);
    const checks = definition.actions.filter(action => action.type === "requireVisible");
    assert.ok(checks.length > 0, id);
    for (const check of checks) assert.ok(check.selector.trim(), id);
  }
});

test("native editor captures fail before login without the docs runner", (t) => {
  const { runWithEnv, root } = fixture(t);
  for (const id of nativeShots) {
    const result = runWithEnv({ ...isolated, TURBOEA_DOCS_FIXTURE_ORIGIN: "" }, "--only", id, "--locale", "en");
    assert.equal(result.status, 1, result.log);
    assert.match(result.log, /requires the isolated docs runner/);
    assert.throws(() => readFileSync(join(root, "launch.log")));
  }
});

test("standalone version screenshots enable ArchiMate without changing a shape or creating a diagram", (t) => {
  for (const id of ["archimate_create_version", "archimate_catalog_preview"]) {
    const { runWithEnv, root } = fixture(t);
    const result = runWithEnv(isolated, "--only", id, "--locale", "en");
    assert.equal(result.status, 0, result.log);
    const calls = readFileSync(join(root, "fixture.log"), "utf8").trim().split("\n").map(JSON.parse);
    assert.deepEqual(calls.map(call => call.url), [origin + "/api/v1/settings/archimate-enabled"]);
  }
});

test("shape fixture writes only for the matching isolated runner origin", (t) => {
  const { runWithEnv, root } = fixture(t);
  const args = ["--only", "archimate_type_shape_picker", "--locale", "en"];
  let result = runWithEnv(isolated, "--only", "01", "--locale", "en");
  assert.equal(result.status, 0, result.log);
  assert.throws(() => readFileSync(join(root, "fixture.log")));
  result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: "http://localhost:8920", BASE_URL: "http://localhost:8920" }, ...args);
  assert.equal(result.status, 1, result.log);
  assert.throws(() => readFileSync(join(root, "fixture.log")));
  result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: "http://host.docker.internal:18920", BASE_URL: "http://host.docker.internal:18921" }, ...args);
  assert.equal(result.status, 1, result.log);
  assert.throws(() => readFileSync(join(root, "fixture.log")));
  for (const origin of ["http://host.docker.internal", "http://host.docker.internal:8920", "http://host.docker.internal:8930", "http://host.docker.internal:5433", "http://host.docker.internal:9443", "http://host.docker.internal:9444", "http://host.docker.internal:18930", "http://host.docker.internal:18444", "http://host.docker.internal:8000", "http://host.docker.internal:8001", "http://host.docker.internal:4173", "http://host.docker.internal:5173", "http://host.docker.internal:19000", "http://host.docker.internal:19999", "http://host.docker.internal:1023"]) {
    result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: origin, BASE_URL: origin }, ...args);
    assert.equal(result.status, 1, `${origin}\n${result.log}`);
    assert.throws(() => readFileSync(join(root, "fixture.log")));
  }
  result = runWithEnv(isolated, ...args);
  assert.equal(result.status, 0, result.log);
  const calls = readFileSync(join(root, "fixture.log"), "utf8").trim().split("\n").map(JSON.parse);
  assert.equal(calls.length, 3);
  assert.ok(calls.every((call) => call.options.maxRedirects === 0));
  assert.equal(calls[2].options.data.archimate_shape_choice.expected_default_mapping_id, "old");
});

test("docs and marketing refuse missing or overridden targets before launching Chromium", (t) => {
  const { root, runWithEnv } = fixture(t);
  for (const mode of ["--docs", "--marketing"]) {
    for (const target of [undefined, "", "http://localhost:8920", "http://127.0.0.1:08920",
      "http://host.docker.internal:18920", "http://tea-docs-nginx:8920", origin + "@localhost:8920"]) {
      const result = runWithEnv({ BASE_URL: target, TURBOEA_DOCS_FIXTURE_ORIGIN: target }, mode, "--only", mode === "--docs" ? "01" : "03");
      assert.equal(result.status, 1, result.log);
    }
  }
  for (const args of [["--base-url", origin], ["--base-url=http://localhost:8920"]]) {
    const result = runWithEnv(isolated, ...args, "--only", "01");
    assert.equal(result.status, 1, result.log);
    assert.match(result.log, /--base-url/);
  }
  for (const key of ["BASE_URL", "TURBOEA_DOCS_FIXTURE_ORIGIN"]) {
    const result = runWithEnv({ ...isolated, [key]: "http://localhost:8920" }, "--only", "01");
    assert.equal(result.status, 1, result.log);
  }
  for (const file of ["launch.log", "login.log", "fixture.log"]) assert.throws(() => readFileSync(join(root, file)));
  const preview = runWithEnv({ BASE_URL: undefined, TURBOEA_DOCS_FIXTURE_ORIGIN: undefined }, "--dry-run", "--all");
  assert.equal(preview.status, 0, preview.log);
  assert.throws(() => readFileSync(join(root, "launch.log")));
  const marketing = runWithEnv(isolated, "--marketing");
  assert.equal(marketing.status, 0, marketing.log);
  const blocked = JSON.parse(readFileSync(join(root, "blocked.json"), "utf8"));
  assert.ok(blocked.includes("*:8920/*"));
  assert.ok(blocked.includes("*:9443/*"));
  assert.deepEqual(JSON.parse(readFileSync(join(root, "denied.json"), "utf8")), {
    requestId: "redirect", errorReason: "BlockedByClient",
  });
});

test("the wrapper runs the browser on the docs network and discards inherited Compose settings", (t) => {
  const root = mkdtempSync(join(tmpdir(), "tea-docs-stack-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, "scripts", "docs"), { recursive: true });
  for (const file of ["docker-compose.yml", "scripts/docs/docker-compose.docs.yml", "scripts/docs/docker-docs.sh"]) {
    copyFileSync(new URL("../../" + file, import.meta.url), join(root, file));
  }
  writeFileSync(join(root, "docker"), `#!/bin/bash
if [[ $1 == compose ]]; then
  [[ -z "$COMPOSE_FILE$COMPOSE_PROJECT_NAME$COMPOSE_PROFILES$COMPOSE_ENV_FILES" ]] || exit 81
  [[ -z "$POSTGRES_HOST$RESET_DB$SEED_DEMO" ]] || exit 82
  [[ $TURBO_EA_PUBLIC_URL == "${origin}" && $ALLOWED_ORIGINS == "${origin}" ]] || exit 83
fi
echo "$*" >> calls.log
`, { mode: 0o755 });
  const runWrapper = (env, args = ["--only", "01"]) => spawnSync("bash", ["-c", 'PATH="$PWD:/usr/bin:/bin" bash scripts/docs/docker-docs.sh capture "$@"', "_", ...args], {
    cwd: root, encoding: "utf8", timeout: 30000,
    env: { ...process.env, COMPOSE_FILE: "other.yml", COMPOSE_PROJECT_NAME: "other", COMPOSE_PROFILES: "ai",
      COMPOSE_ENV_FILES: "other.env", POSTGRES_HOST: "example.invalid", RESET_DB: "true", SEED_DEMO: "false",
      DOCS_HOST_PORT: "18920", DOCS_TLS_PORT: "18443", TURBO_EA_PUBLIC_URL: "http://localhost:8920",
      BASE_URL: undefined, TURBOEA_DOCS_FIXTURE_ORIGIN: undefined, ...env },
  });
  for (const env of [
    { BASE_URL: "http://localhost:8920" },
    { TURBOEA_DOCS_FIXTURE_ORIGIN: "http://localhost:8920" },
    { DOCS_HOST_PORT: "08920" },
    { DOCS_TLS_PORT: "8920" },
    { DOCS_HOST_PORT: "5440" },
  ]) {
    const rejected = runWrapper(env);
    assert.ifError(rejected.error);
    assert.notEqual(rejected.status, 0);
    assert.throws(() => readFileSync(join(root, "calls.log")));
  }
  const result = runWrapper({});
  assert.ifError(result.error);
  assert.equal(result.status, 0, result.stdout + result.stderr);
  const calls = readFileSync(join(root, "calls.log"), "utf8");
  assert.match(calls, /compose -p tea-docs .* up -d/);
  assert.match(calls, /run .*--network tea-docs_default/);
  assert.ok(calls.includes("BASE_URL=" + origin));
  assert.ok(calls.includes("TURBOEA_DOCS_FIXTURE_ORIGIN=" + origin));
  assert.doesNotMatch(calls, /--profile mcp/);
  for (const args of [[], ["--only", "95d"], ["--only", "01,95"]]) {
    writeFileSync(join(root, "calls.log"), "");
    const check = runWrapper({}, args);
    assert.equal(check.status, 0, check.stdout + check.stderr);
    const selected = readFileSync(join(root, "calls.log"), "utf8");
    assert.match(selected, /--profile mcp up -d/);
    assert.match(selected, /--profile mcp down -v/);
  }
  assert.doesNotMatch(calls, /host\.docker\.internal|:8920/);
});

test("the filtered screenshot retains the sample and deletes only its disposable card", (t) => {
  const { runWithEnv, root } = fixture(t);
  const sample = "22222222-2222-4222-8222-222222222222";
  const result = runWithEnv({ ...isolated, DOCS_SAMPLE_ID: sample }, "--only", "120_", "--locale", "en");
  assert.equal(result.status, 0, result.log);
  const calls = readFileSync(join(root, "fixture.log"), "utf8").trim().split("\n").map(JSON.parse);
  assert.deepEqual(calls.map(c => [c.method, c.url.slice(origin.length)]), [
    ["patch", "/api/v1/settings/archimate-enabled"], ["post", "/api/v1/cards"],
    ["post", "/api/v1/diagrams"], ["delete", "/api/v1/cards/11111111-1111-4111-8111-111111111111"],
  ]);
  assert.ok(calls.every(c => c.url.startsWith(origin + "/") && c.options.maxRedirects === 0));
  assert.match(calls[2].options.data.data.xml, /11111111-1111-4111-8111-111111111111/);
  assert.ok(calls[2].options.data.data.xml.includes(sample));
});

test("demo catalogues and dense graph are local, read-only and removed after capture errors", async () => {
  const { DOC_PAGES } = await tsImport("./pages.ts", import.meta.url);
  for (const [id, endpoint, expected] of [
    ["38_metamodel_graph", "/metamodel/relation-types?include_hidden=true", json => json.length === 18],
    ["93_admin_extensions_store", "/admin/extensions/store/catalog", json => json.configured],
    ["93a_admin_extensions_installed", "/admin/extensions/store/catalog", json => !json.configured],
    ["93a_admin_extensions_installed", "/admin/extensions", json => json[0].status === "installed"],
    ["93b_update_all", "/admin/extensions/store/catalog", json => json.items.some(item => item.update_available)],
    ["93a_admin_extensions_installed", "/admin/extensions/instance", json => json.instance_id === "TEA-0123-4567-89AR"],
    ["93c_publisher_confirmation", "/admin/extensions/community/catalog", json =>
      json.in_app_trust && /^[a-f0-9]{4}( [a-f0-9]{4}){15}$/.test(json.items[0].publisher_key_fingerprint)],
  ]) {
    const def = DOC_PAGES.find(entry => entry.id === id);
    assert.equal(typeof def?.fixture, "function", id);
    let matcher, handler;
    const page = {
      route(pattern, callback) { matcher = pattern; handler = callback; },
      unroute(pattern, callback) {
        assert.equal(pattern, matcher);
        assert.equal(callback, handler);
        handler = undefined;
      },
    };
    await assert.rejects(def.fixture(page, origin, async () => {
      const url = new URL("/api/v1" + endpoint, origin);
      assert.ok(matcher(url));
      assert.ok(!matcher(new URL(url.pathname + url.search, "https://example.invalid")));
      assert.ok(!matcher(new URL("/api/v1/users/me", origin)));
      const route = {
        request: () => ({ url: () => url.href, method: () => "GET" }),
        fulfill: ({ json }) => assert.ok(expected(json), id),
      };
      await handler(route);
      let blocked = false;
      await handler({ ...route, request: () => ({ url: () => url.href, method: () => "POST" }), abort: () => { blocked = true; } });
      assert.ok(blocked);
      throw new Error("capture failed");
    }), /capture failed/);
    assert.equal(handler, undefined);
  }
});
