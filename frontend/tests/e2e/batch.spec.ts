import { expect, realProblems, test } from "./fixtures";
import { settle } from "./helpers";

function batchItems(page: import("@playwright/test").Page) {
  return page.getByRole("region", { name: "Danh sách video" }).getByRole("listitem");
}

const TOPIC = "Tại sao vàng tăng giá?";
const READY_OPTIONS = [
  { style: "creative", label: "Phim hoạt hình AI", line: "Viết kịch bản và dựng phim hoạt hình ngắn.", state: "ready", reason: "", settings: null, seconds: { min: 15, max: 90, step: 5 }, ratios: ["9:16", "16:9", "1:1"], max_count: 50, home_max_count: 10, accepts_script: false, may_charge: false },
  { style: "local", label: "Studio Việt", line: "Giọng Việt, cảnh lấy từ thư viện trên máy. Tối đa 60 giây.", state: "ready", reason: "", settings: null, seconds: { min: 10, max: 60, step: 5 }, ratios: ["9:16", "16:9"], max_count: 10, home_max_count: 10, accepts_script: true, may_charge: false },
  { style: "sitcom", label: "Hoạt hình ba nhân vật", line: "Tình huống sitcom với ba nhân vật cố định.", state: "ready", reason: "", settings: null, seconds: { min: 15, max: 90, step: 5 }, ratios: ["9:16", "16:9", "1:1"], max_count: 10, home_max_count: 10, accepts_script: false, may_charge: false },
  { style: "stock", label: "Video từ kho mạng", line: "Cảnh lấy từ kho video miễn phí, lời đọc tiếng Việt.", state: "ready", reason: "", settings: null, seconds: { min: 15, max: 90, step: 5 }, ratios: ["9:16", "16:9", "1:1"], max_count: 10, home_max_count: 10, accepts_script: false, may_charge: false },
];

/** Every call the batch screen makes that could start work is answered here: nothing real runs. */
async function mockBatchApi(page: import("@playwright/test").Page, opts: { angleStatus?: number; paid?: boolean } = {}) {
  const created: unknown[] = [];
  const options = opts.paid ? READY_OPTIONS.map((o) => (o.style === "local" ? { ...o, may_charge: true } : o)) : READY_OPTIONS;
  await page.route("**/api/v1/studio/create/options", (route) => route.fulfill({ json: options }));
  await page.route("**/api/v1/studio/create/plan", (route) => route.fulfill({ json: {
    style: "local", engine: "local", reason: "", seconds: 30, ratio: "9:16", count: 3, adjustments: [], warnings: [],
    consent: null, problems: [], voice_id: "Ly", voice_name: "Ly", script_used: false,
  } }));
  await page.route("**/api/v1/studio/batches/angles", (route) => {
    if (opts.angleStatus) return route.fulfill({ status: opts.angleStatus, json: { status: opts.angleStatus, message: "Chưa có AI viết ý tưởng sẵn sàng.", data: { code: "not_ready", hint: "Gõ ý tưởng của bạn." } } });
    const body = route.request().postDataJSON() as { count: number };
    const pool = ["Lạm phát ăn vào tiền mặt", "Đồng USD yếu hơn", "Ngân hàng trung ương mua vàng", "Người Việt mua vàng để giữ tiền"];
    return route.fulfill({ json: { angles: pool.slice(0, body.count), writer: "ollama/qwen3", paid: false } });
  });
  await page.route("**/api/v1/studio/batches", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    created.push(route.request().postDataJSON());
    return route.fulfill({ status: 500, json: { status: 500, message: "test", data: { code: "mocked", hint: "" } } });
  });
  return created;
}

/** Screenshots only when SHOT_DIR is set (the team's shots folder, outside the repo). */
async function shot(page: import("@playwright/test").Page, name: string) {
  if (!process.env.SHOT_DIR) return;
  await page.screenshot({ path: `${process.env.SHOT_DIR}/${name}-${test.info().project.name}.png`, fullPage: true });
}

