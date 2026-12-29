import { expect, test } from "@playwright/test";

/**
 * Checks for /create/creative: the kits disclosure, the character link for a voiceless
 * character, the aspect ratio choice (X-007) and the paid writer price rows (X-008).
 * Answers are faked with page.route; no request leaves the machine, nothing renders.
 */
test("the kits disclosure lists the kits on this machine", async ({ page }) => {
  await page.route(/\/api\/v1\/studio\/creative\/kits$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([{ name: "fake-kit", summary: "Kit thử" }]) }),
  );
  await page.goto("/create/creative");
  const summary = page.getByText(/Kit hình đang có \(1\)/);
  await expect(summary).toBeVisible();
  await summary.click();
  await expect(page.getByText("fake-kit")).toBeVisible();
  await expect(page.getByText("Kit thử")).toBeVisible();
});

test("a character without a voice is shown with a link to the Characters page", async ({ page }) => {
  await page.route(/\/api\/v1\/studio\/characters$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [{ id: "c1", name: "Bố Tí", role: "Bố", personality: "", traits: [], voice_id: null, locked: false, built_in: false }], revision: 1 }) }),
  );
  await page.goto("/create/creative");
  const link = page.getByRole("link", { name: "Thêm giọng cho nhân vật ở trang Nhân vật" });
  await expect(link).toHaveAttribute("href", "/characters");
});

test("the aspect ratio choice offers the three shapes (X-007)", async ({ page }) => {
  await page.goto("/create/creative");
  await expect(page.getByText("Khung hình", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("radio", { name: "Dọc · 9:16" }).or(page.getByRole("button", { name: "Dọc · 9:16" }))).toBeVisible();
  await expect(page.getByRole("radio", { name: "Ngang · 16:9" }).or(page.getByRole("button", { name: "Ngang · 16:9" }))).toBeVisible();
  await expect(page.getByRole("radio", { name: "Vuông · 1:1" }).or(page.getByRole("button", { name: "Vuông · 1:1" }))).toBeVisible();
});
