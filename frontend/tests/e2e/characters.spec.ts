import { expect, test } from "@playwright/test";

// Runs against the shared servers (web 8617, API 8618). Read-only: it opens screens and forms but saves nothing,
// and it never starts a cast or an audition (no provider calls, no GPU work).
test("characters: list, built-in cast, new-character form and the cast entry", async ({ page }) => {
  await page.goto("/characters");
  await expect(page.getByRole("button", { name: "Thêm nhân vật" }).first()).toBeVisible();

  const list = page.getByRole("list", { name: "Danh sách nhân vật" });
  await expect(list.first()).toBeVisible();

  // Built-in characters are listed and say plainly that they cannot be deleted.
  const firstRow = list.first().getByRole("button").first();
  await firstRow.click();
  // The character opens as a view (voice, preview, where it is used): in the right pane on wide screens, in a sheet on phones.
  await expect(page.getByRole("button", { name: "Sửa" })).toBeVisible();
  // "Sửa" opens the form. The form is in #main on wide screens and in a sheet (outside #main) on phones: look at the page.
  await page.getByRole("button", { name: "Sửa" }).click();
  await expect(page.getByLabel("Tên")).toBeVisible();
  // On phones the editor is a sheet over the page: close it before using the header buttons.
  if ((page.viewportSize()?.width ?? 1440) < 640) {
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  }

  // New character: the form shows name, role, personality, traits and a voice picker with a lock switch.
  await page.getByRole("button", { name: "Thêm nhân vật" }).first().click();
  await expect(page.getByLabel("Tên")).toBeVisible();
  await expect(page.getByLabel("Tính cách")).toBeVisible();
  await expect(page.getByRole("switch", { name: "Khóa giọng" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Thêm nhân vật" }).last()).toBeDisabled();

  if ((page.viewportSize()?.width ?? 1440) < 640) {
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  }
  // The cast entry opens the rules and audition panel. The audition button is shown; nothing is started.
  await page.getByRole("button", { name: "Tự chọn giọng" }).first().click();
  await expect(page.getByRole("heading", { name: "Tự chọn giọng" }).last()).toBeVisible();
  await expect(page.getByRole("button", { name: "Chọn theo quy tắc" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Thử giọng bằng máy" })).toBeVisible();
});
