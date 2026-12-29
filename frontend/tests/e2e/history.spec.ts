import { expect, test } from "@playwright/test";

// Runs against the shared servers (web 8617, API 8618). Reads the real history.
test("history: keys open a run, Escape closes it", async ({ page }) => {
  await page.goto("/history");
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lịch sử");
  if (!(await page.locator("[data-job-id]").count())) test.skip(true, "No ended runs on the shared server");
  await page.keyboard.press("j");
  await expect(page).toHaveURL(/\?job=/);
  await page.keyboard.press("Escape");
  await expect(page).not.toHaveURL(/\?job=/);
});

test("history: intro, search, empty filter and result filter", async ({ page }) => {
  await page.goto("/history");
  await page.waitForLoadState("networkidle");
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
