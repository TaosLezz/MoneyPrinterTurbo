import { expect, test } from "@playwright/test";

test("region switches the key link and allows manual entry without saving", async ({ page }) => {
  await page.goto("/settings/llm?provider=moonshot");
  const region = page.getByRole("combobox", { name: "Khu vực dịch vụ" });
  await region.click();
  await page.getByRole("option", { name: "Quốc tế" }).click();
  await expect(page.getByRole("link", { name: "Lấy khóa ở đâu" })).toHaveAttribute("href", /^https:\/\/platform\.kimi\.ai/);
  await region.click();
  await page.getByRole("option", { name: "Nhập địa chỉ khác" }).click();
  await expect(page.getByRole("textbox", { name: /Url Cơ Bản|Địa chỉ API/i })).toHaveValue("https://api.moonshot.ai/v1");
});

test("material setup links to the provider guide", async ({ page }) => {
  await page.goto("/settings/material?provider=yir");
  await page.getByText("Cách thiết lập", { exact: true }).click();
  await expect(page.getByRole("link", { name: "Xem hướng dẫn" })).toHaveAttribute("href", /^https:/);
});

test("folder picker fills a draft without saving", async ({ page }) => {
  await page.route("**/api/v1/studio/settings/desktop-storage", (route) =>
    route.fulfill({ json: { available: true, current: "/old", configured: "", can_pick: true, can_open: true, busy: false, restart_needed: false } }));
  await page.route("**/api/v1/studio/settings/desktop-storage/*", (route) =>
    route.fulfill({ json: { path: "/new" } }));
  await page.goto("/settings/general");
  await expect(page.getByRole("button", { name: "Mở thư mục" })).toBeVisible();
  await page.getByRole("button", { name: "Đổi thư mục" }).click();
  await page.getByRole("button", { name: "Chọn thư mục" }).click();
  await expect(page.getByRole("textbox", { name: "Thư mục lưu video và dữ liệu" })).toHaveValue("/new");
  await expect(page.getByRole("button", { name: "Lưu thư mục" })).toBeEnabled();
});

test("home shows what the library holds and links to each kind", async ({ page }) => {
  await page.route("**/api/v1/studio/library/overview", (route) => route.fulfill({ json: {
    kinds: [{ value: "video", count: 9, label: "Video" }, { value: "sub", count: 0, label: "Phụ đề" }], other: 2, waiting: 1, exports: 12, newest: [],
  } }));
  await page.goto("/");
  const library = page.getByRole("region", { name: "Kho nội dung", exact: true });
  await expect(library).toContainText(/Bản xuất\s*12/);
  await expect(library).toContainText(/Đợi phân tích\s*1/);
  await expect(library.getByRole("link", { name: /Phụ đề/ })).toHaveCount(0);
  await expect(library.getByRole("link", { name: /Video đã tạo\s*9/ })).toHaveAttribute("href", "/library?kind=video");
});
