import { test as base, expect } from "@playwright/test";
import { watchProblems, type ProblemLog } from "./helpers";

type Fixtures = {
  problems: ProblemLog;
};

/**
 * Every spec uses this `test`: each page gets its problem log attached before the first navigation,
 * and the test fails when a route produced console errors, hydration warnings or failed requests.
 */
/** The Next.js dev overlay (`nextjs-portal`) covers the top bar in `next dev` runs and blocks clicks. Hidden in every run. */
export const HIDE_DEV_OVERLAY = `(() => {
  const add = () => {
    if (document.getElementById("e2e-hide-dev-overlay")) return;
    const parent = document.head || document.documentElement;
    if (!parent) return;
    const style = document.createElement("style");
    style.id = "e2e-hide-dev-overlay";
    style.textContent = "nextjs-portal { display: none !important; }";
    parent.appendChild(style);
  };
  add();
  new MutationObserver(add).observe(document, { childList: true, subtree: true });
})();`;

export const test = base.extend<Fixtures>({
  page: async ({ page }, provide) => {
    await page.addInitScript(HIDE_DEV_OVERLAY);
    await provide(page);
  },
  problems: async ({ page }, provide) => {
    const problems = watchProblems(page);
    await provide(problems);
  },
});

export { expect };

/** Known benign noise from the dev badge and fonts. Add only with an owner's agreement. */
export const IGNORED_CONSOLE = [/Download the React DevTools/i, /\[Fast Refresh\]/i];

export function realProblems(problems: ProblemLog): string[] {
  const console = problems.console.filter((m) => !IGNORED_CONSOLE.some((re) => re.test(m)));
  return [...console, ...problems.failedRequests];
}
