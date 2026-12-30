import { expect, test } from "@playwright/test";

/**
 * LoomLoom video source on /create/sources (fake service only: every /studio/loomloom call is mocked by the route,
 * nothing reaches LoomLoom). Desktop and phone projects. The flow: pick the source, see the price, confirm, start.
 */

const OPTIONS = {
  state: "ready",
  message: "",
  hint: "",
  models: [
    { id: "veo31fast", name: "Veo 3.1 Fast", price_short: "¥0.700/秒", price_detail: "¥0.700/秒" },
    { id: "klingv2", name: "Kling v2", price_short: "¥10.00–20.00/clip", price_detail: "¥10.00/条（5 秒）；¥20.00/条（10 秒）" },
  ],
  default_model: "veo31fast",
  aspect_ratios: ["9:16", "16:9"],
  max_scenes: 5,
  loaded_at: 0,
};
const QUOTE = {
  quote_token: "a".repeat(32),
  scenes: 1,
  model: "veo31fast",
  aspect: "9:16",
  task_count: 1,
  currency: "CNY",
  amount_text: "¥0.70",
  estimated: true,
  expires_at: 9999999999,
  consent: { signature: "b".repeat(64), text: "Dịch vụ này có thể tính phí." },
  coverage: null,
  prompts: ["biển"],
};

// LOOM_SCHEME=dark|light picks the colour scheme of the capture (screenshots for 05-V; default dark).
test.use({ colorScheme: process.env.LOOM_SCHEME === "light" ? "light" : "dark" });

test("chọn LoomLoom, xem giá, xác nhận rồi bắt đầu", async ({ page }, testInfo) => {
  let started: unknown = null;
  await page.route("**/api/v1/studio/loomloom/options**", (route) => route.fulfill({ json: OPTIONS }));
  await page.route("**/api/v1/studio/loomloom/runs", (route) => {
    if (route.request().method() === "POST") {
      started = route.request().postDataJSON();
      return route.fulfill({ json: { joined: false, run: { id: "r1", title: "Clip LoomLoom", state: "queued", stage: "Đang xếp hàng", can_cancel: true, can_resume: false, candidates: [], chosen: [] } } });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.route("**/api/v1/studio/classic/narration/consents", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/studio/classic/narration", (route) => route.fulfill({
    json: { id: "", state: "done", cached: true, sample: true, duration: 12.4, media_url: "/preview.mp3" },
  }));
  await page.route("**/preview.mp3", (route) => route.fulfill({ status: 204 }));
  let seconds: number | undefined;
  await page.route("**/api/v1/studio/loomloom/quote", (route) => {
    seconds = route.request().postDataJSON().narration_seconds;
    return route.fulfill({ json: { ...QUOTE, coverage: { narration_seconds: seconds, needed: 3, covered_seconds: 5, shortfall_seconds: 7.4 } } });
  });

  await page.addInitScript(() => sessionStorage.setItem("mpt.preset-handover", JSON.stringify({
    params: { voice_name: "vi-VN-HoaiMyNeural" },
  })));
  await page.goto("/create/sources");
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Đại dương");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  await page.getByRole("button", { name: "Nghe thử", exact: true }).click();
  await expect(page.getByText("Dài 12.4 giây")).toBeVisible();
  await page.getByRole("button", { name: /Hình ảnh/ }).click();
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /Shengsuan Cloud/ }).click();

  const heading = page.getByRole("heading", { name: "Clip từ LoomLoom" });
  await expect(heading).toBeVisible();
  await expect(page.getByText("Giá tham khảo ¥0.700/giây")).toBeVisible();
  const model = page.getByRole("combobox", { name: "Model", exact: true });
  await model.click();
  await page.getByRole("option", { name: /Kling v2/ }).click();
  await expect(page.getByText("Giá tham khảo ¥10.00/clip (5 giây) · ¥20.00/clip (10 giây)")).toBeVisible();
  await model.click();
  await page.getByRole("option", { name: /Veo 3.1 Fast/ }).click();
  await page.getByRole("button", { name: "Xem giá" }).click();
  await expect(page.getByText("Ước tính ¥0.70 cho 1 clip")).toBeVisible();

  expect(seconds).toBe(12.4);
  await expect(page.getByText(/cần 3 cảnh.*Còn thiếu khoảng 7.4 giây/)).toBeVisible();

  const start = page.getByRole("button", { name: "Bắt đầu dựng clip" });
  await expect(start).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý/ }).check();
  await start.click();
  await expect(page.getByText(/Clip LoomLoom · Đang xếp hàng/)).toBeVisible();
  expect(started).toEqual({ quote_token: "a".repeat(32), signature: "b".repeat(64), confirm: true });

  await page.screenshot({ path: testInfo.outputPath("loomloom.png"), fullPage: true });
});
