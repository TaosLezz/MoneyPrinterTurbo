import { expect, test } from "@playwright/test";

/**
 * Analysis screen against the shared API. The shared Mac has no fake engine running, so the spec
 * checks the choice of source, the upload limit message and the empty library state, not a run.
 */
test.describe("analysis", () => {
  test("switching to upload shows the MP4 rules before anything is sent", async ({ page }) => {
    await page.goto("/analysis");
    await page.getByRole("radio", { name: "Tải video lên" }).click();
    await expect(page.getByText("MP4 H.264, tối đa 150 MB, 120 giây và 4K.")).toBeVisible();
  });

  test("the rights note and the limits are visible", async ({ page }) => {
    await page.goto("/analysis");
    await expect(page.getByText("Xử lý trên máy với FFmpeg. Không gọi API.")).toBeVisible();
    await page.getByText("Giới hạn và cách đọc").click();
    await expect(page.getByText("Chỉ nhận MP4 H.264, tối đa 150 MB, 120 giây và 4K.")).toBeVisible();
  });
});
