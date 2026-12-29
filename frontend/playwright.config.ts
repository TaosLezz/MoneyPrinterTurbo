import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

/**
 * E2E runs against a running Studio. `scripts/studio_e2e.py` starts a throw-away home, the production
 * API and web, and sets MPT_WEB_URL. Hand run: MPT_WEB_URL=http://127.0.0.1:8617 pnpm exec playwright test <name>
 *
 * Browser: installed Chrome (channel "chrome") when it exists, otherwise the bundled Chromium.
 * Groups: "readonly" (app, a11y, visual) and "mutating" (config-safety, failures) keep their own projects.
 * Every other tests/e2e/*.spec.ts runs in "desktop" and "phone"; a spec skips a project it does not cover.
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

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: Number(process.env.MPT_E2E_WORKERS ?? 3),
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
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
    { name: "desktop", testIgnore: [READONLY, MUTATING], use: desktopUse },
    { name: "phone", testIgnore: [READONLY, MUTATING], use: phoneUse },
  ],
});
