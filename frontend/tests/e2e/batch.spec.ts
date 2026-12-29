import { expect, realProblems, test } from "./fixtures";
import { settle } from "./helpers";

// One topic, several videos. Runs against the shared servers with no engine: the creative
// writer is not set up on this Mac, so the real API answers with its own error (424, writer_missing).
// The only allowed failed request is that one POST, and only because it is expected here.

const EXPECTED_WRITER_MISSING = /^424 POST .*\/api\/v1\/studio\/batches$/;

test.describe("Nhiều video từ một chủ đề", () => {
  test("tạo lô khi chưa có AI viết: báo lỗi kèm việc cần làm", async ({ page, problems }) => {
    await page.goto("/create/batch");
    await page.getByLabel("Chủ đề").fill("Tại sao vàng tăng giá?");
    await page.getByRole("button", { name: "Viết ý tưởng" }).click();
    const main = page.locator("#main");
    await expect(main.getByRole("alert").getByText("Chưa có AI để viết kịch bản", { exact: false })).toBeVisible();
    await expect(main.getByText("Mở Cài đặt", { exact: false })).toBeVisible();
    await expect(page).toHaveURL(/\/create\/batch$/); // no batch was made, so no jump
    const left = realProblems(problems).filter((p) => !EXPECTED_WRITER_MISSING.test(p.replace(/^\S+:\s*/, "")) && !/^error: Failed to load resource/.test(p));
    expect(left).toEqual([]);
  });

  test("lô đang chờ xem ý tưởng: sửa, bỏ một video, rồi có nút dựng", async ({ page, problems }) => {
    await page.goto("/create/batch");
    await settle(page);
    // Needs a batch that waits for review. ui/shots/05-L/seed.py writes one through the real service.
    // The row reads "0 / 3 · Chờ bạn xem ý tưởng": take the first one with at least two videos.
    const waiting = page.locator("li").filter({ hasText: "Chờ bạn xem ý tưởng" });
    await waiting.first().waitFor({ state: "visible", timeout: 5000 }).catch(() => undefined);
    let row = null as ReturnType<typeof page.locator> | null;
    for (let i = 0; i < (await waiting.count()); i += 1) {
      const candidate = waiting.nth(i);
      const total = Number(((await candidate.innerText()).match(/\/ (\d+) ·/) ?? [])[1] ?? 0);
      if (total >= 2) { row = candidate; break; }
    }
    if (row === null) {
      test.skip(true, "no batch with two videos waits for review: run ui/shots/05-L/seed.py first");
      return;
    }
    await row.getByRole("link", { name: "Mở" }).click();
    await expect(page).toHaveURL(/\/create\/batch\?id=[0-9a-f]{32}$/);
    await expect(page.getByText("Chờ bạn xem ý tưởng", { exact: false }).first()).toBeVisible();
    if ((await page.getByTestId("batch-item").count()) === 0) {
      test.skip(true, "the batch waiting for review is empty: run ui/shots/05-L/seed.py again");
    }
    const first = page.getByTestId("batch-item").first();
    await first.getByRole("button", { name: "Ý tưởng" }).click();
    await first.getByRole("textbox", { name: "Ý tưởng" }).fill("Lạm phát ăn vào tiền mặt, nói bằng ví dụ");
    await first.getByRole("button", { name: "Ý tưởng", exact: true }).click();
    await expect(first.getByText("Lạm phát ăn vào tiền mặt, nói bằng ví dụ")).toBeVisible();
    const before = await page.getByTestId("batch-item").count();
    if (before < 2) test.skip(true, "needs two videos in the batch: run ui/shots/05-L/seed.py again");
    const last = page.getByTestId("batch-item").last();
    const removedIdea = (await last.locator("p").first().innerText()).trim();
    await last.getByRole("button", { name: "Bỏ" }).click();
    await expect(page.getByTestId("batch-item")).toHaveCount(before - 1);
    await expect(page.getByRole("button", { name: `Dựng ${before - 1} video` })).toBeVisible();
    // Put the video back, so the same batch can be used again.
    await page.getByLabel("Thêm video").fill(removedIdea);
    await page.locator("form", { hasText: "Thêm video" }).getByRole("checkbox").check();
    await page.getByRole("button", { name: "Thêm", exact: true }).click();
    await expect(page.getByTestId("batch-item")).toHaveCount(before);
    expect(realProblems(problems)).toEqual([]);
  });

  test("lô không có thật: trang báo không tìm thấy, không hiện lỗi kỹ thuật", async ({ page }) => {
    await page.goto("/create/batch?id=00000000000000000000000000000000");
    await expect(page.getByText("Không tìm thấy lô này")).toBeVisible();
  });
});
