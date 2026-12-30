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
    await expect(page.getByText("Xong một phần").first()).toBeVisible({ timeout: 60_000 });
    await expect(items(page).filter({ hasText: DONE })).toHaveCount(4);
    await station(page, "4-partly-done");

    // the four finished films: remember their addresses; a rebuild would change them
    const filmsBefore = await page.locator("video").evaluateAll((els) =>
      els.map((v) => (v as HTMLVideoElement).getAttribute("src") ?? ""));
    expect(filmsBefore.filter(Boolean)).toHaveLength(4);

    // 4. retry only the failed video (the fault is gone first)
    failFlag(false);
    const failedRow = items(page).filter({ hasText: FAILING });
    await failedRow.getByRole("button", { name: "Dựng lại", exact: true }).click();
    await expect(items(page).filter({ hasText: DONE })).toHaveCount(5, { timeout: 40_000 });
    await expect(page.getByText("Xong cả lô").first()).toBeVisible({ timeout: 60_000 });
    await station(page, "5-retried-done");
    const filmsAfter = await page.locator("video").evaluateAll((els) =>
      els.map((v) => (v as HTMLVideoElement).getAttribute("src") ?? ""));
    expect(filmsAfter).toHaveLength(5);
    for (const src of filmsBefore) expect(filmsAfter).toContain(src);

    // 5. comparison: two finished videos side by side; no score, because Studio Việt gives none
    await page.getByRole("button", { name: "Chọn để so sánh", exact: true }).nth(0).click();
    await page.getByRole("button", { name: "Chọn để so sánh", exact: true }).nth(0).click();
    await expect(page.getByRole("heading", { name: "So sánh", exact: true })).toBeVisible();
    await expect(page.getByText(/Điểm:/)).toHaveCount(0);
    await station(page, "6-compare");

    const unexpected = problems.console.filter((m) => !/ERR_INCOMPLETE_CHUNKED_ENCODING/.test(m));
    expect(unexpected).toEqual([]);
  });
});
