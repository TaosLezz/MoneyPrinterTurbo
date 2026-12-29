import { expect, test } from "@playwright/test";

// Runs against the shared servers (web 8617, API 8618). Reads the real voice list; no mocked answers.
// Makes no preview or compare request, so the Edge TTS budget is not used here.
test("voices: sentence, list keys, filters, details and a clone step", async ({ page }) => {
  await page.goto("/voices");
  await expect(page.locator("#main").getByRole("heading", { level: 2, name: "Danh sách giọng" })).toBeAttached();

  const sample = page.locator("#voice-sample");
  await sample.fill("Xin chào, đây là câu nghe thử.");
  await expect(sample).toHaveValue("Xin chào, đây là câu nghe thử.");

  const list = page.getByRole("listbox", { name: "Danh sách giọng" });
  await expect(list).toBeVisible();
  await list.focus();
  await page.keyboard.press("ArrowDown");
  // Below 1280 px a selected voice opens its details as a dialog (modal), so the list is hidden behind it.
  const narrow = (page.viewportSize()?.width ?? 1440) < 1280;
  if (narrow) {
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
  } else {
    await expect(list).toHaveAttribute("aria-activedescendant", /-\d+$/);
  }

  // On phones the tabs live in the filter sheet.
  if (narrow) await page.getByRole("button", { name: "Lọc", exact: true }).click();
  const nav = page.getByRole("navigation", { name: "Nhóm giọng" });
  await nav.getByRole("button", { name: /Yêu thích/ }).click();
  await expect(nav.getByRole("button", { name: /Yêu thích/ })).toHaveAttribute("aria-current", "true");
  await nav.getByRole("button", { name: /Tất cả/ }).click();
  await expect(nav.getByRole("button", { name: /Tất cả/ })).toHaveAttribute("aria-current", "true");
  if (narrow) await page.keyboard.press("Escape");

  await page.getByRole("textbox", { name: "Tìm giọng" }).fill("nam");
  await expect(list).toBeVisible();

  await page.getByRole("button", { name: "Tạo hồ sơ giọng" }).click();
  await expect(page.getByRole("dialog", { name: "Tạo hồ sơ giọng" })).toBeVisible();
  await page.keyboard.press("Escape");
});
