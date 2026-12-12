import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { tsImport } from "tsx/esm/api";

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
      { id: "01_ok", route: "/ok", filenames: { de: "01_gut" } },
      { id: "02_missing", route: "/cards/{{cardId:absent}}", filenames: {} },
      { id: "archimate_type_shape_picker", route: "/shape", filenames: {} },
      { id: "archimate_shared_card_mapping", route: "/mapping", filenames: {} },
      { id: "archimate_type_colour_preview", route: "/colour", filenames: {} },
      ...${JSON.stringify(nativeShots)}.map(id => ({ id, route: "/admin/architectureStudio/{{nativeId:" + (id.startsWith("120_") ? "filtered" : "sync") + "}}", filenames: {} })),
    ];
    export const MARKETING_PAGES = [], CARD_LOOKUPS = process.env.DOCS_SAMPLE_ID ? { sampleApp: { type: "Application", name: "ERP" } } : {}, DIAGRAM_LOOKUPS = {},
      RISK_LOOKUPS = {}, BOOKMARK_LOOKUPS = {};
  `);
  const lib = join(root, "node_modules", "playwright");
  mkdirSync(lib, { recursive: true });
  writeFileSync(join(lib, "package.json"), '{"type":"module","main":"index.js"}');
  writeFileSync(join(lib, "index.js"), `
    import { writeFileSync, appendFileSync } from "node:fs";
    const record = (method, url, options) => { if (url.includes("archimate-enabled") || url.includes("archimate-ldv/scopes") || url.includes("metamodel/types/ITComponent") || url.endsWith("/diagrams") || url.includes("/cards")) appendFileSync("fixture.log", JSON.stringify({ method, url, options }) + "\\n"); };
    const ok = { ok: () => true };
    const page = {
      request: {
        post: (url, options) => {
          record("post", url, options);
          if (url.endsWith("/cards") || url.endsWith("/diagrams")) return { ...ok, json: () => ({ id: "11111111-1111-4111-8111-111111111111", name: options.data.name }) };
          appendFileSync("login.log", "login\\n");
          return { ...ok, json: () => ({ access_token: "test" }) };
        },
        delete: (url, options) => { record("delete", url, options); return ok; },
        get: (url, options) => {
          if (url.includes("/cards?")) return { ...ok, json: () => [{ id: process.env.DOCS_SAMPLE_ID }] };
          record("get", url, options);
          return { ...ok, json: () => url.includes("archimate-ldv/scopes") ? [{ card_type_key: "ITComponent", card_subtype_key: "hardware", default_mapping_id: "old" }] : ({ id: "user" }) };
        },
        patch: (url, options) => { record("patch", url, options); return ok; },
      },
      goto() {}, evaluate() {}, setViewportSize() {}, waitForTimeout() {},
      screenshot: ({ path }) => writeFileSync(path, "fresh"),
    };
    export const chromium = { launch: () => (appendFileSync("launch.log", "launch\\n"), {
      newContext: () => ({ newPage: () => page }), close() {},
    }) };
  `);
  function runWithEnv(env, ...args) {
    const result = spawnSync(process.execPath, ["--import", import.meta.resolve("tsx"), "capture.ts", ...args],
      { cwd: root, encoding: "utf8", env: { ...process.env, ...env } });
    assert.ifError(result.error);
    return { status: result.status, log: result.stdout + result.stderr };
  }
  const run = (...args) => runWithEnv({}, ...args);
  return { run, runWithEnv, root, image: (locale, name) => join(root, "docs", "assets", "img", locale, name + ".png") };
}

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
      const result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: marker }, ...args);
      assert.equal(result.status, 1, `${id} marker ${JSON.stringify(marker)}\n${result.log}`);
      for (const file of ["launch.log", "login.log", "fixture.log"]) assert.throws(() => readFileSync(join(root, file)));
      assert.throws(() => readFileSync(image("en", id)));
      assert.equal(runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: marker }, "--dry-run", ...args).status, 0);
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
    const result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: "" }, "--only", id, "--locale", "en");
    assert.equal(result.status, 1, result.log);
    assert.match(result.log, /fixture origin is required/);
    assert.throws(() => readFileSync(join(root, "launch.log")));
  }
});

test("shape fixture writes only for the matching isolated runner origin", (t) => {
  const { runWithEnv, root } = fixture(t);
  const args = ["--only", "archimate_type_shape_picker", "--locale", "en"];
  let result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: "http://host.docker.internal:18920", BASE_URL: "http://host.docker.internal:18920" }, "--only", "01", "--locale", "en");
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
  result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: "http://host.docker.internal:18920", BASE_URL: "http://host.docker.internal:18920" }, ...args);
  assert.equal(result.status, 0, result.log);
  const calls = readFileSync(join(root, "fixture.log"), "utf8").trim().split("\n").map(JSON.parse);
  assert.equal(calls.length, 3);
  assert.ok(calls.every((call) => call.options.maxRedirects === 0));
  assert.equal(calls[2].options.data.archimate_shape_choice.expected_default_mapping_id, "old");
});

test("the filtered screenshot retains the sample and deletes only its disposable card", (t) => {
  const { runWithEnv, root } = fixture(t);
  const origin = "http://host.docker.internal:18920";
  const sample = "22222222-2222-4222-8222-222222222222";
  const result = runWithEnv({ TURBOEA_DOCS_FIXTURE_ORIGIN: origin, BASE_URL: origin, DOCS_SAMPLE_ID: sample }, "--only", "120_", "--locale", "en");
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
