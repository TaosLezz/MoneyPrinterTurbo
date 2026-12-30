import { expect, test } from "@playwright/test";
import { settle } from "./helpers";

// Runs against the shared servers (web 8617, API 8618). Reads the real job list; the examples are
// created through the real background runner (see ui/shots/07-B/make_fake_jobs.py), never as fake HTTP answers.
test("queue: sections, row detail with log, keys and closing", async ({ page }) => {
  await page.goto("/queue");
  await settle(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hàng đợi");

  const running = page.getByRole("region", { name: "Đang chạy" });
  if (await running.count()) {
    await expect(running.getByRole("progressbar").first()).toBeVisible();
  }

  // Keyboard: J moves to the first row and opens its detail in the side panel.
  if (!(await page.locator("[data-job-id]").count())) test.skip(true, "No work in the queue on the shared server");
  await page.keyboard.press("j");
  await expect(page).toHaveURL(/\?job=/);
  const panel = page.getByRole("dialog");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { name: /.+/ }).first()).toBeVisible();

  // The log is filtered for this run and can be copied.
  await expect(panel.getByRole("button", { name: /Sao chép nhật ký|Đã sao chép nhật ký/ })).toBeVisible();

  // Escape closes the panel and removes the job from the address.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page).not.toHaveURL(/\?job=/);
});

test("queue: cancel asks first and says what happens", async ({ page }) => {
  await page.goto("/queue");
  await settle(page);
  const cancel = page.getByRole("button", { name: "Hủy việc" }).first();
  if (!(await cancel.count())) test.skip(true, "No running or waiting job on the shared server");
  await cancel.click();
  const dialog = page.getByRole("alertdialog").or(page.getByRole("dialog"));
  await expect(dialog).toContainText("Video chưa xong sẽ không được tạo");
  await dialog.getByRole("button", { name: "Giữ việc" }).click();
  await expect(dialog).toHaveCount(0);
});

// Retry starts a NEW job with its own id; the panel moves to it. Only fake trend jobs (no paid engine) are retried here.
test("queue: retry selects the new job", async ({ page }) => {
  await page.goto("/queue");
  await settle(page);
  const row = page.locator('li[data-job-id^="trends:"]').filter({ has: page.getByRole("button", { name: "Chạy lại" }) }).first();
  if (!(await row.count())) test.skip(true, "No failed fake trend job on the shared server");
  const oldId = await row.getAttribute("data-job-id");
  await row.getByRole("button", { name: "Chạy lại" }).click();
  await expect(page).toHaveURL(/\?job=/);
  await expect(page).not.toHaveURL(new RegExp(`job=${encodeURIComponent(oldId ?? "")}$`));
});

test("queue: bounded drawer, Studio Việt stages and retry, classic restore", async ({ page }) => {
  const old = {
    id: "vietnamese:old", engine: "vietnamese", title: "A".repeat(500), state: "failed",
    stages: [{ key: "plan", label: "Viết lời", state: "failed", progress: null, seconds: null }],
    facts: {}, outputs: [], can_retry: true, can_delete: true, has_log: true,
  };
  const next = { ...old, id: "vietnamese:new", title: "Bản mới", state: "running",
    stages: [], can_retry: false, can_delete: false, can_cancel: true };
  const classic = { ...old, id: "classic:old", engine: "classic", title: "Bản cũ", can_retry: false };
  const line = "B".repeat(1200);
  await page.route("**/studio/jobs**", (route) => {
    const path = decodeURIComponent(new URL(route.request().url()).pathname);
    if (path.endsWith("/events")) return route.fulfill({ status: 204 });
    if (path.endsWith("/classic:old")) return route.fulfill({ json: classic });
    if (path.endsWith("/vietnamese:old")) return route.fulfill({ json: old });
    if (path.endsWith("/log")) return route.fulfill({ json: { text: line, truncated: false } });
    if (path.endsWith("/vietnamese:old/retry") || path.endsWith("/vietnamese:new")) return route.fulfill({ json: next });
    return route.fulfill({ json: { jobs: [old, classic], next_cursor: null, total: 2 } });
  });
  await page.goto("/queue?job=vietnamese%3Aold");
  const panel = page.getByRole("dialog");
  await expect(panel.getByText(line)).toBeVisible();
  await expect(panel.getByRole("list", { name: "Các bước" })).toContainText("Viết lời");
  await expect(panel.getByRole("button", { name: "Xóa việc" })).toBeVisible();
  await expect.poll(() => panel.evaluate((el) => {
    const box = el.getBoundingClientRect();
    return box.left >= 0 && box.right <= innerWidth && el.scrollWidth <= el.clientWidth;
  })).toBe(true);
  await panel.getByRole("button", { name: "Chạy lại" }).click();
  await expect(page).toHaveURL(/job=vietnamese%3Anew/);
  await expect(page.getByRole("dialog", { name: "Bản mới" })).toBeVisible();
  await expect(panel.getByRole("button", { name: "Hủy việc" })).toBeVisible();
  await expect(panel.getByRole("button", { name: "Xóa việc" })).toHaveCount(0);
  await page.goto("/queue?job=classic%3Aold");
  await expect(panel.getByRole("link", { name: "Dùng lại thiết lập" })).toHaveAttribute("href", "/create/sources?restore=old");
});

test("queue: a failed job remains listed after opening it and returning from History", async ({ page }) => {
  const job = {
    id: "classic:recent", title: "Chuyến đi Đà Lạt", engine: "classic", state: "failed",
    finished_at: Date.now() / 1000 - 60, stages: [], outputs: [], facts: {}, has_log: true,
  };
  await page.route("**/studio/jobs/events", (route) => route.fulfill({ status: 204 }));
  await page.route("**/studio/jobs?**", (route) => route.fulfill({ json: { jobs: [job], total: 1, next_cursor: null } }));
  await page.route("**/studio/jobs/*/log?**", (route) => route.fulfill({ json: { text: "", truncated: false } }));
  await page.goto("/queue");
  const recent = page.getByRole("region", { name: "Kết thúc trong 24 giờ qua" });
  const row = recent.getByRole("button", { name: job.title });
  await row.click();
  await expect(page.getByRole("dialog", { name: job.title })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).not.toHaveURL(/job=/);
  await page.goto("/history");
  await expect(page.getByRole("heading", { level: 1, name: "Lịch sử" })).toBeVisible();
  await page.goto("/queue");
  await expect(row).toBeVisible();
});
