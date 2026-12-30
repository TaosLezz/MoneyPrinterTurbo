import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

/**
 * E2E runs against a running Studio. `scripts/studio_e2e.py` starts a throw-away home, the production
 * API and web, and sets MPT_WEB_URL. Hand run: MPT_WEB_URL=http://127.0.0.1:8617 pnpm exec playwright test <name>
 *
 * Browser: installed Chrome (channel "chrome") when it exists, otherwise the bundled Chromium.
 * Groups: "readonly" (app, a11y, visual) and "mutating" (config-safety, failures) keep their own projects.
 * Heavy flows (flow-*, creative*, sitcom, anime, batch, create-home, create-sources*) run in "heavy-desktop" and
 * "heavy-phone", one worker each. Every other tests/e2e/*.spec.ts runs in "desktop" and "phone"; a spec skips a project it does not cover.
 */
const baseURL = process.env.MPT_WEB_URL ?? "http://127.0.0.1:8617";

function chromeInstalled(): boolean {
  const candidates = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
  ];
  return candidates.some((p) => existsSync(p));
}

const channel = process.env.MPT_E2E_CHANNEL ?? (chromeInstalled() ? "chrome" : undefined);
const desktopUse = { ...devices["Desktop Chrome"], channel, viewport: { width: 1440, height: 900 } };
const phoneUse = { ...devices["Desktop Chrome"], channel, viewport: { width: 390, height: 844 } };

const READONLY = /(^|\/)(app|a11y|visual)\.spec\.ts$/;
const MUTATING = /(^|\/)(config-safety|failures)\.spec\.ts$/;
// Heavy flows: they render, poll jobs and write films, so they run one at a time in their own projects.
const HEAVY = /(^|\/)(flow-[^/]+|creative[^/]*|sitcom|anime|batch|create-home|create-sources[^/]*)\.spec\.ts$/;
// The flows switch the fake worker (slow, failing) for the whole home, so they run once, on the desktop.
const FLOWS = /(^|\/)flow-[^/]+\.spec\.ts$/;

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: Number(process.env.MPT_E2E_WORKERS ?? 2),
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  // On GitHub the failing tests are also shown on the run page, readable without the job log.
  reporter: process.env.CI ? [["list"], ["github"]] : [["list"]],
  outputDir: "test-results",
  use: {
    baseURL,
    locale: "vi-VN",
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "readonly", testMatch: READONLY, use: desktopUse },
    { name: "mutating", testMatch: MUTATING, use: desktopUse },
    { name: "desktop", testIgnore: [READONLY, MUTATING, HEAVY], use: desktopUse },
    { name: "phone", testIgnore: [READONLY, MUTATING, HEAVY], use: phoneUse },
    { name: "heavy-desktop", testMatch: HEAVY, workers: 1, use: desktopUse },
    { name: "heavy-phone", testMatch: HEAVY, testIgnore: FLOWS, workers: 1, use: phoneUse },
  ],
});
