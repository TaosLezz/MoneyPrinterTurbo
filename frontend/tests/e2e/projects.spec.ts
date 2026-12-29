import { expect, test } from "@playwright/test";

// Runs against the shared servers (web 8617, API 8618). Reads the real projects (finished films).
test("projects: grid, search, open a project, versions and files", async ({ page }) => {
  await page.goto("/projects");
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Video của bạn.")).toBeVisible();
  await expect(page.getByText("Video của bạn.")).toBeVisible();

  await page.getByRole("searchbox").fill("khong co ten nay xyz");
  await expect(page.getByText("Không có dự án khớp")).toBeVisible();
  await page.getByRole("button", { name: "Xóa bộ lọc" }).click();

  const first = page.locator("article").first();
  await first.waitFor({ state: "visible", timeout: 5000 }).catch(() => undefined);
  if (!(await first.count())) test.skip(true, "No finished projects on the shared server");
  await first.getByRole("button").first().click();
  await expect(page).toHaveURL(/\/projects\/.+/);
  await expect(page.getByRole("region", { name: "Xem trước" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Tệp" }).or(page.getByRole("heading", { name: "File" }))).toBeVisible();
});

test("projects: delete lists the files before it asks", async ({ page }) => {
  await page.goto("/projects");
  await page.waitForLoadState("networkidle");
  const deleteButton = page.getByRole("button", { name: /Xóa dự án:/ }).first();
  if (!(await deleteButton.count())) test.skip(true, "No projects to delete");
  await deleteButton.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Các file sau sẽ bị xóa");
  await dialog.getByRole("button", { name: "Giữ lại" }).click();
  await expect(dialog).toHaveCount(0);
});

test("projects: phone tap targets are at least 40 px", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/projects");
  await page.waitForLoadState("networkidle");
  const card = page.locator("article").first();
  await card.waitFor({ state: "visible", timeout: 5000 }).catch(() => undefined);
  if (!(await card.count())) test.skip(true, "No projects on the shared server");
  const box = await card.getByRole("button", { name: /Xóa dự án:/ }).boundingBox();
  expect(box?.width ?? 0).toBeGreaterThanOrEqual(40);
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(40);
});
