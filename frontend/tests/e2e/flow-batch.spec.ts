// Mandatory test 04 (10-F): one topic, five Studio Việt videos, one of them fails and is built again alone.
// The worker is simulated (test/studio/fake_engines/vn_jobs.py). The flag file e2e-fail-topic in the throw-away
// home (MPT_E2E_HOME) makes the render of the one idea that contains its text fail; the spec removes it before the retry.
import { expect, test } from "./fixtures";
import { settle } from "./helpers";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const TOPIC = "Tại sao vàng tăng giá?";
const IDEAS = [
  "Lạm phát ăn vào tiền mặt",
  "Đồng USD yếu hơn",
  "Ngân hàng trung ương mua vàng",
  "Người Việt mua vàng để giữ tiền",
  "Vàng và đất, cách nào giữ giá lâu hơn",
];
const FAILING = "Đồng USD";
const shots = process.env.MPT_SHOTS ? join(process.env.MPT_SHOTS, "batch") : "";
const home = process.env.MPT_E2E_HOME ?? "";

function failFlag(on: boolean) {
  if (!home) throw new Error("MPT_E2E_HOME is not set: run through scripts/studio_e2e.py");
  const path = join(home, "e2e-fail-topic");
  if (on) writeFileSync(path, FAILING, "utf-8");
  else rmSync(path, { force: true });
}

/** The state line of a finished video ("Xong · Giọng: …"), not the header "Xong cả lô" or "Xong một phần". */
const DONE = /Xong ·/;
function items(page: import("@playwright/test").Page) {
  return page.getByRole("region", { name: "Danh sách video" }).getByRole("listitem");
}

async function station(page: import("@playwright/test").Page, name: string) {
  if (!shots) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: join(shots, `${name}.png`), fullPage: false });
}

