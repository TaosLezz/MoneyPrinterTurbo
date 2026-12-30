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
  await page.getByRole("textbox", { name: "Kịch bản", exact: true }).fill("Lời đọc thử");
  await topic.fill("");
  await page.getByRole("button", { name: /Xóa kịch bản/ }).click();
  const missing = page.getByRole("button", { name: /Nhập chủ đề hoặc kịch bản/ });
  await expect(missing).toBeVisible({ timeout: 10_000 });
  await topic.fill("Vì sao cà phê làm tỉnh táo");
  await expect(missing).toHaveCount(0, { timeout: 10_000 });

  // The draft is kept across a reload. The draft is written 800 ms after the last edit (useLocalDraft),
  // so the test waits for that write instead of reloading inside the debounce window.
  await expect
    .poll(() => page.evaluate(() => JSON.parse(localStorage.getItem("create-sources.draft") ?? "null")?.data.video_subject === "Vì sao cà phê làm tỉnh táo"))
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
  const accepted = page.waitForResponse((r) => r.url().includes("/classic/check") && (r.request().postDataJSON().video_materials ?? []).length === 1);
  await input.setInputFiles({ name: "mau.png", mimeType: "image/png", buffer: TINY_PNG });
  await expect(page.getByText("Đã chọn 1 tệp.")).toBeVisible({ timeout: 20_000 });
  // The real server takes the uploaded file: the check answers and names no problem with it.
  const check = await accepted;
  expect(check.status()).toBe(200);
  expect((await check.json()).problems.map((p: { field: string }) => p.field)).not.toContain("video_materials");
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
  const position = page.getByRole("combobox", { name: /^Vị trí/i });
  await position.click();
  await page.getByRole("option", { name: "2/3 từ dưới lên" }).click();
  await expect(position).toHaveText("2/3 từ dưới lên");
  const frame = await preview.boundingBox();
  const caption = await preview.getByText("Đây là phụ đề mẫu").boundingBox();
  expect(frame).not.toBeNull();
  expect(caption).not.toBeNull();
  expect((caption!.y - frame!.y) / (frame!.height - caption!.height)).toBeCloseTo(1 / 3, 2);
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
  await expect(page).toHaveURL(/\/queue\?job=classic%3Afake-task-05o/, { timeout: 10_000 });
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
  await page.getByRole("button", { name: /^\d+\s*Kịch bản/ }).click();
  await page.getByRole("textbox", { name: "Chủ đề video" }).fill("Cà phê buổi sáng");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  await expect(page.getByRole("checkbox", { name: consent.label })).not.toBeChecked({ timeout: 10_000 });
});

test("preset music shows the song list and a preview served by the API", async ({ page }) => {
  await page.goto("/create/sources?step=music");
  await page.getByRole("combobox", { name: "Nhạc nền" }).click();
  await page.getByRole("option", { name: "Bài có sẵn" }).click();
  const song = page.getByRole("combobox", { name: /Bài có sẵn/ });
  await expect(song).toBeVisible({ timeout: 10_000 });
  // The option values come from the catalogue (the custom select does not put them in the DOM until it opens).
  const catalogue = await (await page.request.get("/api/v1/studio/classic/catalogue?lang=vi")).json();
  const music = catalogue.groups.find((g: { id: string }) => g.id === "music");
  const first: string | undefined = music?.fields.find((f: { param: string }) => f.param === "preset_song")?.options?.[0]?.value;
  test.skip(!first, "no preset songs in this install");
  const response = await page.request.get(`/api/v1/studio/songs/${encodeURIComponent(first ?? "")}`);
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("audio");
});


/** The ClipCloud source is shown as set up (its key is not on this Mac): the price is asked only for a source that is ready. */
async function readyClipCloud(page: import("@playwright/test").Page) {
  await page.route("**/api/v1/studio/classic/catalogue**", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.sources = body.sources.map((s: { id: string; ready: boolean }) => (s.id === "clipcloud_image" ? { ...s, ready: true, missing: "" } : s));
    return route.fulfill({ response, json: body });
  });
}

