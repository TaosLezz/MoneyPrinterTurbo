import { expect, test } from "@playwright/test";

/**
 * Home page. The backend may be offline: the spec only asserts what the page
 * must do in both cases (the question, the choices, no horizontal scroll).
 */
test("home asks the question and offers one primary action", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Hôm nay bạn muốn làm video gì?" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tạo video" })).toBeVisible();
});

test("legacy view links redirect to their route", async ({ page }) => {
  const response = await page.goto("/?view=quick", { waitUntil: "commit" });
  expect(page.url()).toContain("/create/local");
  expect(response?.status()).toBeLessThan(400);
});

test("no horizontal scroll on the home page", async ({ page }) => {
  await page.goto("/");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
});

test("example topic fills the box when it is empty", async ({ page }) => {
  await page.goto("/");
  const box = page.getByRole("textbox", { name: "Chủ đề video" });
  await page.getByRole("button", { name: "Tại sao vàng tăng giá?" }).click();
  await expect(box).toHaveValue("Tại sao vàng tăng giá?");
});

test("the choices read the current values at a glance", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Thời lượng: 30 giây" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tỷ lệ khung hình: 9:16" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Giọng", exact: true })).toBeVisible();
  await expect(page.getByText("Tự động", { exact: true }).first()).toBeVisible();
});

const project = {
  id: "p1", title: "Biển xanh", engine: "creative", state: "done", stage: "", stages: [], progress: null,
  created_at: 1, started_at: null, finished_at: null, elapsed: null, problem: null, facts: {},
  outputs: [], project_id: "p1", parent_id: null, can_cancel: false, can_retry: false, can_delete: false, has_log: false,
};

test("projects in the real shape show as recent cards", async ({ page }) => {
  await page.route("**/api/v1/studio/projects**", (route) =>
    route.fulfill({ json: { projects: [project], next_cursor: null, total: 1 } }),
  );
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Gần đây" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Mở Biển xanh" })).toBeVisible();
});

test("a failing recent section does not take the page down", async ({ page }) => {
  await page.route("**/api/v1/studio/projects**", (route) => route.fulfill({ status: 500, json: { message: "x" } }));
  await page.goto("/");
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tạo video" })).toBeVisible();
});

test("a double click starts one video with one key", async ({ page }) => {
  const keys: string[] = [];
  await page.route("**/api/v1/studio/create/plan", (route) =>
    route.fulfill({ json: { style: "creative", engine: "creative", reason: "ok", seconds: 30, ratio: "9:16", count: 1, adjustments: [], warnings: [], consent: null, problems: [] } }),
  );
  await page.route("**/api/v1/studio/create/quick", async (route) => {
    keys.push(route.request().postDataJSON().idempotency_key);
    await new Promise((r) => setTimeout(r, 400));
    await route.fulfill({ json: { job_ids: ["creative:1"], project_id: null, batch_id: null } });
  });
  await page.goto("/");
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Biển xanh");
  const button = page.getByRole("button", { name: "Tạo video" });
  await expect(button).toBeEnabled();
  await button.dblclick();
  await page.waitForTimeout(800);
  expect(keys).toHaveLength(1);
});

test("reload in the middle of a start keeps the same key", async ({ page }) => {
  const keys: string[] = [];
  await page.route("**/api/v1/studio/create/plan", (route) =>
    route.fulfill({ json: { style: "creative", engine: "creative", reason: "ok", seconds: 30, ratio: "9:16", count: 1, adjustments: [], warnings: [], consent: null, problems: [] } }),
  );
  await page.route("**/api/v1/studio/create/quick", async (route) => {
    keys.push(route.request().postDataJSON().idempotency_key);
    // The answer never comes back (lost connection), so the person reloads and tries again.
    await new Promise((r) => setTimeout(r, 1500));
    await route.abort();
  });
  await page.goto("/");
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Biển xanh");
  await page.getByRole("button", { name: "Tạo video" }).click();
  await page.waitForTimeout(300);
  await page.reload();
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Biển xanh");
  await page.getByRole("button", { name: "Tạo video" }).click();
  await page.waitForTimeout(2000);
  expect(keys.length).toBeGreaterThanOrEqual(2);
  expect(new Set(keys).size).toBe(1);
});
