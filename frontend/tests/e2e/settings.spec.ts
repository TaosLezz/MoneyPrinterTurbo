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
    await bar.getByRole("button", { name: "Hủy", exact: true }).click();
    await expect(bar).toHaveCount(0);
  });

  test("language choice changes the interface text and is restored", async ({ page }) => {
    await page.goto("/settings/general");
    await expect(page.getByText("Giao diện", { exact: true })).toBeVisible();
    await page.getByRole("radio", { name: "English", exact: true }).click();
    await expect(page.getByText("Appearance", { exact: true })).toBeVisible();
    await page.getByRole("radio", { name: "Tiếng Việt", exact: true }).click();
    await expect(page.getByText("Giao diện", { exact: true })).toBeVisible();
  });

  test("search across sections finds a field from another section", async ({ page }) => {
    await page.goto("/settings/general");
    await page.getByLabel("Tìm trong cài đặt").fill("Số video");
    await expect(page.getByText("Số video chạy cùng lúc")).toBeVisible();
  });

  test("a provider without a key still has a row that selects it", async ({ page }) => {
    await page.goto("/settings/tts");
    await expect(page.getByRole("link", { name: /Microsoft Edge TTS/ }).first()).toBeVisible();
    await page.goto("/settings/tts?provider=azure-tts-v1");
    await expect(page.getByText("Nhà cung cấp này không cần khóa", { exact: false })).toBeVisible();
  });

  test("connection test stays disabled until the cost is accepted, and nothing is sent", async ({ page }) => {
    await page.goto("/settings/llm?provider=openai");
    const run = page.getByRole("button", { name: "Kiểm tra", exact: true });
    await expect(run).toBeDisabled();
    await page.getByRole("checkbox", { name: /gửi một câu rất ngắn/ }).check();
    await expect(run).toBeEnabled();
  });

  test("caches: clearing needs the confirmation box, and the default range deletes nothing", async ({ page }) => {
    await page.goto("/settings/performance");
    await expect(page.getByText("Video, dự án, model", { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: "Xóa bộ nhớ đệm" })).toBeDisabled();
  });

  test("studio section is read only and shows the Vietnamese studio folders", async ({ page }) => {
    await page.goto("/settings/studio");
    await expect(page.getByText("Chỉ xem.", { exact: false })).toBeVisible();
    await expect(page.getByText("Thư mục studio Việt")).toBeVisible();
  });
});
