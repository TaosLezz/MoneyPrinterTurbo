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
    { id: "veo31fast", name: "Veo 3.1 Fast", price_short: "¥0.700/giây", price_detail: "¥0.700/giây" },
    { id: "klingv2", name: "Kling v2", price_short: "¥10.00–20.00/clip", price_detail: "" },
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

test("chọn LoomLoom, xem giá, xác nhận rồi bắt đầu", async ({ page }) => {
  let started: unknown = null;
  await page.route("**/api/v1/studio/loomloom/options**", (route) => route.fulfill({ json: OPTIONS }));
  await page.route("**/api/v1/studio/loomloom/runs", (route) => {
    if (route.request().method() === "POST") {
      started = route.request().postDataJSON();
      return route.fulfill({ json: { joined: false, run: { id: "r1", title: "Clip LoomLoom", state: "queued", stage: "Đang xếp hàng", can_cancel: true, can_resume: false, candidates: [], chosen: [] } } });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.route("**/api/v1/studio/loomloom/quote", (route) => route.fulfill({ json: QUOTE }));

  await page.goto("/create/sources");
  await page.getByRole("button", { name: /Hình ảnh/ }).click();
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /LoomLoom/ }).click();

  const heading = page.getByRole("heading", { name: "Clip từ LoomLoom" });
  await expect(heading).toBeVisible();
  await page.getByRole("button", { name: "Xem giá" }).click();
  await expect(page.getByText("Ước tính ¥0.70 cho 1 clip")).toBeVisible();

  const start = page.getByRole("button", { name: "Bắt đầu dựng clip" });
  await expect(start).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý/ }).check();
  await start.click();
  await expect(page.getByText("Đang xếp hàng")).toBeVisible();
  expect(started).toEqual({ quote_token: "a".repeat(32), signature: "b".repeat(64), confirm: true });

  await page.screenshot({ path: test.info().outputPath("loomloom.png"), fullPage: true });
});
