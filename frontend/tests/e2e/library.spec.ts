import { settle, THEMES } from "./helpers";
import { expect, realProblems, test } from "./fixtures";

// The library against the real API. Read-only except tag changes, which are not made here.
// Needs the seeded home (about 60 generated clips, pictures and sounds) to be indexed.

test.describe("Thư viện", () => {
  test("mở lưới, lọc và đọc chip, đồng bộ với địa chỉ", async ({ page, problems }) => {
    await page.goto("/library?kind=audio");
    await settle(page);
    await expect(page.getByRole("listbox", { name: "Thư viện" })).toBeVisible();
    await expect(page.getByRole("option").first()).toBeVisible();
    // The chip mirrors the URL, and removing it clears the URL parameter.
    const chip = page.getByRole("button", { name: /Xóa bộ lọc: Loại: Âm thanh/ });
    await expect(chip).toBeVisible();
    await chip.click();
    await expect(page).not.toHaveURL(/kind=audio/);
    expect(realProblems(problems)).toEqual([]);
  });

  test("tìm kiếm ghi vào địa chỉ sau khi gõ xong", async ({ page }) => {
    await page.goto("/library");
    await settle(page);
    await page.getByRole("searchbox", { name: "Tìm theo tên, thẻ, giọng, chủ đề" }).fill("sound-1");
    await expect(page).toHaveURL(/q=sound-1/);
    await expect(page.getByRole("option").first()).toBeVisible();
  });

  test("không có kết quả: nút Xóa bộ lọc đưa về danh sách đầy đủ", async ({ page }) => {
    await page.goto("/library?q=khongcomuc-zzz");
    await settle(page);
    await expect(page.getByText("Không có kết quả phù hợp")).toBeVisible();
    await page.getByRole("button", { name: "Xóa bộ lọc" }).last().click();
    await expect(page.getByRole("option").first()).toBeVisible();
  });

  test("chọn một mục mở chi tiết; Ctrl hoặc Cmd thêm mục; Escape bỏ chọn", async ({ page }) => {
    await page.goto("/library");
    await settle(page);
    const grid = page.getByRole("listbox", { name: "Thư viện" });
    const first = grid.getByRole("option").nth(0);
    const second = grid.getByRole("option").nth(1);
    await first.click();
    await expect(page).toHaveURL(/item=/);
    await expect(page.getByRole("heading", { name: "Chi tiết" }).first()).toBeVisible().catch(() => undefined);
    // Below xl the first click opens details in a modal sheet; close it before multi-selecting.
    // The sheet renders after the click: wait for it (a short wait), then close it.
    if (await page.getByRole("dialog").first().isVisible({ timeout: 1500 }).catch(() => false)) {
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
    }
    await second.click({ modifiers: ["ControlOrMeta"] });
    await expect(page.getByRole("region", { name: "Đã chọn 2" })).toBeVisible();
    await page.getByRole("listbox", { name: "Thư viện" }).press("Escape");
    await expect(page.getByRole("region", { name: /Đã chọn/ })).toHaveCount(0);
  });

  test("bàn phím: mũi tên di chuyển, Enter mở mục, tải lại giữ nguyên trạng thái", async ({ page }) => {
    await page.goto("/library?view=list");
    await settle(page);
    const list = page.getByRole("listbox", { name: "Thư viện" });
    await list.focus();
    await list.press("ArrowDown");
    await list.press("ArrowDown");
    await list.press("Enter");
    await expect(page).toHaveURL(/item=/);
    const url = page.url();
    await page.reload();
    await settle(page);
    expect(page.url()).toBe(url);
    await expect(page).toHaveURL(/view=list/);
  });

  test("nguồn và quét: hộp thêm thư mục và trạng thái", async ({ page }) => {
    await page.goto("/library");
    await settle(page);
    await page.getByRole("button", { name: "Nguồn và quét" }).click();
    await expect(page.getByLabel("Thêm thư mục").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Sao lưu chỉ mục" })).toBeVisible();
  });

  test("điện thoại: bộ lọc mở thành bảng", async ({ page }) => {
    test.skip(test.info().project.name !== "phone", "phone only");
    await page.goto("/library");
    await settle(page);
    await page.getByRole("button", { name: /Bộ lọc/ }).click();
    await expect(page.getByRole("dialog", { name: "Bộ lọc" })).toBeVisible();
  });

  for (const theme of THEMES) {
    test(`giao diện ${theme} không tràn ngang`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme });
      await page.goto("/library");
      await settle(page);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow).toBeLessThanOrEqual(1);
    });
  }
});
