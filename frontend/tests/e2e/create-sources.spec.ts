import { expect, test } from "@playwright/test";

/**
 * Video từ nhiều nguồn (/create/sources). Desktop and phone projects.
 * Fills the form, sees the missing list, uploads a tiny generated file as a material and restores a draft after a reload.
 * It never starts a generation: the flow stops at the admission check. No provider is called.
 */

const TINY_PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

test("the topic, the missing list and the draft survive a reload", async ({ page }) => {
  await page.goto("/create/sources");
  await expect(page.getByRole("navigation", { name: "Các bước" })).toBeVisible();

  const topic = page.getByRole("textbox", { name: "Chủ đề video" });
  await topic.fill("Vì sao cà phê làm tỉnh táo");
  await expect(topic).toHaveValue("Vì sao cà phê làm tỉnh táo");

  // Clearing the topic and the script brings the first missing entry, and it jumps back to the field.
  await topic.fill("");
  await page.getByRole("button", { name: /Xóa kịch bản/ }).click();
  const missing = page.getByRole("button", { name: /Nhập chủ đề hoặc kịch bản/ });
  await expect(missing).toBeVisible({ timeout: 10_000 });
  await topic.fill("Vì sao cà phê làm tỉnh táo");
  await expect(missing).toHaveCount(0, { timeout: 10_000 });

  // The draft is kept across a reload. The draft is written 800 ms after the last edit (useLocalDraft),
  // so the test waits for that write instead of reloading inside the debounce window.
  await expect
    .poll(() => page.evaluate(() => Object.values(window.localStorage).some((v) => String(v).includes("Vì sao cà phê làm tỉnh táo"))))
    .toBe(true);
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue("Vì sao cà phê làm tỉnh táo");
  await expect(page.getByText("Đã khôi phục bản nháp")).toBeVisible();
});

test("a generated file uploads as a material and shows its name count", async ({ page }) => {
  await page.goto("/create/sources");
  await page.getByRole("button", { name: /Hình ảnh/ }).click();
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /Tệp cục bộ/ }).click();

  const input = page.locator('input[type="file"][accept^="video"]');
  await input.setInputFiles({ name: "mau.png", mimeType: "image/png", buffer: TINY_PNG });
  await expect(page.getByText("Đã chọn 1 tệp.")).toBeVisible({ timeout: 20_000 });
});

test("the step rail moves between steps and the summary stays", async ({ page }) => {
  await page.goto("/create/sources");
  for (const name of ["Giọng đọc", "Nhạc", "Phụ đề", "Xuất video", "Kịch bản"]) {
    await page.getByRole("button", { name: new RegExp(`^\\d+\\s*${name}`) }).click();
    await expect(page.getByRole("button", { name: new RegExp(`^\\d+\\s*${name}`) })).toHaveAttribute("aria-current", "step");
  }
  // The summary is one shared component: on every width it is in the page (phones: the bottom bar holds the button).
  await expect(page.getByRole("heading", { name: "Sẽ tạo", exact: true })).toBeVisible();
});

test("the subtitle preview draws with the video's own font file", async ({ page }) => {
  await page.goto("/create/sources");
  await page.getByRole("button", { name: /^\d+\s*Phụ đề/ }).click();
  const preview = page.getByLabel("Xem trước phụ đề");
  await expect(preview).toBeVisible();
  // The font is served by the API (catalogue FontOut.url) and declared in the page, not a browser font.
  const fontFace = await page.locator("style").evaluateAll((nodes) => nodes.map((n) => n.textContent ?? "").join("\n"));
  expect(fontFace).toContain("/api/v1/studio/media/fonts/");
  await expect(preview).toHaveAttribute("data-font", /\.ttf|\.ttc|\.otf/);
});

test("listening to the voice is refused until there is text to say", async ({ page }) => {
  await page.goto("/create/sources");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  // Nothing is started: no topic, so the preview says what is missing and its button is off.
  await expect(page.getByText("Chưa có lời đọc để nghe thử.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Nghe thử", exact: true })).toBeDisabled();
});

const OK_CHECK = {
  ok: true,
  problems: [],
  consents: [],
  notices: [],
  signature: "a".repeat(64),
  quotes: "none",
};

test("the step is in the URL: a reload keeps it", async ({ page }) => {
  await page.goto("/create/sources");
  await page.getByRole("button", { name: /^\d+\s*Phụ đề/ }).click();
  await expect(page).toHaveURL(/[?&]step=subtitle/);
  await page.reload();
  await expect(page.getByRole("button", { name: /^\d+\s*Phụ đề/ })).toHaveAttribute("aria-current", "step");
});

test("start goes to the queue entry of the faked answer", async ({ page }) => {
  // The network answers are faked here: no generation runs. Only the redirect is under test.
  await page.route("**/api/v1/studio/classic/check**", (route) => route.fulfill({ json: OK_CHECK }));
  await page.route("**/api/v1/studio/classic/generate", (route) => route.fulfill({ json: { task_id: "fake-task-05o" } }));
  await page.goto("/create/sources?topic=Vì%20sao%20cà%20phê%20làm%20tỉnh%20táo");
  const start = page.getByRole("button", { name: "Tạo video", exact: true }).first();
  await expect(start).toBeEnabled({ timeout: 10_000 });
  await start.click();
  await expect(page).toHaveURL(/\/queue\?job=fake-task-05o/, { timeout: 10_000 });
});

test("a paid voice shows its consent and notice; the tick is cleared by a changed input", async ({ page }) => {
  const consent = { flag: "useapi_voice", label: "Giọng đọc trên useapi.net", kind: "named", cost: "Giọng này trừ credit.", sent: "Lời đọc được gửi tới useapi.net.", signature: "b".repeat(64), estimate: { text: "Chưa biết giá" } };
  await page.route("**/api/v1/studio/classic/check**", (route) =>
    route.fulfill({
      json: {
        ...OK_CHECK,
        consents: [consent],
        notices: [{ provider: "llm", part: "script", label: "Viết kịch bản bằng AI", sent: "Chủ đề được gửi.", cost: "Trừ số dư.", estimate: { text: "chưa biết giá" } }],
      },
    }),
  );
  await page.goto("/create/sources?topic=Cà%20phê");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  const tick = page.getByRole("checkbox", { name: consent.label });
  await expect(tick).toBeVisible({ timeout: 10_000 });
  await tick.click();
  await expect(tick).toBeChecked();
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Cà phê buổi sáng");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  await expect(page.getByRole("checkbox", { name: consent.label })).not.toBeChecked({ timeout: 10_000 });
});