/** The price flow: "Xem giá" gives a quote; the check answers with a consent only for that quote (route mocks, nothing is charged). */
test("the price is looked up, the consent is bound to it, a changed price asks again", async ({ page }) => {
  const prices = [0.02, 0.03];
  let quoted = 0;
  const consent = { provider: "clipcloud_image", flag: "confirm_clipcloud_charge", kind: "field", label: "ClipCloud · ảnh AI", sent: "Chủ đề gửi tới ClipCloud.", cost: "Trừ số dư theo giá đã xem.", part: "material", signature: "", estimate: { sure: "quoted", amount: 0, currency: "USD", text: "" } };
  await page.route("**/api/v1/studio/classic/quote", (route) => {
    const usd = prices[Math.min(quoted, prices.length - 1)];
    quoted += 1;
    return route.fulfill({
      json: { provider: "clipcloud_image", quote_id: "e".repeat(32), usd_per_image: usd, has_paid_balance: true, free_images_left: 0, expires_at: Date.now() / 1000 + 300, text: `${usd} USD mỗi ảnh` },
    });
  });
  await page.route("**/api/v1/studio/classic/check**", (route) => {
    const url = new URL(route.request().url());
    if (!url.searchParams.get("quote_id")) {
      return route.fulfill({ json: { ...OK_CHECK, ok: false, problems: [{ field: "video_source", message: "Xem giá lại: báo giá chưa có hoặc đã hết hạn.", link: "" }] } });
    }
    return route.fulfill({ json: { ...OK_CHECK, ok: true, consents: [{ ...consent, signature: `${quoted}`.padEnd(64, "f") }] } });
  });
  await readyClipCloud(page);
  await page.goto("/create/sources?step=visual");
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /ClipCloud/ }).click();
  await page.getByRole("button", { name: "Xem giá", exact: true }).click();
  await expect(page.getByText(/Giá: 0\.02 USD mỗi ảnh/)).toBeVisible({ timeout: 10_000 });
  const tick = page.getByRole("checkbox", { name: consent.label });
  await expect(tick).toBeVisible({ timeout: 10_000 });
  await tick.click();
  await expect(tick).toBeChecked();
  // The price changes: the tick is cleared and the person is told why.
  await page.getByRole("button", { name: "Xem giá lại", exact: true }).click();
  await expect(page.getByText(/Giá đã đổi từ 0\.02 USD mỗi ảnh thành 0\.03 USD mỗi ảnh/)).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("checkbox", { name: consent.label })).not.toBeChecked({ timeout: 10_000 });
});

test("an expired quote is said so and its tick is cleared", async ({ page }) => {
  const consent = { provider: "clipcloud_image", flag: "confirm_clipcloud_charge", kind: "field", label: "ClipCloud · ảnh AI", sent: "Chủ đề gửi tới ClipCloud.", cost: "Trừ số dư.", part: "material", signature: "", estimate: { sure: "quoted", amount: 0, currency: "USD", text: "" } };
  await page.route("**/api/v1/studio/classic/quote", (route) =>
    route.fulfill({ json: { provider: "clipcloud_image", quote_id: "f".repeat(32), usd_per_image: 0.02, has_paid_balance: true, free_images_left: 0, expires_at: Date.now() / 1000 + 3, text: "0.02 USD mỗi ảnh" } }),
  );
  await page.route("**/api/v1/studio/classic/check**", (route) => {
    if (!new URL(route.request().url()).searchParams.get("quote_id")) {
      return route.fulfill({ json: { ...OK_CHECK, ok: false, problems: [{ field: "video_source", message: "Xem giá lại: báo giá chưa có hoặc đã hết hạn.", link: "" }] } });
    }
    return route.fulfill({ json: { ...OK_CHECK, ok: true, consents: [{ ...consent, signature: "9".repeat(64) }] } });
  });
  await readyClipCloud(page);
  await page.goto("/create/sources?step=visual");
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /ClipCloud/ }).click();
  await page.getByRole("button", { name: "Xem giá", exact: true }).click();
  const tick = page.getByRole("checkbox", { name: consent.label });
  await tick.click();
  await expect(tick).toBeChecked();
  await expect(page.getByText("Báo giá đã hết hạn. Xem giá lại trước khi tạo video.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("checkbox", { name: consent.label })).toHaveCount(0);
});

