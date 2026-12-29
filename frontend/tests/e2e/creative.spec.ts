import { expect, test } from "@playwright/test";

/**
 * /create/creative against the shared servers. The spec asserts only what the page must
 * do whatever the writers are: the topic box, the honest writer answer, no fake starts.
 */
test("creative page shows the topic box, the count and the length", async ({ page }) => {
  await page.goto("/create/creative");
  await expect(page.getByRole("textbox", { name: "Chủ đề" })).toBeVisible();
  await expect(page.getByRole("spinbutton", { name: "Số phim" })).toHaveValue("1");
  await expect(page.getByRole("spinbutton", { name: "Độ dài mỗi phim" })).toHaveValue("30");
});

test("without a ready writer the start button stays off and the missing part is said once", async ({ page }) => {
  await page.goto("/create/creative");
  const writers = await page.request.get("/api/v1/studio/creative/writers");
  const body = (await writers.json()) as { ready: boolean };
  const start = page.getByRole("button", { name: /Bắt đầu viết|Viết và dựng bản nháp/ });
  if (body.ready) {
    await expect(start).toBeEnabled();
  } else {
    await expect(start).toBeDisabled();
    await expect(page.getByText("Còn thiếu")).toBeVisible();
    await expect(page.getByRole("link", { name: "Mở Cài đặt" })).toHaveAttribute("href", "/settings/llm");
  }
});

test("an empty topic is refused before anything is sent", async ({ page }) => {
  let sent = false;
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes("/creative/requests")) sent = true;
  });
  await page.goto("/create/creative");
  const start = page.getByRole("button", { name: /Bắt đầu viết|Viết và dựng bản nháp/ });
  if (await start.isDisabled()) {
    // No writer is ready: the button itself is off, which is the honest state.
    await expect(start).toBeDisabled();
  } else {
    await start.click();
    await expect(page.getByText("Nhập chủ đề để bắt đầu.")).toBeVisible();
  }
  expect(sent).toBe(false);
});

test("the creative page has no horizontal scroll", async ({ page }) => {
  await page.goto("/create/creative");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
});

test("the three parts live in the URL: a reload keeps the tab", async ({ page }) => {
  await page.goto("/create/creative?tab=models");
  await expect(page.getByRole("tab", { name: "Mô hình 3D" })).toHaveAttribute("data-state", "active");
  await page.reload();
  await expect(page.getByRole("tab", { name: "Mô hình 3D" })).toHaveAttribute("data-state", "active");
  await page.getByRole("tab", { name: "Phân cảnh" }).click();
  await expect(page).toHaveURL(/tab=scenes/);
});

test("the storyboards tab lists written storyboards and opens the editor", async ({ page }) => {
  const response = await page.request.get("/api/v1/studio/creative/storyboards");
  const boards = (await response.json()) as Array<{ id: string; origin: string; title: string }>;
  test.skip(boards.length === 0, "no storyboard on this machine");
  const made = boards.find((b) => b.origin === "made") ?? boards[0];
  await page.goto("/create/creative?tab=scenes");
  await expect(page.getByText(made.title).first()).toBeVisible();
  await page.goto(`/create/creative?tab=scenes&board=${encodeURIComponent(made.id)}`);
  await expect(page.getByRole("button", { name: "Lưu thành bản mới" })).toBeDisabled();
  await expect(page.getByRole("heading", { name: "Cảnh" }).or(page.getByText("Cảnh", { exact: true }))).toBeVisible();
  await expect(page.getByRole("button", { name: "Dựng bản nháp" })).toBeVisible();
});

test("the models tab asks for a .glb with a licence and shows the guide", async ({ page }) => {
  await page.goto("/create/creative?tab=models");
  await expect(page.getByLabel("File .glb")).toBeVisible();
  await expect(page.getByLabel("Giấy phép")).toBeVisible();
  await expect(page.getByText("Hướng dẫn chuẩn bị file")).toBeVisible();
  await page.getByText("Hướng dẫn chuẩn bị file").click();
  await expect(page.getByText("Định dạng:", { exact: false })).toBeVisible();
});

test("phone: no horizontal scroll on any part", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const tab of ["topic", "scenes", "models"]) {
    await page.goto(`/create/creative?tab=${tab}`);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    expect(overflow, tab).toBe(false);
  }
});
