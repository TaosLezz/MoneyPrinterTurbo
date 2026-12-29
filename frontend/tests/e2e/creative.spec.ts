import { expect, test } from "@playwright/test";

/**
 * /create/creative against the shared servers. The spec asserts only what the page must
 * do whatever the writers are: the topic box, the honest writer answer, no fake starts.
 */
test("creative page shows the topic box, the count and the length", async ({ page }) => {
  await page.goto("/create/creative");
  await expect(page.getByRole("textbox", { name: "Chủ đề", exact: true })).toBeVisible();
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
    await expect(page.getByText("Còn thiếu", { exact: true }).first()).toBeVisible();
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

test("the topic and the options stay editable while the writer has no key", async ({ page }) => {
  await page.goto("/create/creative");
  const topic = page.getByRole("textbox", { name: "Chủ đề", exact: true });
  await expect(topic).toBeEditable();
  await topic.fill("Vì sao đại dương có màu xanh?");
  await expect(topic).toHaveValue("Vì sao đại dương có màu xanh?");
  await expect(page.getByRole("spinbutton", { name: "Số phim" })).toBeEditable();
  await page.getByRole("spinbutton", { name: "Số phim" }).fill("2");
  await expect(page.getByRole("spinbutton", { name: "Số phim" })).toHaveValue("2");
});

test("the series section lists series and the start button waits for a topic", async ({ page }) => {
  await page.goto("/create/creative");
  await expect(page.getByRole("heading", { name: "Loạt 5 phim ngắn" })).toBeVisible();
  const series = page.getByRole("textbox", { name: "Chủ đề loạt phim" });
  await expect(series).toBeEditable();
  const start = page.getByRole("button", { name: "Tạo 5 phim", exact: true });
  await expect(start).toBeDisabled();
  await series.fill("Bí ẩn đại dương");
  await expect(start).toBeEnabled();
  // never click here: a start runs the writer and the renderer
});

test("the models tab takes a .glb file into the form without uploading it", async ({ page }) => {
  await page.goto("/create/creative?tab=models");
  await page.getByLabel("File .glb").setInputFiles("../shots/05-Q/fixture-fox.glb").catch(async () => {
    // the file path is relative to the frontend folder of this worktree
    await page.getByLabel("File .glb").setInputFiles("../../ui/shots/05-Q/fixture-fox.glb");
  });
  // the name field takes the file's stem ("fixture-fox"): that is how the form shows the file was taken
  await expect(page.locator("#model-name")).toHaveValue("fixture-fox");
  await expect(page.getByRole("button", { name: "Thêm vào thư viện" })).toBeEnabled();
  // no click on "Thêm vào thư viện": the library stays as it is
});

test("the trial storyboard takes a model, a scene and a time, and opens the scene (fake, no render)", async ({ page }) => {
  let posted: unknown = null;
  await page.route("**/api/v1/studio/creative/models/*/trial", async (route) => {
    posted = route.request().postDataJSON();
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ token: "fake-token" }) });
  });
  await page.goto("/create/creative?tab=models");
  const trial = page.getByRole("button", { name: "Tạo video thử" });
  const models = await page.request.get("/api/v1/studio/creative/models");
  const list = (await models.json()) as unknown[];
  const count = Array.isArray(list) ? list.length : 0;
  test.skip(count === 0, "no models on this machine");
  await expect(page.getByLabel("Khung cảnh")).toBeVisible();
  await expect(page.getByLabel("Thời điểm")).toBeVisible();
  await trial.click();
  await expect(page).toHaveURL(/tab=scenes&board=fake-token/);
  expect(posted).toEqual({ place: "jungle", time: "day" });
});

test("an empty model library offers the starter set and downloads it only on the button (fake, no network)", async ({ page }) => {
  let starterCalls = 0;
  await page.route(/\/api\/v1\/studio\/creative\/models$/, async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
    return route.continue();
  });
  await page.route("**/api/v1/studio/creative/models/starter", async (route) => {
    starterCalls += 1;
    await route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
  });
  await page.goto("/create/creative?tab=models");
  await expect(page.getByRole("heading", { name: "Bộ mẫu khởi đầu" })).toBeVisible();
  expect(starterCalls).toBe(0);
  await page.getByRole("button", { name: "Tải bộ mẫu khởi đầu" }).click();
  await expect(page.getByText("Đã thêm bộ mẫu.")).toBeVisible();
  expect(starterCalls).toBe(1);
});
