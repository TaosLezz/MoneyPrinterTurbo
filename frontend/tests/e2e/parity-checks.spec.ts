import type { Page } from "@playwright/test";
import type { components } from "@/lib/api/schema";
import { expect, test } from "./fixtures";

type Schema = components["schemas"];
const api = "/api/v1/studio";
const topic = "Bình minh trên biển";
const runId = "bien-som";
const reportPath = `${api}/local/runs/${runId}/report`;

test.describe.configure({ timeout: 10_000 });
test.use({ timezoneId: "Asia/Ho_Chi_Minh" });

async function reply(page: Page, path: string, json: unknown) {
  await page.route(`**${api}/${path}`, (route) => route.fulfill({ json }));
}

const job: Schema["Job"] = {
  id: "classic:sea", engine: "classic", title: "Chuyến tàu đầu tiên đón bình minh trên biển",
  state: "done", stage: "Hoàn tất", stages: [], progress: null, outputs: [], facts: {},
  created_at: Date.parse("2026-01-12T06:00:00+07:00") / 1000,
  started_at: Date.parse("2026-01-12T06:01:00+07:00") / 1000,
  finished_at: Date.parse("2026-01-12T06:14:00+07:00") / 1000,
  elapsed: 780, problem: null, parent_id: null, project_id: null, publishing: null,
  remote_ids: null, has_log: false, can_cancel: false, can_delete: true, can_retry: false,
};

async function jobs(page: Page, list: Schema["Job"][]) {
  // Let the normal polling fallback pick up changes without a live event stream.
  await page.route(`**${api}/jobs/events*`, (route) => route.fulfill({ status: 204 }));
  await page.route(/\/api\/v1\/studio\/jobs(\?.*)?$/, (route) =>
    route.fulfill({ json: { jobs: list, total: list.length, next_cursor: null } satisfies Schema["JobPage"] }),
  );
}

async function openSources(page: Page) {
  await reply(page, "classic/catalogue?lang=vi", {
    lang: "vi", fonts: [], excluded: {}, tts: [],
    sources: [{
      id: "local", kind: "local", label: "Trên máy", group: "local", ready: true, paid: "none",
      missing: "", settings_link: "", no_options_note: "", fields: [], aspects: {}, clip_durations: {}, clip_duration_default: {},
    }],
    groups: [{ id: "subtitle", label: "Phụ đề", fields: [{
      param: "font_size", label: "Cỡ chữ", type: "number", default: 48, min: 1, max: 200,
      step: 1, options: [], visible_when: null, writes: "", advanced: true, help: "",
    }] }],
  } satisfies Schema["app__studio__classic__catalogue__CatalogueOut"]);
  await page.goto("/create/sources");
}

test("C-014 applying a LoomLoom candidate replaces both script and keywords", async ({ page }) => {
  const quote = {
    quote_token: "a".repeat(32), amount_text: "¥0.30", currency: "CNY", task_count: 3,
    expires_at: 9999999999, input_matches_quote: true,
  } satisfies Schema["LoomQuoteOut"];
  const run: Schema["LoomRunOut"] = {
    run_id: runId, status: "completed", completed_tasks: 3, total_tasks: 3, poll_failures: 0,
    error: "", retry_after: null, candidate_errors: [],
    candidates: [
      { row_index: 1, script: "Sóng vỗ bờ.", video_terms: ["waves"] },
      { row_index: 2, script: "Tàu về lúc bình minh.", video_terms: ["boat", "sunrise"] },
      { row_index: 3, script: "Nắng lên.", video_terms: ["sun"] },
    ],
  };
  await reply(page, "scripts/loomloom/quote", quote);
  await reply(page, "scripts/loomloom/runs", run);
  await reply(page, `scripts/loomloom/runs/${runId}`, run);
  await openSources(page);
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill(topic);
  await page.getByRole("radio", { name: "LoomLoom" }).click();
  await page.getByRole("button", { name: "Xem giá kịch bản" }).click();
  const start = page.getByRole("button", { name: "Viết kịch bản", exact: true });
  await expect(start).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý.*LoomLoom/ }).click();
  await start.click();
  const candidate = page.getByRole("listitem").filter({ hasText: "Tàu về lúc bình minh." });
  await candidate.getByRole("button", { name: "Dùng", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Kịch bản", exact: true })).toHaveValue("Tàu về lúc bình minh.");
  await expect(page.getByRole("textbox", { name: "Từ khóa tìm hình" })).toHaveValue("boat, sunrise");
});

test("C-131 subtitle reset uses the catalogue font size", async ({ page }) => {
  await openSources(page);
  await page.getByRole("button", { name: /^\d+\s*Phụ đề/ }).click();
  const size = page.getByRole("spinbutton", { name: "Cỡ chữ" });
  await size.fill("72");
  await size.blur();
  await expect(size).toHaveValue("72");
  await page.getByRole("button", { name: "Đặt lại phụ đề" }).click();
  await expect(size).toHaveValue("48");
});

