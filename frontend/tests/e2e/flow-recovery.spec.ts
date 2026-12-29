// Mandatory test 07 (10-D) on the real stack: reload during a running job, failed render with retry, missing FFmpeg.
// The worker is simulated (test/studio/fake_engines/vn_jobs.py). Flag files in the throw-away home (MPT_E2E_HOME)
// choose the outcome; the spec creates and removes them. Serial: the tests share one home.
import { test, expect } from "./fixtures";
import { settle } from "./helpers";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const shots = process.env.MPT_SHOTS ?? "";
const home = process.env.MPT_E2E_HOME ?? "";

function flag(name: string, on: boolean) {
  if (!home) throw new Error("MPT_E2E_HOME is not set: run through scripts/studio_e2e.py");
  const path = join(home, name);
  if (on) writeFileSync(path, "e2e\n", "utf-8");
  else rmSync(path, { force: true });
}

async function station(page: import("@playwright/test").Page, name: string) {
  if (!shots) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: join(shots, `${name}.png`) });
}

async function start(page: import("@playwright/test").Page, topic: string) {
  await page.goto("/");
  await settle(page);
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill(topic);
  await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Tạo video", exact: true }).click();
  await page.waitForURL(/\/queue\?job=vietnamese%3A/, { timeout: 30_000 });
}

test.describe.configure({ mode: "serial" });

test.describe("Mục 07: lỗi và khôi phục trên ngăn xếp thật", () => {
  test.afterEach(() => {
    flag("e2e-slow", false);
    flag("e2e-fail-render", false);
    flag("e2e-no-ffmpeg", false);
  });

  test("tải lại trang khi đang dựng: việc vẫn chạy và xong", async ({ page, problems }) => {
    flag("e2e-slow", true);
    await start(page, "Tại sao vàng tăng giá?");
    await expect(page.getByText("Đang chạy", { exact: true }).first()).toBeVisible({ timeout: 60_000 });
    await station(page, "r1-reload-before");
    await page.reload();
    await settle(page);
    await expect(page.getByText("Đang chạy", { exact: true }).first()).toBeVisible({ timeout: 30_000 });
    await station(page, "r2-reload-after");
    flag("e2e-slow", false);
    await expect(page.getByText("Xong", { exact: true }).first()).toBeVisible({ timeout: 180_000 });
    await station(page, "r3-reload-done");
    const unexpected = problems.console.filter((m) => !/ERR_INCOMPLETE_CHUNKED_ENCODING/.test(m));
    expect(unexpected).toEqual([]);
  });

  test("render lỗi: thông báo rõ, việc tiếp theo là tạo lại, video mới chạy xong", async ({ page }) => {
    // Product gap (main): the queue offers no "Chạy lại" for a failed Studio Việt video (vietnamese.py has no retry),
    // so the next step shown is "tạo lại video". This test checks that path; the missing retry is reported as FAIL.
    flag("e2e-fail-render", true);
    await start(page, "Tại sao vàng giảm giá?");
    await expect(page.getByText("Lỗi", { exact: true }).first()).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText("Video này không hoàn thành.").first()).toBeVisible();
    await expect(page.getByText("Xem nhật ký hoặc tạo lại video.").first()).toBeVisible();
    await station(page, "f1-render-failed");
    flag("e2e-fail-render", false);
    await start(page, "Tại sao vàng giảm giá?");
    await expect(page.getByText("Xong", { exact: true }).first()).toBeVisible({ timeout: 120_000 });
    await station(page, "f2-recreated-done");
  });

  test("thiếu FFmpeg: báo bằng tiếng Việt, không trang trắng", async ({ page }) => {
    flag("e2e-no-ffmpeg", true);
    await start(page, "Tại sao bạc tăng giá?");
    await expect(page.getByText("Lỗi", { exact: true }).first()).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText("Video này không hoàn thành.").first()).toBeVisible();
    await station(page, "m1-no-ffmpeg");
    await expect(page.locator("body")).not.toContainText(/Traceback|Error:|undefined/);
  });
});
