/**
 * The browser smoke suite (`e2e/`): the widgets jsdom cannot host — the DrawIO
 * diagram editor, the BPMN modeler, the PPM Gantt, the Layered Dependency View
 * and the metamodel graph — driven in a real Chromium against a backend seeded
 * with the demo data.
 *
 * Locally, scripts/e2e/docker-e2e.sh assigns http://localhost:XXXXX, where
 * XXXXX is a free HTTP port in 19000-19499. The runner uses that branch's
 * internal Compose origin. GitHub Actions uses its own vite preview on :4173
 * and seeded backend on :8000.
 * `E2E_CHROMIUM_PATH` runs a Chromium already on the machine instead of the
 * one `playwright install` would fetch.
 *
 * One worker, serial, no retries: the specs share one demo instance and a
 * flaky spec is fixed, not retried into green.
 */
import { defineConfig, devices } from "@playwright/test";

import { requireDisposableTarget } from "./scripts/disposable-target";

const baseURL = requireDisposableTarget(process.env);
const consentMode = process.env.E2E_CONSENT_MODE;
if (consentMode !== undefined) {
  if (consentMode !== "read" && consentMode !== "write")
    throw new Error("E2E_CONSENT_MODE must be read or write.");
  if (!process.env.E2E_BASE_URL)
    throw new Error("MCP consent tests require the isolated local E2E stack.");
}

const executablePath = process.env.E2E_CHROMIUM_PATH;

export default defineConfig({
  testDir: "./e2e",
  outputDir: consentMode ? `test-results/consent-${consentMode}` : undefined,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [
    { name: "setup", testMatch: /auth\.setup\.ts/ },
    {
      name: "chromium",
      dependencies: ["setup"],
      testMatch: consentMode ? "**/mcp-consent.pw.ts" : undefined,
      testIgnore: /auth\.setup\.ts/,
      use: { storageState: "e2e/.auth/admin.json" },
    },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: "npx vite preview --port 4173 --strictPort",
        url: "http://localhost:4173",
        reuseExistingServer: false,
        timeout: 60_000,
      },
});
