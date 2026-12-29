import { expect, test } from "@playwright/test";

// Runs against the shared servers (web 8617, API 8618). Reads the real job list; the examples are
// created through the real background runner (see ui/shots/07-B/make_fake_jobs.py), never as fake HTTP answers.
test("queue: sections, row detail with log, keys and closing", async ({ page }) => {
  await page.goto("/queue");
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hàng đợi");

  const running = page.getByRole("region", { name: "Đang chạy" });
  if (await running.count()) {
    await expect(running.getByRole("progressbar").first()).toBeVisible();
  }

  // Keyboard: J moves to the first row and opens its detail in the side panel.
  if (!(await page.locator("[data-job-id]").count())) test.skip(true, "No work in the queue on the shared server");
  await page.keyboard.press("j");
  await expect(page).toHaveURL(/\?job=/);
  const panel = page.getByRole("dialog");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { name: /.+/ }).first()).toBeVisible();

  // The log is filtered for this run and can be copied.
  await expect(panel.getByRole("button", { name: /Sao chép nhật ký|Đã sao chép nhật ký/ })).toBeVisible();

  // Escape closes the panel and removes the job from the address.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page).not.toHaveURL(/\?job=/);
});

test("queue: cancel asks first and says what happens", async ({ page }) => {
  await page.goto("/queue");
  await page.waitForLoadState("networkidle");
  const cancel = page.getByRole("button", { name: "Hủy việc" }).first();
  if (!(await cancel.count())) test.skip(true, "No running or waiting job on the shared server");
  await cancel.click();
  const dialog = page.getByRole("alertdialog").or(page.getByRole("dialog"));
  await expect(dialog).toContainText("Video chưa xong sẽ không được tạo");
  await dialog.getByRole("button", { name: "Giữ việc" }).click();
  await expect(dialog).toHaveCount(0);
});
