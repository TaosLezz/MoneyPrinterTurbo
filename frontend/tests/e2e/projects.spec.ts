import { expect, test } from "@playwright/test";
import { settle } from "./helpers";

// Runs against the shared servers (web 8617, API 8618). Reads the real projects (finished films).
test("projects: grid, search, open a project, versions and files", async ({ page }) => {
  await page.goto("/projects");
  await settle(page);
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
  const file = { name: "loi.txt", kind: "text", size: 100, url: "/loi.txt" };
  const project = { id: "classic:deletable", engine: "classic", title: "Bản nháp", state: "failed",
    outputs: [], facts: {}, stages: [], can_delete: true };
  await page.route("**/studio/projects?**", (route) => route.fulfill({ json: { projects: [project], total: 1, next_cursor: null } }));
  await page.route("**/studio/projects/classic*", (route) => route.fulfill({ json: { project, files: [file] } }));
  await page.goto("/projects");
  await page.getByRole("button", { name: "Thêm việc: Bản nháp" }).click();
  await page.getByRole("menuitem", { name: "Xóa dự án" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Các file sau sẽ bị xóa");
  await expect(dialog).toContainText(file.name);
  await dialog.getByRole("button", { name: "Giữ lại" }).click();
  await expect(dialog).toHaveCount(0);
});

test("projects: phone tap targets are at least 40 px", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/projects");
  await settle(page);
  const card = page.locator("article").first();
  await card.waitFor({ state: "visible", timeout: 5000 }).catch(() => undefined);
  if (!(await card.count())) test.skip(true, "No projects on the shared server");
  const box = await card.getByRole("button", { name: /Thêm việc:/ }).boundingBox();
  expect(box?.width ?? 0).toBeGreaterThanOrEqual(40);
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(40);
});

test("projects: retry opens the returned project", async ({ page }) => {
  const old = { id: "local-series:old", engine: "local-series", title: "Bản cũ", state: "failed",
    stages: [], facts: {}, outputs: [], can_retry: true };
  const next = { ...old, id: "local-series:new", title: "Bản mới", state: "queued", can_retry: false };
  await page.route("**/studio/projects/local-series*", (route) => {
    const project = route.request().url().endsWith("new") ? next : old;
    return route.fulfill({ json: { project, files: [], can_reveal: false } });
  });
  await page.route("**/studio/jobs/*/retry", (route) => route.fulfill({ json: next }));
  await page.goto("/projects/local-series%3Aold");
  await page.getByRole("button", { name: "Chạy lại" }).click();
  await expect(page).toHaveURL(/projects\/local-series%3Anew/);
  await expect(page.getByRole("button", { name: "Đổi tên dự án: Bản mới" })).toBeVisible();
});