/** ?items= from the library: a known picture is copied in as an own file; an unknown id is skipped with one line. */
test("library items in the link are copied in as own files; unknown ids are skipped", async ({ page }) => {
  const good = "a1b2c3good";
  await page.route(`**/api/v1/studio/library/items/${good}`, (route) =>
    route.fulfill({
      json: { id: good, kind: "image", kind_label: "Ảnh", title: "ok", topic: "", voice: "", duration: null, width: null, height: null, ratio: null, style: null, tags: [], state: "ready", state_label: "", runs: 0, created_at: "", seen_at: "", copies: 1, online_copies: 0, online: false, body: "", error: "", locations: [], credits: [], exports: [], used_in: [], media: { url: `/api/v1/studio/media/library/${good}`, download: `/api/v1/studio/media/library/${good}`, kind: "image", name: "ok.png", mime: "image/png" } },
    }),
  );
  await page.route(`**/api/v1/studio/media/library/${good}`, (route) => route.fulfill({ status: 200, contentType: "image/png", body: TINY_PNG }));
  await page.route("**/api/v1/studio/library/items/unknownid", (route) => route.fulfill({ status: 404, json: { detail: "not found" } }));
  await page.route("**/api/v1/studio/uploads/material", (route) =>
    route.fulfill({ json: { id: "c".repeat(32), purpose: "material", original_name: "ok.png", media: { url: `/api/v1/studio/media/library/${good}`, download: `/api/v1/studio/media/library/${good}`, kind: "image", name: "ok.png", mime: "image/png" } } }),
  );
  await page.goto(`/create/sources?items=${good},unknownid,bad$id`);
  await expect(page.getByText("Đã thêm 1 tệp từ thư viện.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("1 mục không dùng được nên đã bỏ qua.")).toBeVisible();
  await page.getByRole("button", { name: /^\d+\s*Hình ảnh/ }).click();
  await expect(page.getByText("ok.png")).toBeVisible();
});

/** The final prompt is read from the server and shown inline (not in a dialog); nothing is saved. */
test("the final script prompt is shown inline from the server's preview", async ({ page }) => {
  let body: Record<string, unknown> = {};
  await page.route("**/api/v1/studio/classic/script-prompt/preview", (route) => {
    body = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({ json: { prompt: "PROMPT CUỐI CÙNG: viết về cà phê" } });
  });
  await page.goto("/create/sources?topic=C%C3%A0%20ph%C3%AA");
  await page.getByText("Tùy chỉnh thêm").first().click();
  await page.getByRole("button", { name: "Xem prompt cuối cùng", exact: true }).click();
  await expect(page.getByText("PROMPT CUỐI CÙNG: viết về cà phê")).toBeVisible({ timeout: 10_000 });
  expect(body.video_subject).toBe("Cà phê");
  await page.getByRole("button", { name: "Ẩn prompt cuối cùng", exact: true }).click();
  await expect(page.getByText("PROMPT CUỐI CÙNG: viết về cà phê")).toHaveCount(0);
});

/** Own files: thumbnails in the order chosen; move and remove work; the list survives a reload (the draft keeps the ids). */
test("uploaded files keep their order and removal across a reload", async ({ page }) => {
  let n = 0;
  await page.route("**/api/v1/studio/uploads/material", (route) => {
    n += 1;
    const names = ["mot.png", "hai.png"];
    return route.fulfill({
      json: { id: String(n).padStart(32, "d"), purpose: "material", original_name: names[n - 1], media: { url: "/api/v1/studio/media/fonts/none.ttf", download: "/x", kind: "image", name: names[n - 1], mime: "image/png" } },
    });
  });
  await page.goto("/create/sources?step=visual");
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /Tệp cục bộ/ }).click();
  const input = page.locator('input[type="file"][accept^="video"]');
  await input.setInputFiles([
    { name: "mot.png", mimeType: "image/png", buffer: TINY_PNG },
    { name: "hai.png", mimeType: "image/png", buffer: TINY_PNG },
  ]);
  await expect(page.getByText("Đã chọn 2 tệp.")).toBeVisible({ timeout: 20_000 });
  // Move "hai.png" before "mot.png", then remove the second row (now "mot.png").
  await page.getByRole("button", { name: "Đưa hai.png lên trước" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "hai.png" }).first()).toBeVisible();
  await page.getByRole("button", { name: "Bỏ mot.png" }).click();
  await expect(page.getByText("Đã chọn 1 tệp.")).toBeVisible();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("create-sources.files")?.includes("hai.png"))).toBe(true);
  await page.reload();
  await expect(page.getByText("Đã chọn 1 tệp.")).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("button", { name: "Bỏ hai.png" })).toBeVisible();
});

