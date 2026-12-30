import { expect, test, realProblems } from "./fixtures";

test("the guided tour walks through the services and ends at the create button", async ({ page, problems }) => {
  await page.goto("/?guide=1");
  await page.getByRole("button", { name: "Xem hướng dẫn từng bước" }).click();
  for (const [path, text] of [
    ["/settings/llm", "Chọn dịch vụ viết kịch bản"],
    ["/settings/material", "Chọn kho hình ảnh"],
    ["/settings/tts", "Chọn dịch vụ đọc lời"],
  ]) {
    await expect(page).toHaveURL(new RegExp(`${path}\\?tour=`));
    const step = page.getByRole("complementary").filter({ hasText: text });
    await expect(step).toBeFocused();
    await expect(step.getByRole("button", { name: "Đến mục này" })).toBeVisible();
    await step.getByRole("button", { name: "Tiếp theo" }).click();
  }
  await expect(page).toHaveURL(/\/\?tour=4/);
  const last = page.getByRole("complementary").filter({ hasText: "Nhập chủ đề" });
  await last.getByRole("button", { name: "Quay lại" }).click();
  await expect(page).toHaveURL(/tour=3/);
  await page.getByRole("button", { name: "Tiếp theo" }).click();
  await last.getByRole("button", { name: "Xong" }).click();
  await expect(last).toHaveCount(0);
  await expect(page).toHaveURL(/\/$/);
  expect(realProblems(problems)).toEqual([]);
});

test("Escape leaves the tour and keeps the page usable", async ({ page }) => {
  await page.goto("/settings/llm?tour=1");
  await expect(page.getByRole("complementary").filter({ hasText: "Chọn dịch vụ viết kịch bản" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/settings\/llm$/);
  await expect(page.getByRole("button", { name: "Tiếp theo" })).toHaveCount(0);
});