test.describe("Nhiều video từ một chủ đề", () => {
  test("kiểu chưa sẵn sàng: không bấm được, lý do nằm ở cột tóm tắt", async ({ page, problems }) => {
    const reason = "Chưa có AI viết kịch bản.";
    await page.route("**/api/v1/studio/create/options", (route) => route.fulfill({
      json: READY_OPTIONS.map((option) => ({ ...option, state: "missing", reason })),
    }));
    await page.goto("/create/batch");
    await settle(page);
    await page.getByRole("textbox", { name: "Chủ đề" }).fill(TOPIC);
    await expect(page.getByRole("radio", { name: /Phim hoạt hình AI/ })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Viết ý tưởng", exact: true })).toBeDisabled();
    await expect(page.getByRole("complementary").filter({ hasText: reason })).toBeVisible();
    expect(realProblems(problems)).toEqual([]);
  });

  test("số video tối đa thay đổi theo kiểu", async ({ page }) => {
    await mockBatchApi(page);
    await page.goto("/create/batch");
    await settle(page);
    await page.getByRole("textbox", { name: "Chủ đề" }).fill(TOPIC);
    const count = page.getByRole("spinbutton", { name: "Hoặc gõ số" });
    const submit = page.getByRole("button", { name: "Viết ý tưởng", exact: true });
    await count.fill("51");
    await expect(submit).toBeDisabled();
    await count.fill("50");
    await expect(submit).toBeEnabled();
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    await expect(count).toHaveValue("10");
    await expect(page.getByRole("textbox", { name: /^Video \d+$/ })).toHaveCount(10);
    await expect(page.getByRole("button", { name: "Thêm video", exact: true })).toBeDisabled();
  });

  test("lô đang chờ xem ý tưởng: sửa, bỏ một video, rồi có nút dựng", async ({ page, problems }) => {
    await page.goto("/create/batch");
    await settle(page);
    // Needs a batch that waits for review. ui/shots/05-L/seed.py writes one through the real service.
    // The row reads "0 / 3 · Chờ bạn xem ý tưởng": take the first one with at least two videos.
    const waiting = page.getByRole("listitem").filter({ hasText: "Chờ bạn xem ý tưởng" });
    await waiting.first().waitFor({ state: "visible", timeout: 5000 }).catch(() => undefined);
    let row = null as ReturnType<typeof page.locator> | null;
    for (let i = 0; i < (await waiting.count()); i += 1) {
      const candidate = waiting.nth(i);
      const total = Number(((await candidate.innerText()).match(/\/ (\d+) ·/) ?? [])[1] ?? 0);
      if (total >= 2) { row = candidate; break; }
    }
    if (row === null) {
      test.skip(true, "no batch with two videos waits for review: run ui/shots/05-L/seed.py first");
      return;
    }
    await row.getByRole("link", { name: "Mở" }).click();
    await expect(page).toHaveURL(/\/create\/batch\?id=[0-9a-f]{32}$/);
    await expect(page.getByText("Chờ bạn xem ý tưởng", { exact: false }).first()).toBeVisible();
    if ((await batchItems(page).count()) === 0) {
      test.skip(true, "the batch waiting for review is empty: run ui/shots/05-L/seed.py again");
    }
    const first = batchItems(page).first();
    await first.getByRole("button", { name: "Ý tưởng" }).click();
    await first.getByRole("textbox", { name: "Ý tưởng" }).fill("Lạm phát ăn vào tiền mặt, nói bằng ví dụ");
    await first.getByRole("button", { name: "Lưu", exact: true }).click();
    await expect(first.getByRole("heading", { name: "Lạm phát ăn vào tiền mặt, nói bằng ví dụ" })).toBeVisible();
    const before = await batchItems(page).count();
    if (before < 2) test.skip(true, "needs two videos in the batch: run ui/shots/05-L/seed.py again");
    const last = batchItems(page).last();
    const removedIdea = (await last.getByRole("heading").innerText()).trim();
    await last.getByRole("button", { name: "Bỏ" }).click();
    await expect(batchItems(page)).toHaveCount(before - 1);
    await expect(page.getByRole("button", { name: `Dựng ${before - 1} video` })).toBeVisible();
    // Put the video back, so the same batch can be used again.
    await page.getByRole("textbox", { name: "Thêm video" }).fill(removedIdea);
    const consent = page.getByRole("form", { name: "Thêm video" }).getByRole("checkbox");
    if (await consent.isVisible()) await consent.check();
    await page.getByRole("button", { name: "Thêm", exact: true }).click();
    await expect(batchItems(page)).toHaveCount(before);
    expect(realProblems(problems)).toEqual([]);
  });

  test("nhiều video bằng Studio Việt: ý tưởng điền sẵn, AI viết, sửa, trùng bị đánh dấu, gửi đủ ý tưởng", async ({ page, problems }) => {
    const created = await mockBatchApi(page);
    await page.goto("/create/batch");
    await settle(page);
    await page.getByLabel("Chủ đề").fill(TOPIC);
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    await page.getByRole("radio", { name: "3", exact: true }).check();
    const rows = page.getByRole("textbox", { name: /^Video \d$/ });
    await expect(rows).toHaveCount(3);
    for (let i = 0; i < 3; i += 1) await expect(rows.nth(i)).toHaveValue(TOPIC);
    await page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true }).click();
    await expect(rows.nth(0)).toHaveValue("Lạm phát ăn vào tiền mặt");
    await expect(page.getByText("Đã viết 3 ý tưởng bằng ollama/qwen3", { exact: false })).toBeVisible();
    await shot(page, "r2-local-ideas-dark");
    await rows.nth(1).fill("Lạm phát ăn vào tiền mặt");
    await expect(page.getByText("Trùng với video 1", { exact: false }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Tạo lô", exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Sửa ý tưởng video 2", exact: true }).click();
    await expect(rows.nth(1)).toBeFocused();
    await rows.nth(1).fill("Đồng USD yếu hơn");
    await expect(page.getByText("Trùng với video 1", { exact: false })).toHaveCount(0);
    await page.getByRole("button", { name: "Thêm video" }).click();
    await expect(rows).toHaveCount(4);
    await page.getByRole("button", { name: "Bỏ" }).last().click();
    await expect(rows).toHaveCount(3);
    await page.getByRole("button", { name: "Tạo lô", exact: true }).click();
    await expect.poll(() => created.length).toBe(1);
    const body = created[0] as { engine: string; ideas: string[]; voice: string; write_ideas: boolean; idempotency_key: string; options: { count: number } };
    expect(body.engine).toBe("local");
    expect(body.ideas).toEqual(["Lạm phát ăn vào tiền mặt", "Đồng USD yếu hơn", "Ngân hàng trung ương mua vàng"]);
    expect(body.voice).toBe(""); // Tự động: the server picks the voice and keeps it for every video
    expect(body.write_ideas).toBe(false);
    expect(body.options.count).toBe(3);
    expect(body.idempotency_key).toMatch(/^[0-9a-f-]{36}$/);
    // The mocked answer to the last click is a 500, so that no page opens.
    expect(realProblems(problems).filter((line) => !/\/studio\/batches\)?$/.test(line))).toEqual([]);
  });

  test.describe("màn hình sáng", () => {
    test.use({ colorScheme: "light" });
    test("light: ý tưởng của Studio Việt trên màn hình sáng", async ({ page }) => {
      await page.addInitScript(() => localStorage.setItem("mpt.theme", "light"));
      await mockBatchApi(page);
      await page.goto("/create/batch");
      await settle(page);
      await page.getByLabel("Chủ đề").fill(TOPIC);
      await page.getByRole("radio", { name: /Studio Việt/ }).check();
      await page.getByRole("radio", { name: "3", exact: true }).check();
      await page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true }).click();
      await expect(page.getByRole("textbox", { name: "Video 1" })).toHaveValue("Lạm phát ăn vào tiền mặt");
      await shot(page, "r2-local-ideas-light");
    });
  });

  test("màn hình: các cỡ và hai giao diện, không tràn ngang", async ({ page }) => {
    test.skip(!process.env.SHOT_DIR, "screenshots only when SHOT_DIR is set");
    await mockBatchApi(page);
    const flow = async () => {
      await page.goto("/create/batch");
      await settle(page);
      await page.getByLabel("Chủ đề").fill(TOPIC);
      await page.getByRole("radio", { name: /Studio Việt/ }).check();
      await page.getByRole("radio", { name: "3", exact: true }).check();
      await page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true }).click();
      await expect(page.getByRole("textbox", { name: "Video 1" })).toHaveValue("Lạm phát ăn vào tiền mặt");
    };
    for (const theme of ["dark", "light"]) {
      await page.addInitScript((value) => localStorage.setItem("mpt.theme", value), theme);
      for (const [w, h] of [[1920, 1080], [1440, 900], [1280, 800], [768, 1024], [390, 844]]) {
        await page.setViewportSize({ width: w, height: h });
        await flow();
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(overflow, `${w}x${h} ${theme}`).toBeLessThanOrEqual(0);
        await shot(page, `r3-${theme}-${w}x${h}`);
      }
    }
  });

  test("AI viết ý tưởng chưa sẵn sàng: báo rõ, gõ tay vẫn được", async ({ page }) => {
    await mockBatchApi(page, { angleStatus: 409 });
    await page.goto("/create/batch");
    await settle(page);
    await page.getByLabel("Chủ đề").fill(TOPIC);
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    await page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true }).click();
    await expect(page.getByText("Chưa có AI viết ý tưởng sẵn sàng", { exact: false }).first()).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Video 1" })).toHaveValue(TOPIC);
  });

  test("nhiều video, chưa có AI viết ý tưởng: mở trang với chủ đề điền sẵn và một dòng cho mỗi video", async ({ page }) => {
    await page.goto("/create/batch?topic=T%E1%BA%A1i%20sao%20v%C3%A0ng%20t%C4%83ng%20gi%C3%A1%3F&count=3&seconds=30&ratio=9%3A16&engine=local");
    await settle(page);
    await expect(page.getByLabel("Chủ đề")).toHaveValue("Tại sao vàng tăng giá?");
    await expect(page.getByRole("radio", { name: /Studio Việt/ })).toBeChecked();
    const rows = page.getByRole("textbox", { name: /^Video \d$/ });
    await expect(rows).toHaveCount(3);
    for (let i = 0; i < 3; i += 1) await expect(rows.nth(i)).toHaveValue("Tại sao vàng tăng giá?");
  });

  test("giọng đọc: tự động mặc định, có chọn giọng và nút nghe thử", async ({ page }) => {
    await mockBatchApi(page);
    await page.goto("/create/batch");
    await settle(page);
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    await expect(page.getByText("Giọng đọc", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Giọng đọc: Tự động" })).toHaveText("Tự động");
    await expect(page.getByRole("button", { name: "Tự động", exact: true })).toHaveCount(0);
  });

  test("bộ viết trả phí: ô đồng ý nằm trên nút, trước lần gọi đầu tiên", async ({ page }) => {
    await mockBatchApi(page, { paid: true });
    await page.goto("/create/batch");
    await settle(page);
    await page.getByLabel("Chủ đề").fill(TOPIC);
    await page.getByRole("radio", { name: /Studio Việt/ }).check();
    const tick = page.getByRole("checkbox", { name: /AI trả phí/ });
    await expect(tick).toBeVisible();
    await page.getByRole("radio", { name: "1", exact: true }).check();
    await expect(page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Tạo lô", exact: true })).toBeDisabled();
    await tick.check();
    await expect(page.getByRole("button", { name: "Viết ý tưởng bằng AI", exact: true })).toBeEnabled();
  });

  test("kịch bản từng video: chỉ đọc, mở ra xem", async ({ page }) => {
    const id = "0123456789abcdef0123456789abcdef";
    const video = { n: 1, state: "done", idea: "Lạm phát ăn vào tiền mặt", hook: "", child_id: "run-1", stage: "", percent: null,
      style: "", voice: "Ly", provider: "Ollama trên máy này", film: null, script: "Vàng là tài sản giữ giá.\nGiá vàng tăng khi tiền mất giá.", score: null, error: "", hint: "" };
    const detail = { id, engine: "local", topic: "Tại sao vàng tăng giá?", created_at: "2026-12-30T00:00:00", state: "ready", done: 0, total: 1,
      phase: "ready", auto: false, options: { count: 1, seconds: 30, aspect_ratio: "9:16", style: "" }, items: [video], error: "", hint: "", warnings: [] };
    await page.route(`**/api/v1/studio/batches/${id}`, (route) => route.fulfill({ json: detail }));
    await page.goto(`/create/batch?id=${id}`);
    await settle(page);
    const row = batchItems(page).first();
    await expect(page.getByRole("checkbox", { name: /AI trả phí/ })).toHaveCount(0);
    await row.getByText("Kịch bản", { exact: true }).click();
    await expect(row.getByText("Giá vàng tăng khi tiền mất giá.", { exact: false })).toBeVisible();
  });

  for (const theme of ["light", "dark"] as const) {
    test(`kết quả lô ${theme}: ảnh, điểm, lỗi, tiến độ và đồng ý trả phí`, async ({ page }) => {
      await page.addInitScript((value) => localStorage.setItem("mpt.theme", value), theme);
      const id = "a".repeat(32);
      const film = {
        url: "/api/v1/studio/media/creative-videos/story/1/film.mp4",
        poster: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='9'/%3E",
      };
      const items = [
        { n: 1, state: "done", idea: "Vàng và đất", child_id: "story", film, score: 8, hook: "Giữ giá lâu hơn" },
        { n: 2, state: "running", idea: "Giá vàng", percent: 0.42, stage: "Ghép hình" },
        { n: 3, state: "failed", idea: "Lạm phát", error: "Thiếu cảnh quay." },
      ];
      await page.route("**/api/v1/studio/creative/writers", (route) => route.fulfill({
        json: { paid: ["test"], writers: [], ready: true },
      }));
      await page.route(`**/api/v1/studio/batches/${id}`, (route) => route.fulfill({
        json: { id, engine: "creative", topic: TOPIC, state: "running", done: 1, total: 3, phase: "building",
          options: { count: 3, aspect_ratio: "16:9" }, items, warnings: [] },
      }));
      await page.goto(`/create/batch?id=${id}`);
      const rows = batchItems(page);
      await expect(rows.first()).toContainText("Thiếu cảnh quay.");
      await expect(rows.first().getByRole("button", { name: "Dựng lại" })).toBeVisible();
      await expect(page.getByRole("progressbar", { name: "Tiến độ" })).toHaveAttribute("aria-valuenow", "42");
      await expect(rows.nth(1)).toContainText("Ghép hình");
      await expect(rows.last()).toContainText("Điểm: 8");
      await rows.last().getByText("Ý tưởng", { exact: true }).click();
      await expect(rows.last().getByText("Giữ giá lâu hơn")).toBeVisible();
      await expect(page.locator("video")).toHaveCount(0);
      const form = page.getByRole("form", { name: "Thêm video" });
      await form.getByRole("textbox").fill("Đồng USD");
      await expect(form.getByRole("button", { name: "Thêm" })).toBeDisabled();
      await form.getByRole("checkbox", { name: "Đồng ý dùng AI trả phí" }).check();
      await expect(form.getByRole("button", { name: "Thêm" })).toBeEnabled();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    });
  }

  test("lô không có thật: trang báo không tìm thấy, không hiện lỗi kỹ thuật", async ({ page }) => {
    await page.goto("/create/batch?id=00000000000000000000000000000000");
    await expect(page.getByText("Không tìm thấy lô này")).toBeVisible();
  });
});