test("C-160 top bar count drops when a job finishes", async ({ page }) => {
  const active: Schema["Job"] = {
    ...job, state: "running", stage: "Đang dựng", progress: null, finished_at: null, elapsed: null,
    can_cancel: true, can_delete: false,
  };
  const list: Schema["Job"][] = [active, {
    ...active, id: "classic:next", title: "Chợ sớm", state: "queued", stage: "Đang chờ", started_at: null,
  }];
  await jobs(page, list);
  await page.goto("/history");
  const count = (n: number) => page.getByRole("button", { name: `${n} việc đang chạy hoặc chờ` });
  await expect(count(2).getByText("2", { exact: true })).toBeVisible();
  list[0] = job;
  await expect(count(1).getByText("1", { exact: true })).toBeVisible();
  await count(1).click();
  await expect(page.getByText("Chợ sớm", { exact: true })).toBeVisible();
});

test("C-162 history shows the full subject and local finish time together", async ({ page }) => {
  await jobs(page, [job]);
  await page.goto("/history");
  const subject = page.getByRole("button", { name: job.title, exact: true });
  await expect(subject).toBeVisible();
  await expect(subject).toHaveText(job.title);
  await expect(page.getByRole("listitem").filter({ has: subject }).getByText(/06:14/)).toBeVisible();
});

