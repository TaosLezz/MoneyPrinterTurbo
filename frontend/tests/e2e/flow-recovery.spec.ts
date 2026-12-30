// Mandatory test 07 on the real stack: reload during a running job, failed render and run again, stop and run again,
// a worker that is killed, missing FFmpeg.
// The worker is simulated (test/studio/fake_engines/vn_jobs.py). Flag files in the throw-away home (MPT_E2E_HOME)
// choose the outcome; the spec creates and removes them. Serial: the tests share one home.
import { test, expect } from "./fixtures";
import { settle } from "./helpers";
import type { Page } from "@playwright/test";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const shots = process.env.MPT_SHOTS ?? "";
const home = process.env.MPT_E2E_HOME ?? "";

function flag(name: string, on: boolean) {
  if (!home) throw new Error("MPT_E2E_HOME is not set: run through scripts/studio_e2e.py");
  const path = join(home, name);
  if (on) writeFileSync(path, "e2e\n", "utf-8");
  else rmSync(path, { force: true });
}

async function station(page: Page, name: string) {
  if (!shots) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: join(shots, `${name}.png`) });
}

/** Starts a Studio Việt video from the home page. Returns the job id; the queue shows its details in a dialog. */
async function start(page: Page, topic: string): Promise<string> {
  await page.goto("/");
  await settle(page);
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill(topic);
  await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Tạo video", exact: true }).click();
  await page.waitForURL(/\/queue\?job=vietnamese%3A/, { timeout: 60_000 });
  return jobOf(page);
}

function jobOf(page: Page): string {
  const job = new URL(page.url()).searchParams.get("job") ?? "";
  if (!job.includes(":")) throw new Error(`no job id in ${page.url()}`);
  return job;
}

const runId = (job: string) => job.split(":")[1];

/** What the server says. The list also holds finished videos of other tests, so a bare "Xong" proves nothing. */
async function state(page: Page, job: string): Promise<string> {
  const reply = await page.request.get(`/api/v1/studio/jobs/${encodeURIComponent(job)}`);
  return reply.ok() ? (await reply.json()).state : `HTTP ${reply.status()}`;
}

async function reaches(page: Page, job: string, wanted: string, timeout = 60_000) {
  await expect.poll(() => state(page, job), { timeout, intervals: [500] }).toBe(wanted);
}

const details = (page: Page) => page.getByRole("dialog");

/** The worker's process id, written by the queue (<home>/vn/work/web_jobs/<id>.request.json). */
function workerPid(job: string): number {
  const pid = JSON.parse(readFileSync(join(home, "vn", "work", "web_jobs", `${runId(job)}.request.json`), "utf-8")).pid;
  if (!pid) throw new Error("no pid in the request file");
  return Number(pid);
}

test.describe.configure({ mode: "serial", timeout: 180_000 });

test.describe("Mục 07: lỗi và khôi phục trên ngăn xếp thật", () => {
  test.afterEach(() => {
    for (const name of ["e2e-slow", "e2e-fail-render", "e2e-no-ffmpeg"]) flag(name, false);
  });

  test("tải lại trang khi đang dựng: việc vẫn chạy và xong", async ({ page, problems }) => {
    flag("e2e-slow", true);
    const job = await start(page, "Tại sao vàng tăng giá?");
    await reaches(page, job, "running");
    await station(page, "r1-reload-before");
    await page.reload();
    await settle(page);
    await expect(details(page).getByText("Đang chạy", { exact: true }).first()).toBeVisible({ timeout: 30_000 });
    await station(page, "r2-reload-after");
    await reaches(page, job, "done");
    // Live, without another reload.
    await expect(details(page).getByText("Xong", { exact: true }).first()).toBeVisible({ timeout: 5_000 });
    await station(page, "r3-reload-done");
    expect(problems.console).toEqual([]);
  });

  test("render lỗi: thông báo rõ, chạy lại thành video mới", async ({ page }) => {
    flag("e2e-fail-render", true);
    const job = await start(page, "Tại sao vàng giảm giá?");
    await reaches(page, job, "failed");
    await expect(details(page).getByText("Video này không hoàn thành.").first()).toBeVisible({ timeout: 5_000 });
    await expect(details(page).getByText(/Thử chạy lại/).first()).toBeVisible();
    await station(page, "f1-render-failed");
    flag("e2e-fail-render", false);
    await details(page).getByRole("button", { name: "Chạy lại", exact: true }).click();
    await expect.poll(() => jobOf(page), { timeout: 30_000 }).not.toBe(job);
    const again = jobOf(page);
    await reaches(page, again, "done");
    await expect(details(page).getByText("Xong", { exact: true }).first()).toBeVisible({ timeout: 5_000 });
    expect(await state(page, job)).toBe("failed"); // the first run stays in the history
    await station(page, "f2-run-again-done");
  });

  test("dừng giữa chừng rồi chạy lại trên trang Studio Việt", async ({ page }) => {
    flag("e2e-slow", true);
    const job = await start(page, "Tại sao vàng tăng vọt?");
    await reaches(page, job, "running");
    await page.goto(`/create/local?run=${runId(job)}`);
    await settle(page);
    await page.getByRole("button", { name: "Dừng", exact: true }).click();
    await expect(page.getByText("Đã dừng video này.")).toBeVisible({ timeout: 30_000 });
    expect(await state(page, job)).toBe("cancelled");
    await station(page, "s1-stopped");
    flag("e2e-slow", false);
    await page.getByRole("button", { name: "Chạy lại", exact: true }).click();
    await expect.poll(() => new URL(page.url()).searchParams.get("run"), { timeout: 60_000 }).not.toBe(runId(job));
    await reaches(page, `vietnamese:${new URL(page.url()).searchParams.get("run")}`, "done");
    await expect(page.getByText("Đã xuất MP4 và kiểm tra đồng bộ âm thanh.")).toBeVisible({ timeout: 10_000 });
    await station(page, "s2-run-again-done");
  });

  test("tiến trình dựng bị tắt ngang: hàng đợi báo gián đoạn, không cần tải lại", async ({ page }) => {
    flag("e2e-slow", true);
    const job = await start(page, "Tại sao vàng đứng giá?");
    await reaches(page, job, "running");
    process.kill(workerPid(job), "SIGKILL");
    await reaches(page, job, "interrupted", 15_000);
    await expect(details(page).getByText("Video này dừng giữa chừng.").first()).toBeVisible({ timeout: 10_000 });
    await station(page, "k1-worker-killed");
  });

  test("thiếu FFmpeg: báo bằng tiếng Việt, không trang trắng", async ({ page }) => {
    flag("e2e-no-ffmpeg", true);
    const job = await start(page, "Tại sao bạc tăng giá?");
    await reaches(page, job, "failed");
    await expect(details(page).getByText("Video này không hoàn thành.").first()).toBeVisible({ timeout: 5_000 });
    await station(page, "m1-no-ffmpeg");
    await expect(page.locator("body")).not.toContainText(/Traceback|Error:|undefined/);
  });
});
