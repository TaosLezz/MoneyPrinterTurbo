import { expect, test, type Page } from "@playwright/test";

// C-199 / C-168: an old settings preset (already read and checked by the server) is applied to the create form.
// Offline: the handover is written the way the Settings screen writes it (sessionStorage, read once on the create page).
// Nothing is generated and nothing is sent to a provider.
const PRESET = {
  params: { video_subject: "Biển sâu buổi tối", video_language: "vi-VN", video_clip_duration: 4 },
  invalid: [{ field: "video_clip_duration", reason: "Giá trị không hợp lệ, giữ mặc định." }],
  unknown: ["not_a_field"],
};

async function handOverPreset(page: Page) {
  await page.goto("/create/sources");
  const topic = page.getByRole("textbox", { name: "Chủ đề video" });
  await topic.fill("Chủ đề đang viết dở");
  await expect.poll(() => page.evaluate(() =>
    JSON.parse(localStorage.getItem("create-sources.draft") ?? "null")?.data.video_subject,
  )).toBe("Chủ đề đang viết dở");
  await page.evaluate((preset) => sessionStorage.setItem("mpt.preset-handover", JSON.stringify(preset)), PRESET);
  await page.reload();
  await expect(topic).toHaveValue("Chủ đề đang viết dở");
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("mpt.preset-handover"))).toBeNull();
}

test.describe("Thiết lập cũ: áp dụng vào trang Tạo video", () => {
  test("with a draft that has content, the user is asked inline before it is replaced", async ({ page }) => {
    await handOverPreset(page);
    await expect(page.getByText("Thay bản nháp hiện tại bằng cấu hình đã chọn?")).toBeVisible();
    // Nothing is replaced until the person says yes.
    await expect(page.getByLabel("Chủ đề video")).toHaveValue("Chủ đề đang viết dở");
    await page.getByRole("button", { name: "Giữ bản nháp" }).click();
    await expect(page.getByLabel("Chủ đề video")).toHaveValue("Chủ đề đang viết dở");
  });

  test("replacing the draft applies the preset and lists what was not applied", async ({ page }) => {
    await handOverPreset(page);
    await page.getByRole("button", { name: "Thay bản nháp" }).click();
    await expect(page.getByLabel("Chủ đề video")).toHaveValue("Biển sâu buổi tối");
    await expect(page.getByText("Giá trị không hợp lệ, giữ mặc định.")).toBeVisible();
  });
});
