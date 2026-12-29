import { expect, test } from "@playwright/test";

/**
 * Product ad screen. A photo goes through the real upload route; the film is never started here
 * (it renders for minutes on the machine). Checked: the upload shows, the copy rules hold, and the
 * start button says why it is off.
 */
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

test.describe("product ad", () => {
  test("uploads a photo and keeps the copy rules", async ({ page }) => {
    await page.goto("/create/product");
    await expect(page.getByRole("heading", { name: "Ảnh và nội dung" })).toBeVisible();
    await page.locator('input[type="file"]').setInputFiles({ name: "san-pham.png", mimeType: "image/png", buffer: PNG });
    await expect(page.getByRole("button", { name: "Đổi ảnh" })).toBeVisible({ timeout: 15000 });
    await page.getByRole("textbox", { name: "Tên sản phẩm hoặc thương hiệu" }).fill("  Tai nghe X  ");
    await page.getByRole("checkbox", { name: "Ẩn dòng này" }).nth(1).check();
    await expect(page.getByRole("textbox", { name: "Chữ ở cảnh cận" })).toBeDisabled();
  });

  test("without a photo the start button is off and says what to do", async ({ page }) => {
    await page.goto("/create/product");
    await expect(page.getByRole("button", { name: "Tạo quảng cáo" })).toBeDisabled();
    await expect(page.getByText("Tải ảnh sản phẩm trước.")).toBeVisible();
  });
});
