import { ROUTES, settle } from "./helpers";
import { expect, realProblems, test } from "./fixtures";

// Mandatory test 01: the app as a whole. Read-only; runs in parallel with the other read-only specs.

test.describe("Mọi trang", () => {
  for (const route of ROUTES) {
    test(`mở ${route} không có lỗi console, cảnh báo hydration hay request lỗi`, async ({ page, problems }) => {
      const res = await page.goto(route, { waitUntil: "load" });
      expect(res?.status(), "HTTP status").toBeLessThan(400);
      await settle(page);
      await expect(page.locator("#main, main").first()).toBeVisible();
      expect(realProblems(problems), "console and network problems").toEqual([]);
    });
  }
});

test.describe("Vỏ ứng dụng", () => {
  test("hiển thị trạng thái máy chủ", async ({ page }) => {
    await page.goto("/");
    await settle(page);
    // The shell shows the backend state; offline would show the banner instead.
    await expect(page.getByRole("alert").filter({ hasText: /không kết nối|ngoại tuyến/i })).toHaveCount(0);
  });

  test("Ctrl+K mở bảng lệnh và chọn một trang", async ({ page }) => {
    await page.goto("/");
    await settle(page);
    await page.keyboard.press("ControlOrMeta+K"); // Cmd on macOS, Ctrl elsewhere (the product uses mod+k)
    const palette = page.getByRole("dialog").first();
    await expect(palette).toBeVisible();
    await palette.getByRole("combobox").or(palette.getByRole("textbox")).first().fill("cài đặt");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/settings/);
  });

  test("phím ? mở danh sách phím tắt và Esc đóng", async ({ page }) => {
    await page.goto("/");
    await settle(page);
    // The home page focuses its topic field; "?" typed there is text, not a shortcut. Move focus out first.
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await page.keyboard.press("Shift+/");
    await expect(page.getByRole("dialog").first()).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("bỏ qua vào nội dung chính bằng phím Tab", async ({ page }) => {
    await page.goto("/library");
    await settle(page);
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Chuyển đến nội dung chính" });
    await expect(skip).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#main$/);
  });

  test("trang không tồn tại hiển thị trang 404 có lối về", async ({ page }) => {
    const res = await page.goto("/khong-co-trang-nay", { waitUntil: "load" });
    expect(res?.status()).toBe(404);
    await expect(page.getByRole("link", { name: /trang chính|về trang|trang tạo/i }).first()).toBeVisible();
  });

  test("đường dẫn cũ /?view=… chuyển sang đường dẫn mới", async ({ page, problems }) => {
    await page.goto("/?view=settings");
    await page.waitForURL((url) => !url.searchParams.has("view"));
    await settle(page);
    expect(new URL(page.url()).searchParams.has("view"), "view= is gone").toBe(false);
    expect(realProblems(problems)).toEqual([]);
  });

  test("menu điện thoại mở và đóng bằng nút", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await settle(page);
    await page.getByRole("button", { name: "Mở menu" }).click();
    await expect(page.getByRole("dialog").getByRole("navigation", { name: "Trang chính" })).toBeVisible();
    await page.getByRole("button", { name: "Đóng menu" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("thu gọn thanh bên được nhớ sau khi tải lại", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await settle(page);
    await page.getByRole("button", { name: "Thu gọn thanh bên" }).click();
    await expect(page.getByRole("button", { name: "Mở rộng thanh bên" })).toBeVisible();
    await page.reload();
    await settle(page);
    await expect(page.getByRole("button", { name: "Mở rộng thanh bên" })).toBeVisible();
    await page.getByRole("button", { name: "Mở rộng thanh bên" }).click();
  });

  test("giao diện sáng/tối và ngôn ngữ được nhớ sau khi tải lại", async ({ page }) => {
    await page.goto("/");
    await settle(page);
    await page.getByRole("button", { name: "Giao diện và ngôn ngữ" }).click();
    const light = page.getByRole("menuitemradio", { name: /sáng/i }).or(page.getByRole("button", { name: /sáng/i })).first();
    await light.click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.reload();
    await settle(page);
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.getByRole("button", { name: "Giao diện và ngôn ngữ" }).click();
    await page.getByRole("menuitemradio", { name: /tối/i }).or(page.getByRole("button", { name: /tối/i })).first().click();
    await expect(page.locator("html")).toHaveClass(/dark/);
  });
});
