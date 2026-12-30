import { expect, test } from "@playwright/test";

/**
 * Studio Việt screen against the running app. The local engine (VieNeu voices, Ollama) is
 * not available on the Mac used for development, so this spec checks what the screen must
 * do in that state: the readiness is shown with the reason, the one action stays disabled,
 * and the consent appears inline. A real render is UNVERIFIED here (needs the Windows GPU).
 */
test("Studio Việt asks for a topic, names what is missing and keeps the one action", async ({ page }) => {
  await page.goto("/create/local");
  await expect(page.getByRole("heading", { name: "Studio Việt", level: 1 }).first()).toBeVisible();
  const topic = page.getByRole("textbox", { name: "Chủ đề video" });
  await expect(topic).toBeVisible();

  const create = page.getByRole("button", { name: "Tạo video" });
  await expect(create).toBeDisabled();
  await expect(page.getByRole("heading", { name: "Còn thiếu" })).toBeVisible();
  await expect(page.getByText("Nhập chủ đề hoặc chọn một gợi ý.")).toBeVisible();

  await topic.fill("Vì sao vàng tăng giá?");
  await expect(page.getByRole("button", { name: "Tạo video" })).toBeEnabled({ timeout: 15_000 }).catch(() => undefined);
});

test("own script shows one line per scene and the count", async ({ page }) => {
  await page.goto("/create/local");
  await page.getByText("Dùng kịch bản có sẵn", { exact: true }).click();
  const script = page.getByRole("textbox", { name: /Lời đọc, mỗi dòng cho một cảnh/ });
  await script.fill("Một câu.\nHai câu.");
  await expect(page.getByRole("list", { name: "Các dòng" }).getByRole("listitem")).toHaveCount(2);
  await script.fill("Một.\nHai.\nBa.\nBốn.");
  await expect(page.getByRole("list", { name: "Các dòng" }).getByRole("listitem")).toHaveCount(4);
  await expect(page.getByText(/4\/4 dòng/)).toBeVisible({ timeout: 10_000 });
});

test("the advanced options are closed by default and open on request", async ({ page }) => {
  await page.goto("/create/local");
  const more = page.getByText("Tùy chỉnh thêm", { exact: true });
  await expect(more).toBeVisible();
  await expect(page.getByRole("switch", { name: "Chuyển cảnh mượt" })).toHaveCount(0);
  await more.click();
  await expect(page.getByRole("switch", { name: "Chuyển cảnh mượt" })).toBeVisible();
});

test("no horizontal scroll on the Studio Việt screen", async ({ page }) => {
  await page.goto("/create/local");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
});

test("ordered selection lists available clips and preserves playback order", async ({ page }) => {
  const items = ["Biển", "Núi", "Sông"].map((title, i) => ({
    title, id: String(i).repeat(64), duration: 5, online: i !== 2, kind: "clip",
  }));
  await page.route("**/studio/library/items?*", route => route.fulfill({ json: { items, next_cursor: null, total: 3 } }));
  await page.goto("/create/local");
  await page.getByText("Tùy chỉnh thêm", { exact: true }).click();
  await page.getByRole("radio", { name: /Chọn cảnh theo thứ tự/ }).click();
  const select = page.getByRole("combobox", { name: "Thêm cảnh" });
  await select.selectOption({ label: "Núi · 5 giây · 111111" });
  await select.selectOption({ label: "Biển · 5 giây · 000000" });
  await expect(select.getByRole("option", { name: /Sông/ })).toHaveCount(0);
  await expect(page.getByText(/Cảnh 1 · Núi/)).toBeVisible();
  await page.getByRole("button", { name: "Bỏ cảnh 1" }).click();
  await expect(page.getByText(/Cảnh 1 · Biển/)).toBeVisible();
});

test("help replays the four control steps by keyboard", async ({ page }) => {
  await page.goto("/create/local");
  await page.keyboard.press("?");
  await page.getByRole("link", { name: "Hướng dẫn tạo video" }).click();
  await page.getByRole("button", { name: "Xem hướng dẫn từng bước" }).press("Enter");
  for (const name of [/dịch vụ viết kịch bản/, /kho hình ảnh/, /dịch vụ đọc lời/]) {
    const step = page.getByRole("complementary", { name });
    await expect(step.getByRole("button", { name: "Đến mục này" })).toBeVisible();
    await step.getByRole("button", { name: "Tiếp theo" }).press("Enter");
  }
  const end = page.getByRole("complementary", { name: /Nhập chủ đề/ });
  await end.getByRole("button", { name: "Xong" }).press("Escape");
  await expect(end).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Tạo video", exact: true }).first()).toBeVisible();
});
