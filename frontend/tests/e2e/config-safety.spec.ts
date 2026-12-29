import { createHash } from "node:crypto";
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { ROUTES, settle } from "./helpers";
import { expect, test } from "./fixtures";

// Mandatory test 06: changing one setting must not disturb anything else, and no secret may leave the server.
// Read the Settings API only from the browser (same origin, through the proxy). Config file digests use
// MPT_HOME when the runner provides it; the file's content is never printed.

const SECRET_PATTERNS: [string, RegExp][] = [
  ["openai-like", /(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}/],
  ["google", /AIza[0-9A-Za-z_-]{30,}/],
  ["bearer", /Bearer\s+[A-Za-z0-9._-]{20,}/],
  ["slack", /xox[bp]-[A-Za-z0-9-]{10,}/],
];

type Settings = { revision: string; values: Record<string, unknown>; advanced: string[]; pending: string[] };

async function getSettings(page: import("@playwright/test").Page): Promise<{ text: string; json: Settings }> {
  return page.evaluate(async () => {
    const res = await fetch("/api/v1/studio/settings", { credentials: "same-origin" });
    const text = await res.text();
    return { text, json: JSON.parse(text) as Settings };
  });
}

function digest(file: string): string | null {
  return existsSync(file) ? createHash("sha256").update(readFileSync(file)).digest("hex") : null;
}

test.describe("An toàn cấu hình (mục 06)", () => {
  test("đổi một cài đặt không làm thay đổi phần còn lại; không lộ bí mật", async ({ page }) => {
    await page.goto("/settings/general", { waitUntil: "load" });
    await settle(page);

    const before = await getSettings(page);
    const configFile = process.env.MPT_HOME ? path.join(process.env.MPT_HOME, "config.toml") : null;
    const digestBefore = configFile ? digest(configFile) : null;

    // Pick one plain, non-secret boolean to flip: enums and ranges can reject a blind change, and secrets are never touched.
    const key = Object.keys(before.json.values).find((k) => {
      const v = before.json.values[k];
      return typeof v === "boolean" && !/key|token|secret|password/i.test(k);
    });
    test.skip(!key, "Không có cài đặt bật/tắt nào an toàn để đổi trong môi trường này");
    const original = before.json.values[key!];
    const changed = !original;

    try {
      const patch = await page.evaluate(
        async ([k, v, rev]) => {
          const res = await fetch("/api/v1/studio/settings", {
            method: "PATCH",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ revision: rev, changes: { [k]: v } }),
          });
          return { status: res.status, body: await res.text() };
        },
        [key!, changed, before.json.revision] as const,
      );
      // A 422 body names the invalid fields; it is attached in full for the owner (no values are echoed by design).
      test.info().annotations.push({ type: "patch-status", description: String(patch.status) });
      if (patch.status !== 200) await test.info().attach("patch-body.txt", { body: patch.body, contentType: "text/plain" });
      expect(patch.status).toBe(200);

      await page.reload({ waitUntil: "load" });
      await settle(page);
      const after = await getSettings(page);
      expect(after.json.values[key!]).toEqual(changed);

      // Everything else stays key for key.
      for (const k of Object.keys(before.json.values)) {
        if (k === key) continue;
        expect(after.json.values[k], `cài đặt ${k} đã đổi ngoài ý muốn`).toEqual(before.json.values[k]);
      }
      if (configFile) expect(digest(configFile)).not.toEqual(digestBefore);
    } finally {
      // Put the value back, whatever happened above.
      const now = await getSettings(page);
      await page.evaluate(
        async ([k, v, rev]) => {
          await fetch("/api/v1/studio/settings", {
            method: "PATCH",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ revision: rev, changes: { [k]: v } }),
          });
        },
        [key!, original, now.json.revision] as const,
      );
    }
  });

  test("không có bí mật trong phản hồi, HTML, bộ mã JS hoặc localStorage", async ({ page }) => {
    const bodies: string[] = [];
    page.on("response", async (res) => {
      if (res.url().includes("/api/v1/") || res.url().includes("/_next/static/")) {
        bodies.push(await res.text().catch(() => ""));
      }
    });
    for (const route of ROUTES) {
      await page.goto(route, { waitUntil: "load" });
      bodies.push(await page.content());
    }
    bodies.push(JSON.stringify(await page.evaluate(() => ({ ...localStorage }))));
    // Report only the pattern name and the index of the body that matched, never the matched text.
    const leaks = bodies.flatMap((b, i) => SECRET_PATTERNS.filter(([, re]) => re.test(b)).map(([name]) => `${name}@${i}`));
    expect(leaks, "mẫu giống bí mật xuất hiện trong phản hồi").toEqual([]);
  });
});
