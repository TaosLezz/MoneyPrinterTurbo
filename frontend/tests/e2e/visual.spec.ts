import { mkdirSync } from "node:fs";
import path from "node:path";
import { ROUTES, settle, THEMES, type Theme } from "./helpers";
import { expect, test } from "./fixtures";

// Read-only. Screenshots of every route at six sizes and two themes, plus layout checks.
const SIZES = [
  { name: "1920x1080", width: 1920, height: 1080 },
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1366x768", width: 1366, height: 768 },
  { name: "1280x800", width: 1280, height: 800 },
  { name: "768x1024", width: 768, height: 1024 },
  { name: "390x844", width: 390, height: 844 },
] as const;

const SHOTS = process.env.MPT_SHOTS
  ? path.resolve(process.env.MPT_SHOTS)
  : path.resolve(process.cwd(), "../../ui/shots/qa/round-1");

type Finding = { route: string; size: string; theme: Theme; check: string; detail: string };

/** Layout checks run in the page; they return plain findings, the test decides. */
async function layoutFindings(page: import("@playwright/test").Page): Promise<{ check: string; detail: string }[]> {
  return page.evaluate(() => {
    const out: { check: string; detail: string }[] = [];
    const vw = window.innerWidth;
    const doc = document.documentElement;
    if (doc.scrollWidth > doc.clientWidth + 1) {
      out.push({ check: "horizontal-overflow", detail: `page ${doc.scrollWidth}px in ${doc.clientWidth}px` });
    }
    const describe = (el: Element) => {
      const id = el.id ? `#${el.id}` : "";
      const cls = (el.getAttribute("class") ?? "").split(" ").slice(0, 2).join(".");
      return `${el.tagName.toLowerCase()}${id}${cls ? "." + cls : ""}`;
    };
    const all = Array.from(document.querySelectorAll("body *")).slice(0, 4000);
    for (const el of all) {
      const style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if (el.classList.contains("sr-only") && !el.matches(":focus")) continue;
      // The native inputs behind Radix checkboxes, switches and radios: invisible, off to the side, not for people.
      if (el.matches('input[aria-hidden="true"]') || style.opacity === "0") continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      // Outside the window to the right or left, unless the page is designed to scroll inside a container.
      if ((r.right > vw + 1 || r.left < -1) && !el.closest("[data-scroll-x], .overflow-x-auto, .overflow-auto, [data-radix-scroll-area-viewport]")) {
        out.push({ check: "outside-window", detail: `${describe(el)} ${Math.round(r.left)}..${Math.round(r.right)} of ${vw}` });
      }
      // Clipped text: content wider than its box with hidden overflow and no ellipsis.
      const hasText = Array.from(el.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim().length > 0);
      if (hasText && el.scrollWidth > el.clientWidth + 2 && (style.overflow === "hidden" || style.overflowX === "hidden") && style.textOverflow !== "ellipsis") {
        out.push({ check: "clipped-text", detail: `${describe(el)} "${(el.textContent ?? "").trim().slice(0, 60)}"` });
      }
    }
    return out;
  });
}

/** On phones every visible interactive control must be at least 40 px on each side. */
async function smallTargets(page: import("@playwright/test").Page): Promise<string[]> {
  return page.evaluate(() => {
    const sel = "a[href], button, input, select, textarea, [role=button], [role=link], [role=checkbox], [role=switch], [role=tab]";
    const bad: string[] = [];
    for (const el of Array.from(document.querySelectorAll(sel))) {
      const style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if (el.matches('input[aria-hidden="true"]') || style.opacity === "0") continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      if (el.closest(".sr-only") || r.top > window.innerHeight * 3) continue;
      // Links inside running text are exempt (WCAG 2.5.8 inline exception).
      if (el.tagName === "A" && el.closest("p, li, td, figcaption")) continue;
      // Checkboxes and switches get their 40 px touch area from ::after (globals.css): measure that.
      let w = r.width;
      let h = r.height;
      if (el.matches('button[role="checkbox"], button[role="switch"]')) {
        const after = getComputedStyle(el, "::after");
        const aw = parseFloat(after.width) || 0;
        const ah = parseFloat(after.height) || 0;
        w = Math.max(w, aw);
        h = Math.max(h, ah);
      }
      if (w < 40 || h < 40) {
        const label = (el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40);
        bad.push(`${el.tagName.toLowerCase()} "${label}" ${Math.round(w)}x${Math.round(h)}`);
      }
    }
    return bad.slice(0, 30);
  });
}

test.describe("Ảnh và bố cục", () => {
  mkdirSync(SHOTS, { recursive: true });
  for (const route of ROUTES) {
    test(`${route}: ảnh ở 6 cỡ, 2 giao diện; không tràn, không chữ bị cắt`, async ({ browser }, testInfo) => {
      const findings: Finding[] = [];
      for (const theme of THEMES) {
        const context = await browser.newContext({ colorScheme: theme, locale: "vi-VN", viewport: SIZES[1] });
        await context.addInitScript((t) => {
          try {
            localStorage.setItem("mpt.theme", t);
          } catch {
            /* storage blocked: the colour scheme alone applies */
          }
        }, theme);
        const page = await context.newPage();
        await page.goto(route, { waitUntil: "load" });
        for (const size of SIZES) {
          await page.setViewportSize({ width: size.width, height: size.height });
          await settle(page);
          const slug = route.replace(/\//g, "_").replace(/^_/, "") || "home";
          const name = `${slug}-${size.name}-${theme}.png`;
          await page.screenshot({ path: path.join(SHOTS, name) });
          for (const f of await layoutFindings(page)) findings.push({ route, size: size.name, theme, ...f });
          if (size.width <= 390) {
            for (const t of await smallTargets(page)) findings.push({ route, size: size.name, theme, check: "tap-target-under-40px", detail: t });
          }
        }
        await context.close();
      }
      testInfo.attach("layout-findings.json", { body: JSON.stringify(findings, null, 2), contentType: "application/json" });
      expect(findings.map((f) => `${f.size} ${f.theme} ${f.check}: ${f.detail}`), "layout findings").toEqual([]);
    });
  }
});