test.describe("Mục 04: nhiều video từ một chủ đề", () => {
  test.describe.configure({ mode: "serial" });
  test.afterEach(() => failFlag(false));

  test("năm ý tưởng, mỗi video một tiến trình, một video lỗi được dựng lại riêng, so sánh hai video", async ({ page, problems }) => {
    test.setTimeout(90_000);
    failFlag(true);

    // 1. the form: Studio Việt, the topic, five ideas (one per video)
    await page.goto("/create/batch");
    await settle(page);
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    await page.getByRole("textbox", { name: "Chủ đề" }).fill(TOPIC);
    await expect(page.getByRole("textbox", { name: /^Video [1-5]$/ })).toHaveCount(5);
    for (let i = 0; i < IDEAS.length; i += 1) {
      await page.getByRole("textbox", { name: `Video ${i + 1}`, exact: true }).fill(IDEAS[i]);
    }
    await station(page, "1-form-five-ideas");

    // 2. the batch waits for review: five rows, each with its own state
    await page.getByRole("button", { name: "Tạo lô", exact: true }).click();
    await page.waitForURL(/\/create\/batch\?id=[0-9a-f]{32}$/, { timeout: 30_000 });
    await expect(page.getByText("Chờ bạn xem ý tưởng").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Dựng 5 video", exact: true })).toBeEnabled();
    for (const idea of IDEAS) await expect(page.getByText(idea, { exact: true }).first()).toBeVisible();
    await station(page, "2-waiting-review");

    // 3. build: each video runs with its own progress; the failing one ends in "Lỗi"
    await page.getByRole("button", { name: "Dựng 5 video", exact: true }).click();
    await expect(page.getByText("Đang dựng").first()).toBeVisible({ timeout: 60_000 });
    await station(page, "3-building");
    await expect(items(page).filter({ hasText: /Lỗi/ })).toHaveCount(1, { timeout: 40_000 });
    await expect(page.getByRole("status").filter({ hasText: "4 / 5 xong · 1 lỗi" })).toBeVisible({ timeout: 60_000 });
    await expect(items(page).filter({ hasText: DONE })).toHaveCount(4);
    await station(page, "4-partly-done");

    await expect(items(page).first()).toContainText(FAILING);
    await expect(page.locator("video")).toHaveCount(0);
    // The poster URL identifies the same underlying output without loading the video.
    const posters = () => items(page).getByRole("button", { name: /^Xem video/ }).locator("img")
      .evaluateAll((images) => images.map((image) => image.getAttribute("src")));
    const filmsBefore = await posters();
    expect(filmsBefore.filter(Boolean)).toHaveLength(4);

    // 4. retry only the failed video (the fault is gone first)
    failFlag(false);
    const failedRow = items(page).filter({ hasText: FAILING });
    await failedRow.getByRole("button", { name: "Dựng lại", exact: true }).click();
    await expect(items(page).filter({ hasText: DONE })).toHaveCount(5, { timeout: 40_000 });
    await expect(page.getByRole("status").filter({ hasText: "Xong cả lô" })).toBeVisible({ timeout: 60_000 });
    await station(page, "5-retried-done");
    const width = await page.evaluate(() => window.innerWidth);
    const columns = width >= 1280 ? 5 : width >= 640 ? 3 : 2;
    await expect.poll(() => items(page).evaluateAll((tiles) => {
      const top = tiles[0]?.getBoundingClientRect().top;
      return tiles.filter((tile) => tile.getBoundingClientRect().top === top).length;
    })).toBe(columns);
    const filmsAfter = await posters();
    expect(filmsAfter).toHaveLength(5);
    for (const src of filmsBefore) expect(filmsAfter).toContain(src);

    const first = items(page).first().getByRole("button", { name: /^Xem video 1,/ });
    await first.press("Enter");
    const preview = page.getByRole("dialog");
    await expect(preview.locator("video")).toHaveCount(1);
    await expect(preview.locator("video[controls]")).toHaveCount(0);
    await expect(preview.getByRole("link", { name: "Mở dự án" })).toHaveAttribute("href", /projects\/vietnamese%3A/);
    const download = preview.getByRole("link", { name: "Tải về" });
    await expect(download).toHaveAttribute("href", /download=1/);
    const original = await download.getAttribute("href");
    await preview.getByRole("button", { name: "Video sau" }).click();
    await expect(preview.getByRole("heading", { name: "Video 2" })).toBeVisible();
    await expect(download).not.toHaveAttribute("href", original!);
    await preview.getByRole("button", { name: "Video trước" }).click();
    await expect(download).toHaveAttribute("href", original!);
    await page.keyboard.press("Escape");
    await expect(first).toBeFocused();
    await expect(page.locator("video")).toHaveCount(0);

    // 5. comparison: two finished videos side by side; no score, because Studio Việt gives none
    await page.getByRole("button", { name: "Chọn để so sánh", exact: true }).nth(0).click();
    await page.getByRole("button", { name: "Chọn để so sánh", exact: true }).nth(0).click();
    await expect(page.getByText("2 video đã chọn")).toBeVisible();
    await expect(page.locator("video")).toHaveCount(0);
    await page.getByRole("button", { name: "So sánh", exact: true }).click();
    const compare = page.getByRole("dialog", { name: "So sánh" });
    await expect(compare.locator("video")).toHaveCount(2);
    await expect(compare.locator("video[controls]")).toHaveCount(0);
    await expect.poll(() => compare.getByRole("figure").evaluateAll((figures) =>
      figures[0]?.getBoundingClientRect().top === figures[1]?.getBoundingClientRect().top,
    )).toBe(width >= 640);
    await expect(compare.getByRole("button", { name: "Phát tất cả" })).toBeVisible();
    await expect(compare.getByText(IDEAS[0], { exact: true })).toBeVisible();
    await expect(compare.getByText(IDEAS[1], { exact: true })).toBeVisible();
    await expect(page.getByText(/Điểm:/)).toHaveCount(0);
    await station(page, "6-compare");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Bỏ chọn", exact: true }).click();
    await expect(page.getByText("2 video đã chọn")).toHaveCount(0);
    await expect(page.locator("video")).toHaveCount(0);

    const unexpected = problems.console.filter((m) => !/ERR_INCOMPLETE_CHUNKED_ENCODING/.test(m));
    expect(unexpected).toEqual([]);
  });
});