/** A preset handed over from Settings is applied once to an empty draft, and its key is removed. */
test("a preset handed over in sessionStorage fills the empty draft once", async ({ page }) => {
  await page.goto("/create/sources");
  await page.evaluate(() =>
    window.sessionStorage.setItem("mpt.preset-handover", JSON.stringify({ params: { video_subject: "Từ cài đặt", video_aspect: "16:9" }, invalid: [], unknown: [] })),
  );
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toHaveValue("Từ cài đặt", { timeout: 10_000 });
  const left = await page.evaluate(() => window.sessionStorage.getItem("mpt.preset-handover"));
  expect(left).toBeNull();
});

/** A field that writes a setting saves that one key after the person changes it; nothing is saved on mount. */
test("a field that writes a setting sends one PATCH on change and none on mount", async ({ page }) => {
  const patches: unknown[] = [];
  await page.route("**/api/v1/studio/settings", (route) => {
    if (route.request().method() !== "PATCH") return route.fallback();
    patches.push(route.request().postDataJSON());
    return route.fulfill({ json: { status: "saved", revision: "r1", pending: [], merged: [], message: "" } });
  });
  await page.goto("/create/sources?step=visual");
  await page.getByRole("combobox", { name: "Nguồn hình" }).click();
  await page.getByRole("option", { name: /Jalapeno/ }).click();
  // Nothing has been changed yet: no save.
  await expect(page.getByText("Lưu chung trong Cài đặt", { exact: true })).toHaveCount(2);
  expect(patches).toHaveLength(0);
  const model = page.getByRole("combobox", { name: /Tên mô hình/i });
  const value = (await model.textContent())?.includes("HappyWan") ? "MiniMax-H3" : "HappyWan";
  await model.click();
  await page.getByRole("option", { name: value, exact: true }).click();
  await expect.poll(() => patches.length).toBe(1);
  expect(patches[0]).toMatchObject({ changes: { "app.jalapeno_video_model": value } });
  expect(Object.keys((patches[0] as { changes: object }).changes)).toEqual(["app.jalapeno_video_model"]);
  await expect(model).toContainText(value);
});

test("the script writer stays selected across a reload", async ({ page }) => {
  await page.goto("/create/sources");
  const writer = page.getByRole("radio", { name: "LoomLoom", exact: true });
  await writer.click();
  await expect.poll(() => page.evaluate(() =>
    JSON.parse(localStorage.getItem("create-sources.draft") ?? "null")?.data.writerKind,
  )).toBe("loomloom");
  await page.reload();
  await expect(writer).toBeChecked();
});

