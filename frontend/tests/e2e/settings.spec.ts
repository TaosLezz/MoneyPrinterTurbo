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
    await page.locator("#setting-language").click();
    await page.getByRole("option", { name: "English", exact: true }).click();
    await expect(page.getByText("Appearance", { exact: true })).toBeVisible();
    await page.locator("#setting-language").click();
    await page.getByRole("option", { name: "Tiếng Việt", exact: true }).click();
    await expect(page.getByText("Giao diện", { exact: true })).toBeVisible();
    // Two quick changes: the file ends with the second one.
    await expect.poll(async () => (await (await page.request.get("/api/v1/studio/settings")).json()).values["ui.language"]).toBe("vi");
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

test.describe("Cài đặt: danh sách mục, gợi ý, lỗi, ngôn ngữ", () => {
  test("from 1280 px the sections are a vertical list at the left, in order of use", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/settings/llm");
    const nav = page.getByRole("navigation", { name: "Mục cài đặt" });
    const links = nav.getByRole("link");
    await expect(links.first()).toBeVisible();
    const first = await links.nth(0).boundingBox();
    const second = await links.nth(1).boundingBox();
    expect(first && second && second.y > first.y).toBeTruthy(); // stacked, not a row
    await expect(links.nth(0)).toHaveText("Chung");
    await expect(links.nth(1)).toHaveText("Nhà cung cấp AI");
  });

  test("a provider shows one short tip under its name", async ({ page }) => {
    await page.goto("/settings/llm?provider=openai");
    await expect(page.getByText("Dán khóa từ trang API của OpenAI", { exact: false })).toBeVisible();
  });

  test("a failed connection test shows the explained message, with details under a disclosure", async ({ page }) => {
    // Route mock of the engine answer only: the test sends nothing to a provider.
    await page.route("**/api/v1/studio/settings/connection/llm", (route) =>
      route.fulfill({ json: { id: "job-e2e", provider: "openai", state: "running", ok: null, message: "", elapsed_seconds: null } }));
    await page.route("**/api/v1/studio/settings/connection/job-e2e", (route) =>
      route.fulfill({ json: { id: "job-e2e", provider: "openai", state: "done", ok: false, message: "401 invalid_api_key",
        elapsed_seconds: 0.4, explained: { message: "Khóa API không đúng hoặc đã hết hạn.", hint: "Dán lại khóa đúng từ trang của nhà cung cấp, rồi kiểm tra lại.", detail: "401 invalid_api_key" } } }));
    await page.goto("/settings/llm?provider=openai");
    await page.getByRole("checkbox", { name: /gửi một câu rất ngắn/ }).check();
    await page.getByRole("button", { name: "Kiểm tra", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Khóa API không đúng hoặc đã hết hạn." })).toBeVisible();
    await page.getByText("Chi tiết lỗi").click();
    await expect(page.getByText("401 invalid_api_key")).toBeVisible();
  });

  test("a material source shows its guide and a badge from its data", async ({ page }) => {
    await page.goto("/settings/material?provider=pexels");
    await expect(page.getByText("Miễn phí, cần khóa API.", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Lấy khóa ở đâu" })).toBeVisible();
  });

  test("Coverr keys can be opened from the keyboard", async ({ page }) => {
    await page.goto("/settings/material?provider=coverr");
    await expect(page.getByText("Miễn phí, cần khóa API.", { exact: true })).toBeVisible();
    const toggle = page.getByRole("button", { name: /Thêm hoặc thay khóa|Thay cả danh sách khóa/ });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.press("Enter");
    await expect(page.getByRole("textbox", { name: /Khóa API Coverr/ })).toBeVisible();
    await toggle.press("Space");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  test("backup warns before key export and announces the selected file", async ({ page }) => {
    await page.goto("/settings/backup");
    const keys = page.getByRole("button", { name: "Xuất cả khóa" });
    await expect(keys).toHaveAccessibleDescription(/Tệp có khóa API/);
    await keys.click();
    await expect(page.getByRole("button", { name: "Xuất file khóa" })).toBeDisabled();
    const chooser = page.waitForEvent("filechooser");
    await page.getByRole("button", { name: "Chọn tệp để xem trước" }).press("Enter");
    await (await chooser).setFiles({ name: "example.json", mimeType: "application/json", buffer: Buffer.from("{}") });
    await expect(page.getByRole("status").filter({ hasText: "example.json" })).toBeVisible();
  });

  test("the language choice lists all 14 interface languages", async ({ page }) => {
    await page.goto("/settings/general");
    await expect(page.getByRole("heading", { name: "Chung", exact: true })).toBeVisible();
    await page.locator("#setting-language").click();
    await expect(page.getByRole("option")).toHaveCount(14);
    await page.keyboard.press("Escape");
  });

  test("the last opened section is opened again from /settings", async ({ page }) => {
    await page.goto("/settings/privacy");
    await expect.poll(() => page.evaluate(() => localStorage.getItem("mpt.settings.section"))).toBe("privacy");
    await page.goto("/settings");
    await expect(page).toHaveURL(/\/settings\/privacy$/);
    await expect(page.getByRole("heading", { name: "Riêng tư và nhật ký" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Riêng tư và nhật ký" })).toHaveAttribute("aria-current", "page");
  });
});
