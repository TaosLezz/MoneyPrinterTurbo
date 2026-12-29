import { expect, test } from "@playwright/test";

// Runs against the running studio (the shared servers with their isolated config).
// It never saves: it only edits a draft and discards it, so no key or setting changes.
test.describe("Cài đặt", () => {
  test("provider list shows status and search narrows it", async ({ page }) => {
    await page.goto("/settings/llm");
    await expect(page.getByText("Đang dùng").first()).toBeVisible();
    await page.getByLabel("Tìm nhà cung cấp").fill("ollama");
    await expect(page.getByRole("link", { name: /ollama/i }).first()).toBeVisible();
  });

  test("an edit shows the save bar and discard restores the page", async ({ page }) => {
    await page.goto("/settings/advanced");
    await page.getByRole("switch").first().click();
    const bar = page.getByRole("region", { name: /thay đổi chưa lưu/ });
    await expect(bar).toBeVisible();
    await bar.getByRole("button", { name: "Bỏ thay đổi" }).click();
    await expect(bar).toHaveCount(0);
  });

  test("language choice changes the interface text and is restored", async ({ page }) => {
    await page.goto("/settings/general");
    await expect(page.getByText("Giao diện", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "English", exact: true }).click();
    await expect(page.getByText("Appearance", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
    await expect(page.getByText("Giao diện", { exact: true })).toBeVisible();
  });

  test("search across sections finds a field from another section", async ({ page }) => {
    await page.goto("/settings/general");
    await page.getByLabel("Tìm trong cài đặt").fill("Số video");
    await expect(page.getByText("Số video chạy cùng lúc")).toBeVisible();
  });
});
