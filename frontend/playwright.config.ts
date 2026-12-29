import { defineConfig, devices } from "@playwright/test";

/** E2E runs against a running app (MPT_WEB_URL, default the dev port 8621). Nothing is started here. */
const baseURL = process.env.MPT_WEB_URL ?? "http://127.0.0.1:8621";

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel: "chrome", viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Desktop Chrome"], channel: "chrome", viewport: { width: 390, height: 844 } } },
  ],
});