test("C-233 Studio exposes the desktop splash marker once ready", async ({ page }) => {
  await jobs(page, []);
  await page.goto("/history");
  await expect(page.getByRole("heading", { name: "Lịch sử", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Không có việc đang chạy" }).click();
  await expect(page.getByRole("link", { name: "Mở hàng đợi", exact: true })).toBeVisible();
  await expect(page.locator("#mpt-desktop-ready")).toBeAttached();
});

const ready = { ready: true, reason: "", hint: "" };

async function local(page: Page, engine = ready) {
  await reply(page, "local/options", {
    engine, hermes: ready,
    writers: [{ ...ready, id: "ollama", label: "Ollama · Qwen 3.5 (trên máy này)", needs: [], consent_text: null }],
    styles: [{ id: "standard", label: "Tiêu chuẩn", help: "" }, { id: "review", label: "Review phim", help: "" }],
    seconds: { min: 10, max: 60, step: 5, default: 20, per_line: 5 },
    music: { min: 0, max: 40, default: 21 }, captions: true, dissolve: true,
    clip_modes: ["auto", "ordered"], line_limit: 320, topic_limit: 200,
  } satisfies Schema["LocalOptions"]);
  await reply(page, "voices?size=200", {
    items: [], page: 1, size: 200, total: 0, refreshed_at: null,
  } satisfies Schema["VoicePage"]);
  await reply(page, "local/suggestions", {
    items: [{ topic: "Chợ nổi", clip_count: 3 }, { topic, clip_count: 12 }], message: null,
  } satisfies Schema["SuggestionsOut"]);
}

async function submitOption(page: Page, name: RegExp) {
  await local(page);
  await reply(page, "local/start", {
    run_id: runId, state: "queued", topic, seconds: 20, voice: "trending", replayed: false, report_url: reportPath,
  } satisfies Schema["RunStart"]);
  await page.goto("/create/local");
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill(topic);
  await page.getByRole("button", { name: /Tùy chỉnh thêm/ }).click();
  const toggle = page.getByRole("switch", { name });
  await expect(toggle).toBeEnabled();
  await expect(toggle).not.toBeChecked();
  await toggle.click();
  await expect(toggle).toBeChecked();
  const request = page.waitForRequest((req) => req.method() === "POST" && new URL(req.url()).pathname === `${api}/local/start`);
  await page.getByRole("button", { name: "Tạo video", exact: true }).click();
  return (await request).postDataJSON() as Schema["StartIn"];
}

test("S-022 Hermes is opt-in with Ollama available", async ({ page }) => {
  const body = await submitOption(page, /^Hermes Agent/);
  expect(body).toMatchObject({ topic, writer: "ollama", script: null, hermes: true, fresh: false });
});

test("S-024 selecting a B-roll suggestion copies only the topic", async ({ page }) => {
  await local(page);
  await page.goto("/create/local");
  await page.getByRole("combobox", { name: /Gợi ý chủ đề từ kho B-roll/ }).click();
  await page.getByRole("option", { name: `${topic} · 12 clip` }).click();
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue(topic);
});

test("S-031 fresh run without cache is sent", async ({ page }) => {
  const body = await submitOption(page, /^Tạo mới, không dùng cache/);
  expect(body).toMatchObject({ topic, fresh: true, hermes: false });
});

test("S-042 saved run displays its Hermes brief", async ({ page }) => {
  await local(page);
  const brief = "Mở đầu bằng cảnh tàu cá. Kết bằng cảnh họp chợ.";
  await reply(page, `local/runs/${runId}/report`, {
    run_id: runId, topic, state: "done", stage_label: "Hoàn tất", step: "done", voice: "trending",
    seconds: 20, progress: null, review: false, elapsed: 780, warnings: [], video: null,
    comparison: null, timings: null, error_tail: null, hermes_brief: brief, hermes_metrics: { videos: 3 },
  } satisfies Schema["RunReport"]);
  await reply(page, `jobs/vietnamese%3A${runId}`, {
    ...job, id: `vietnamese:${runId}`, engine: "vietnamese", title: topic,
  } satisfies Schema["Job"]);
  await page.goto(`/create/local?run=${runId}`);
  await expect(page.getByRole("heading", { name: "Đề cương Hermes và bộ nhớ chất lượng" })).toBeVisible();
  await expect(page.getByText(brief, { exact: true })).toBeVisible();
});

test("S-048 missing VieNeu voices explain why creation is blocked", async ({ page }) => {
  const reason = "Chưa tìm thấy bộ giọng VieNeu trên máy này.";
  await local(page, { ready: false, reason, hint: "Mở Cài đặt › Mô hình giọng để chọn thư mục mô hình." });
  await page.goto("/create/local");
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill(topic);
  await expect(page.getByText(reason)).toBeVisible();
  await expect(page.getByRole("button", { name: "Tạo video", exact: true })).toBeDisabled();
});

test("S-060 saved script opens in Studio Việt with the original lines", async ({ page }) => {
  await local(page);
  const lines = ["Trời sáng.", "Sóng vỗ.", "Thuyền về.", "Chợ mở."];
  const summary = {
    id: "bien", target_engine: "local", title: "Biển sớm", topic, revision: 2,
    updated_at: 1768200000, reading_seconds: 8,
  } as const;
  await reply(page, "scripts?*", {
    items: [{ ...summary, line_count: 4, word_count: 8 }], total: 1,
  } satisfies Schema["ScriptPage"]);
  await reply(page, `scripts/${summary.id}`, {
    ...summary, created_at: 1768199000,
    lines: lines.map((text, i) => ({ id: `line-${i}`, text, seconds: 2, note: null, voice: null, speaker: null })),
  } satisfies Schema["ScriptRecord"]);
  await page.goto(`/scripts?id=${summary.id}`);
  await page.getByRole("link", { name: "Dùng để tạo video" }).click();
  await expect(page).toHaveURL(/\/create\/local\?script=bien$/);
  await expect(page.getByRole("radio", { name: "Dùng kịch bản có sẵn" })).toBeChecked();
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue(topic);
  await expect(page.getByRole("textbox", { name: /Lời đọc, mỗi dòng cho một cảnh/ })).toHaveValue(lines.join("\n"));
});

test("X-003 uploaded model retains its author after reloading the library", async ({ page }) => {
  const file = { name: "Thuyen.glb", mimeType: "model/gltf-binary", buffer: Buffer.from("glTF") };
  const url = `${api}/media/uploads/${file.name}`;
  await reply(page, "uploads/model_3d", {
    id: "upload-boat", original_name: file.name, purpose: "model_3d",
    media: {
      name: file.name, kind: "file", url, download: `${url}?download=1`, mime: file.mimeType,
      size: file.buffer.length, poster: null, duration: null, height: null, width: null,
    },
  } satisfies Schema["UploadResult"]);
  await reply(page, "creative/models/guide", {
    formats: [".glb"], licences: { CC0: "CC0" }, max_megabytes: 20, max_texture_pixels: 4096,
    max_triangles: 100000, tips: [],
  } satisfies Schema["Guide"]);
  const models: Schema["ModelItem"][] = [];
  await page.route(`**${api}/creative/models`, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: models });
    const body: Schema["AddIn"] = route.request().postDataJSON();
    expect(body).toMatchObject({ upload_id: "upload-boat", author: "Xưởng Biển" });
    const model: Schema["ModelItem"] = {
      id: "boat", name: body.name, author: body.author, licence: body.licence, licence_label: body.licence,
      height: body.height ?? null, source: body.source, actions: [], added: "2026-01-12", bytes: file.buffer.length,
      credit: "", preview: null, skinned: false, triangles: 12,
    };
    models.push(model);
    return route.fulfill({ json: model });
  });
  await page.goto("/create/creative?tab=models");
  await page.getByLabel("File .glb").setInputFiles(file);
  await page.getByRole("textbox", { name: "Tên người tạo" }).fill("Xưởng Biển");
  await page.getByRole("button", { name: "Thêm vào thư viện", exact: true }).click();
  const row = page.getByRole("listitem").filter({ hasText: "Thuyen" });
  await expect(row.getByText("Người tạo: Xưởng Biển")).toBeVisible();
  await page.reload();
  await expect(row.getByText("Người tạo: Xưởng Biển")).toBeVisible();
});
