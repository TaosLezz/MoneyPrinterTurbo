import AxeBuilder from "@axe-core/playwright";
import { ROUTES, settle, THEMES, type Theme } from "./helpers";
import { expect, HIDE_DEV_OVERLAY, test } from "./fixtures";

// Read-only. axe on every route, dark and light, WCAG 2.0/2.1 A and AA. No rule is disabled.
// Fails on serious and critical findings; every finding is attached with its selector so owners can act.

type Node = { target: string; summary: string };
type Violation = { id: string; impact: string | null | undefined; help: string; nodes: Node[] };

async function scan(page: import("@playwright/test").Page): Promise<Violation[]> {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return result.violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.slice(0, 10).map((n) => ({ target: n.target.join(" "), summary: n.failureSummary?.split("\n")[0] ?? "" })),
  }));
}

test.describe("Khả năng tiếp cận (axe)", () => {
  for (const route of ROUTES) {
    test(`${route}: không có lỗi nghiêm trọng hoặc rất nghiêm trọng`, async ({ page }, testInfo) => {
      const report: Record<Theme, Violation[]> = { dark: [], light: [] };
      for (const theme of THEMES) {
        // One page per theme: an init script stays on its page, so the dark run is never overwritten by the light one.
        const themed = await page.context().newPage();
        try {
          await themed.emulateMedia({ colorScheme: theme });
          // The Next dev overlay is not part of the product: hide it as the fixture does for page.
          await themed.addInitScript(HIDE_DEV_OVERLAY);
          // The app keeps its choice under `mpt.theme` (next-themes storageKey in src/app/providers.tsx).
          await themed.addInitScript((t) => {
            try {
              localStorage.setItem("mpt.theme", t);
            } catch {
              /* storage blocked */
            }
          }, theme);
          await themed.goto(route, { waitUntil: "load" });
          await settle(themed);
          report[theme] = await scan(themed);
        } finally {
          await themed.close();
        }
      }
      await testInfo.attach("axe-findings.json", { body: JSON.stringify({ route, report }, null, 2), contentType: "application/json" });
      const serious = [...report.dark, ...report.light]
        .filter((v) => v.impact === "serious" || v.impact === "critical")
        .map((v) => `${v.impact} ${v.id}: ${v.help} -> ${v.nodes.map((n) => n.target).join(", ")}`);
      expect(serious, `axe serious and critical findings on ${route} (dark and light)`).toEqual([]);
    });
  }
});
