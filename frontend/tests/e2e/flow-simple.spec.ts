// Mandatory test 02 (10-D): home page → queue with live stages → finished video on its project page → history.
// The engines are simulated (vn/e2e_switch.py replaces only the outermost worker). Everything else is real.
import { test, expect } from "./fixtures";
import { settle } from "./helpers";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const TOPIC = "Tại sao vàng tăng giá?";
const shots = process.env.MPT_SHOTS ?? "";

async function station(page: import("@playwright/test").Page, name: string) {
  if (!shots) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: join(shots, `${name}.png`), fullPage: false });
}

test.describe("Mục 02: video đơn từ trang chủ", () => {
  test("tạo 30 s 9:16 bằng giọng và phong cách tự động, xem tiến trình, mở video, thấy trong lịch sử", async ({ page, problems }) => {
    await page.goto("/");
    await settle(page);
    await page.getByRole("textbox", { name: "Chủ đề video" }).fill(TOPIC);
    await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible({ timeout: 15_000 });
    await station(page, "1-home-plan");

    await page.getByRole("button", { name: "Tạo video", exact: true }).click();
    await page.waitForURL(/\/queue\?job=vietnamese%3A/, { timeout: 30_000 });
    await station(page, "2-queue-start");

    // Live stages: the worker writes its stage lines; the queue shows the newest one while running.
    // Running state of the queue row (not the finished log): wait for it, then take the screenshot at once.
    await expect(page.getByText(TOPIC, { exact: true }).first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("Đang chạy", { exact: true }).first()).toBeVisible({ timeout: 60_000 });
    await station(page, "3-queue-running");
    await expect(page.getByText(/Viết kịch bản|Tạo giọng đọc|Dựng hình ảnh|Ghép video/).first())
      .toBeVisible({ timeout: 60_000 });

    await expect(page.getByText(/Xong|Hoàn thành|Đã xong/).first()).toBeVisible({ timeout: 120_000 });
    await station(page, "4-queue-done");

    // Project page: the finished video plays. The job is not in a project, so the film is opened from Projects.
    await page.goto("/projects");
    await settle(page);
    await page.getByText(TOPIC, { exact: true }).first().click();
    await page.waitForURL(/\/projects\//);
    await settle(page);
    const video = page.locator("video").first();
    await expect(video).toBeVisible({ timeout: 30_000 });
    await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 30_000 })
      .toBeGreaterThanOrEqual(2);
    await station(page, "5-project-video");

    // History lists the film.
    await page.goto("/history");
    await settle(page);
    await expect(page.getByText(TOPIC).first()).toBeVisible({ timeout: 30_000 });
    await station(page, "6-history");

    // Known and reported (main): the live-update stream /jobs/events is cut by the server when the page
    // leaves /queue, which the browser logs once as ERR_INCOMPLETE_CHUNKED_ENCODING. Nothing else is allowed.
    const unexpected = problems.console.filter((m) => !/ERR_INCOMPLETE_CHUNKED_ENCODING/.test(m));
    expect(unexpected).toEqual([]);
  });
});
