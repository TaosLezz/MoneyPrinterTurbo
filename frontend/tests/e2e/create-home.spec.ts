import { test, expect } from "./fixtures";
import { settle } from "./helpers";

const PLAN = {
  style: "local", engine: "local", reason: "Sẽ dựng bằng Studio Việt vì máy đã sẵn sàng.", seconds: 30, ratio: "9:16",
  count: 1, adjustments: [], warnings: [], consent: null, problems: [], voice_id: "Ly", voice_name: "Ly", script_used: false,
};

/** The engines are not started here: the plan and the start are answered by the test, the page is real. */
async function fakeEngine(page: import("@playwright/test").Page, plan: Record<string, unknown> = {}, started: Record<string, unknown> = {}) {
  const starts: Record<string, unknown>[] = [];
  await page.route("**/api/v1/studio/create/plan", (route) => route.fulfill({ json: { ...PLAN, ...plan } }));
  await page.route("**/api/v1/studio/create/quick", async (route) => {
    starts.push(route.request().postDataJSON());
    await route.fulfill({ json: { job_ids: ["vietnamese:thu"], project_id: null, batch_id: null, ...started } });
  });
  return starts;
}

test.describe("Trang tạo video", () => {
  test("gõ chủ đề, xem cách dựng, bấm tạo và tới hàng đợi", async ({ page }) => {
    const starts = await fakeEngine(page);
    await page.goto("/");
    await settle(page);
    const create = page.getByRole("button", { name: "Tạo video", exact: true });
    await expect(create).toBeDisabled();
    await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Tại sao vàng tăng giá?");
    await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible();
    await expect(page.getByText(/Giọng đọc: Ly/)).toBeVisible();
    await create.dblclick();
    await page.waitForURL(/\/queue\?job=vietnamese%3Athu/);
    expect(starts).toHaveLength(1);
    expect(starts[0]).toMatchObject({ topic: "Tại sao vàng tăng giá?", seconds: 30, ratio: "9:16", count: 1 });
    expect(String(starts[0].idempotency_key)).toMatch(/^home-/);
  });

  test("giới hạn số video theo kiểu, kể cả khi đổi kiểu", async ({ page }) => {
    const starts = await fakeEngine(page);
    const styles = [
      { style: "creative", label: "Phim hoạt hình AI", max_count: 50, home_max_count: 3 },
      { style: "review", label: "Review phim", max_count: 1, home_max_count: 1 },
    ];
    await page.route("**/api/v1/studio/create/options", (route) => route.fulfill({
      json: styles.map((item) => ({ ...item, state: "ready", seconds: { max: 60 }, line: "" })),
    }));
    await page.goto("/");
    await settle(page);
    const style = page.getByRole("button", { name: /^Phong cách:/ });
    const count = page.getByRole("button", { name: /^Số video:/ });
    await style.click();
    await page.getByRole("menuitemradio", { name: "Phim hoạt hình AI" }).click();
    await page.keyboard.press("Escape");
    await count.click();
    await expect(page.getByRole("menuitemradio")).toHaveText(["1 video", "2 video", "3 video"]);
    await page.getByRole("menuitemradio", { name: "3 video" }).click();
    await page.keyboard.press("Escape");
    await style.click();
    await page.getByRole("menuitemradio", { name: "Review phim" }).click();
    await page.keyboard.press("Escape");
    await expect(count).toHaveText("1 video");
    await count.click();
    await expect(page.getByRole("menuitemradio")).toHaveText(["1 video"]);
    await page.keyboard.press("Escape");
    await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Vàng");
    await page.getByRole("button", { name: "Tạo video", exact: true }).click();
    await expect.poll(() => starts.length).toBe(1);
    expect(starts[0]).toMatchObject({ style: "review", count: 1 });
  });

  test("Ctrl+Enter bắt đầu; nhiều video tới trang lô", async ({ page }) => {
    const starts = await fakeEngine(page, { count: 5 }, { job_ids: [], batch_id: "lo-1" });
    await page.goto("/");
    await settle(page);
    const topic = page.getByRole("textbox", { name: "Chủ đề video" });
    await topic.fill("Tại sao vàng tăng giá?");
    await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible();
    await topic.press("Control+Enter");
    await page.waitForURL(/\/create\/batch\?id=lo-1/);
    expect(starts).toHaveLength(1);
  });

  test("kịch bản dán vào được giữ nguyên và gửi đi", async ({ page }) => {
    const starts = await fakeEngine(page, { script_used: true });
    await page.goto("/");
    await settle(page);
    const script = "Vì sao vàng tăng giá\nNgười ta mua vàng khi lo lắng.\nNgân hàng trung ương cũng mua.\nNên giá đi lên.";
    await page.getByRole("textbox", { name: "Chủ đề video" }).evaluate((el, text) => {
      const data = new DataTransfer();
      data.setData("text", text);
      el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
    }, script);
    await page.getByRole("button", { name: "Dùng làm kịch bản" }).click();
    await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue("Vì sao vàng tăng giá");
    await expect(page.getByText("Kịch bản đã dán: 4 dòng.")).toBeVisible();
    await expect(page.getByText("Sẽ dựng bằng Studio Việt")).toBeVisible();
    await page.getByRole("button", { name: "Tạo video", exact: true }).click();
    await page.waitForURL(/\/queue/);
    expect(starts[0].script).toBe(script);
  });

  test("thiếu thành phần: nói rõ và dẫn tới đúng chỗ cài đặt", async ({ page }) => {
    await fakeEngine(page, { problems: [{ code: "not_ready", message: "Chưa cài giọng đọc tiếng Việt nào trên máy này.", settings: "/settings/tts" }] });
    await page.goto("/");
    await settle(page);
    await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Tại sao vàng tăng giá?");
    await expect(page.getByText("Chưa cài giọng đọc tiếng Việt nào")).toBeVisible();
    await expect(page.getByRole("link", { name: "Mở cài đặt để sửa" })).toHaveAttribute("href", "/settings/tts");
    await expect(page.getByRole("button", { name: "Tạo video", exact: true })).toBeDisabled();
  });

  test("tải lại trang vẫn còn bản nháp", async ({ page }) => {
    await fakeEngine(page);
    await page.goto("/");
    await settle(page);
    await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Nếu con người không cần ngủ thì sao?");
    await page.waitForTimeout(1200);
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue("Nếu con người không cần ngủ thì sao?");
  });
});
