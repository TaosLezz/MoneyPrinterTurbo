import { expect, test } from "@playwright/test";
import { settle } from "./helpers";

// Runs against the shared servers (web 8617, API 8618). Reads the real history.
test("history: keys open a run, Escape closes it", async ({ page }) => {
  await page.goto("/history");
  await settle(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lịch sử");
  if (!(await page.locator("[data-job-id]").count())) test.skip(true, "No ended runs on the shared server");
  await page.keyboard.press("j");
  await expect(page).toHaveURL(/\?job=/);
  await page.keyboard.press("Escape");
  await expect(page).not.toHaveURL(/\?job=/);
});

test("history: intro, search, empty filter and result filter", async ({ page }) => {
  await page.goto("/history");
  await settle(page);
  await expect(page.getByText("Mọi việc đã chạy xong")).toBeVisible();

  const search = page.getByRole("searchbox");
  await search.fill("khong co ten nay xyz");
  await expect(page.getByText("Không có việc nào khớp")).toBeVisible();
  await page.getByRole("button", { name: "Xóa bộ lọc" }).click();
  await expect(search).toHaveValue("");

  await page.getByRole("radio", { name: "Lỗi" }).click();
  await expect(page.getByRole("radio", { name: "Lỗi" })).toBeChecked();
  await page.getByRole("radio", { name: "Tất cả" }).click();
});

for (const path of ["/history", "/queue"]) {
  test(`${path} distinguishes Studio Việt video length from render time`, async ({ page }) => {
    // The queue keeps only runs that ended lately, so the times are recent.
    const ended = Math.floor(Date.now() / 1000) - 60;
    const job = {
      id: "vietnamese:20260101-120000", engine: "vietnamese", title: "Mùa gió", state: "done",
      created_at: ended - 75, finished_at: ended, elapsed: 75, facts: {}, stages: [],
      outputs: [{ kind: "video", name: "film.mp4", duration: 12, url: "/film.mp4", download: "/film.mp4" }],
    };
    await page.route("**/studio/jobs/events*", (route) => route.fulfill({ status: 204 }));
    await page.route("**/studio/jobs?**", (route) =>
      route.fulfill({ json: { jobs: [job], next_cursor: null, total: 1 } }));
    await page.goto(path);
    const row = page.getByRole("listitem").filter({ hasText: job.title });
    const open = row.getByRole("button", { name: job.title, exact: true });
    for (const scope of [row, page.getByRole("dialog")]) {
      // The run ID belongs to the detail; a row shows only the times.
      await expect(scope.getByText("Mã lượt 20260101-120000")).toHaveCount(scope === row ? 0 : 1);
      await expect(scope.getByText("Thời lượng video 00:12")).toBeVisible();
      await expect(scope.getByText("Thời gian dựng 01:15")).toBeVisible();
      if (scope === row) await open.click();
    }
  });
}