test("C-004 changes the shared writing service in the script step", async ({ page }) => {
  let active = "moonshot";
  let changes: Record<string, string> = {};
  await page.route("**/studio/settings", (route) => {
    if (route.request().method() === "PATCH") {
      changes = route.request().postDataJSON().changes;
      active = changes["app.llm_provider"];
      return route.fulfill({ json: { status: "saved" } });
    }
    return route.fulfill({ json: { values: { "app.llm_provider": active }, providers: [
      { id: "moonshot", label: "Moonshot", ready: true },
      { id: "openai", label: "OpenAI API", ready: true },
    ] } });
  });
  await page.goto("/create/sources");
  const writer = page.getByRole("combobox", { name: "Dịch vụ viết" });
  await expect(writer).toHaveText("Moonshot");
  await writer.click();
  await page.getByRole("option", { name: "OpenAI API" }).click();
  await expect.poll(() => changes).toEqual({ "app.llm_provider": "openai" });
  await page.reload();
  await expect(writer).toHaveText("OpenAI API");
});

test("C-091 restores the last voice of each service", async ({ page }) => {
  const items = [
    { id: "kokoro:mai", name: "Mai", provider: "Kokoro", state: "ready" },
    { id: "kokoro:lan", name: "Lan", provider: "Kokoro", state: "ready" },
    { id: "voxcpm:an", name: "An", provider: "VoxCPM", state: "ready" },
  ];
  await page.route("**/studio/voices?**", (route) => route.fulfill({ json: { items, total: items.length } }));
  await page.route("**/studio/voices/providers", (route) => route.fulfill({ json: { items: [] } }));
  await page.goto("/create/sources?step=voice");
  const service = page.getByRole("combobox", { name: "Dịch vụ đọc" });
  const voice = page.getByRole("button", { name: "Giọng đọc", exact: true });
  for (const [label, name] of [["Kokoro", "Lan"], ["VoxCPM", "An"]]) {
    await service.click();
    await page.getByRole("option", { name: label, exact: true }).click();
    await voice.click();
    await page.getByRole("button", { name: "Chọn " + name, exact: true }).click();
    await expect(voice).toContainText(name);
  }
  await service.click();
  await page.getByRole("option", { name: "Kokoro", exact: true }).click();
  await expect(voice).toContainText("Lan");
});

test("C-111 estimates the script before playing a preview", async ({ page }) => {
  await page.goto("/create/sources");
  await page.getByRole("textbox", { name: "Kịch bản", exact: true }).fill("Một hai ba bốn năm sáu bảy tám chín mười.");
  await page.getByRole("button", { name: /^\d+\s*Giọng đọc/ }).click();
  await expect(page.getByText("Thời lượng lời đọc ước tính 3,4–4,6 giây")).toBeVisible();
});

test("C-148 the project and queue show the same saved services and video settings", async ({ page }) => {
  const project = { id: "classic:old", engine: "classic", title: "Biển", state: "done", stages: [], outputs: [],
    facts: { "Dịch vụ viết đã chọn": "OpenAI API", "Dịch vụ đọc": "Kokoro", "Mỗi đoạn": "7 s" } };
  await page.route("**/studio/jobs**", (route) => {
    const path = decodeURIComponent(new URL(route.request().url()).pathname);
    if (path.endsWith("/events")) return route.fulfill({ status: 204 });
    return route.fulfill({ json: path.endsWith(project.id) ? project : { jobs: [project], total: 1, next_cursor: null } });
  });
  await page.route("**/studio/projects/classic*", (route) => route.fulfill({ json: { project, files: [] } }));
  for (const path of ["/queue?job=classic%3Aold", "/projects/classic%3Aold"]) {
    await page.goto(path);
    const info = page.getByRole("region", { name: "Thông tin", exact: true });
    for (const value of Object.values(project.facts)) await expect(info.getByText(value, { exact: true })).toBeVisible();
  }
});
