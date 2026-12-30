import { expect, type Page, type Route } from "@playwright/test";

/** Every route of the Studio, the list the specs walk. Keep in step with src/app/(studio). */
export const ROUTES = [
  "/",
  "/create/creative",
  "/create/sitcom",
  "/create/product",
  "/create/anime",
  "/create/local",
  "/create/batch",
  "/create/sources",
  "/scripts",
  "/voices",
  "/characters",
  "/library",
  "/projects",
  "/queue",
  "/history",
  "/analysis",
  "/trends",
  "/settings",
  "/settings/general",
  "/settings/llm",
  "/settings/materials",
  "/settings/voice",
  "/settings/video",
  "/settings/studio",
  "/settings/performance",
  "/settings/privacy",
] as const;

export const THEMES = ["dark", "light"] as const;
export type Theme = (typeof THEMES)[number];

/** Console and network problems a route must not produce. */
export interface ProblemLog {
  console: string[];
  failedRequests: string[];
}

/** Attach listeners before navigation; read `problems` after the page settled. */
export function watchProblems(page: Page): ProblemLog {
  const problems: ProblemLog = { console: [], failedRequests: [] };
  page.on("console", (msg) => {
    if (msg.type() === "error" || msg.type() === "warning") {
      // The address says which request failed; the message alone does not.
      const { url } = msg.location();
      problems.console.push(`${msg.type()}: ${msg.text()}${url ? ` (${url})` : ""}`.slice(0, 400));
    }
  });
  page.on("pageerror", (err) => problems.console.push(`pageerror: ${err.message}`.slice(0, 400)));
  page.on("requestfailed", (req) => {
    // Aborts caused by navigation are not product failures.
    const reason = req.failure()?.errorText ?? "";
    if (!/ERR_ABORTED/.test(reason)) problems.failedRequests.push(`${req.method()} ${req.url()} ${reason}`);
  });
  page.on("response", (res) => {
    if (res.status() >= 400) problems.failedRequests.push(`${res.status()} ${res.request().method()} ${res.url()}`);
  });
  return problems;
}

/** Set the theme the way the product does (next-themes stores it in localStorage). */
export async function setTheme(page: Page, theme: Theme): Promise<void> {
  await page.emulateMedia({ colorScheme: theme });
}

/** Wait until the page is quiet: fonts loaded and no pending network for a short moment. */
export async function settle(page: Page): Promise<void> {
  await page.waitForLoadState("load");
  // A redirect (for example /?view=…) can replace the page while we wait: settle again after it.
  await page.evaluate(() => document.fonts?.ready).catch(() => undefined);
  // Pages with live progress keep an event stream open and never become idle: the wait needs an end.
  await page.waitForLoadState("networkidle", { timeout: 4_000 }).catch(() => undefined);
}

/** Make every /api/v1 call fail with a network error (backend offline) until `restore` is called. */
export async function takeBackendOffline(page: Page): Promise<() => Promise<void>> {
  const handler = (route: Route) => route.abort("connectionrefused");
  await page.route("**/api/v1/**", handler);
  return async () => page.unroute("**/api/v1/**", handler);
}

/** Expect a response of the API through the proxy to be JSON with the given status. */
export async function apiJson(page: Page, path: string, status = 200): Promise<unknown> {
  const res = await page.request.get(path);
  expect(res.status()).toBe(status);
  return res.json();
}
