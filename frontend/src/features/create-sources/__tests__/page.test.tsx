import userEvent from "@testing-library/user-event";
import { makeQueryClient } from "@/lib/query-client";
import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { writeDraft } from "@/lib/drafts";
import { CreateSourcesPage } from "../index";
import { DEFAULT_PARAMS, DRAFT_VERSION } from "../state";
import catalogue from "./fixtures/catalogue.json";

let step = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams({ step }),
}));

afterEach(() => {
  cleanup();
  step = "";
  localStorage.removeItem("create-sources.draft");
  sessionStorage.removeItem("mpt.preset-handover");
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function open(paid = false, ready = false, answer?: (body: string) => Response | Promise<Response>) {
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  const report = vi.fn();
  const client = makeQueryClient(report);
  const requests: Request[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    requests.push(request);
    const path = new URL(request.url).pathname;
    if (path.endsWith("/classic/catalogue")) return Response.json(catalogue);
    if (path.endsWith("/classic/check") && answer) return answer(await request.clone().text());
    if (path.endsWith("/classic/check")) return Response.json({ ok: ready, signature: "checked", problems: [] });
    if (path.endsWith("/classic/generate")) return Response.json({
      message: "Thiếu tư liệu.", data: { hint: "Chọn thêm ảnh." },
    }, { status: 422 });
    if (path.endsWith("/classic/voxcpm/transcript")) return Response.json({ text: "Lời đã nhận dạng" });
    if (path.endsWith("/classic/narration/consents")) return Response.json(paid
      ? [{ flag: "useapi_voice", signature: "a".repeat(64), cost: "Có phí" }]
      : []);
    if (path.endsWith("/classic/narration")) return Response.json({ id: "", state: "done", duration: 12.4, media_url: "/preview.mp3" });
    if (path.endsWith("/loomloom/options")) return Response.json({
      state: "ready", default_model: "veo31fast", models: [{ id: "veo31fast", name: "Veo", price_detail: "￥0.700/秒" }], max_scenes: 5,
    });
    if (path.endsWith("/loomloom/runs")) return Response.json({ items: [] });
    if (path.endsWith("/loomloom/quote")) return Response.json({
      coverage: { narration_seconds: 12.4, needed: 3, covered_seconds: 5, shortfall_seconds: 7.4 },
    });
    if (path.endsWith("/settings") && request.method === "GET") return Response.json({
      values: { "app.llm_provider": "openai" }, providers: [
        { id: "openai", label: "OpenAI", ready: true }, { id: "moonshot", label: "Moonshot", ready: true },
      ],
    });
    if (path.endsWith("/voices")) return Response.json({ total: 2, items: [
      { id: "kokoro:lan", provider: "Kokoro", name: "Lan", state: "ready" },
      { id: "voxcpm:mai", provider: "VoxCPM", name: "Mai", state: "ready" },
    ] });
    if (path.endsWith("/settings")) return Response.json({ status: "saved" });
    return Response.json({}, { status: 404 });
  });
  const page = () => <QueryClientProvider client={client}><CreateSourcesPage /></QueryClientProvider>;
  const view = render(page());
  return { report, requests, navigate: (next: string) => {
    step = next;
    view.rerender(page());
  } };
}

it.each([true, false])("reads a preset only after draft recovery (replace = %s)", async (replace) => {
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, { ...DEFAULT_PARAMS, video_subject: "Bản cũ" });
  sessionStorage.setItem("mpt.preset-handover", JSON.stringify({
    params: { video_subject: "Bản mới" },
    invalid: [{ field: "video_count", reason: "Giá trị không hợp lệ." }],
  }));
  open();
  const action = await screen.findByRole("button", { name: replace ? "Thay bản nháp" : "Giữ bản nháp" });
  const topic = screen.getByRole("textbox", { name: "Chủ đề video" });
  expect(topic).toHaveValue("Bản cũ");
  expect(sessionStorage.getItem("mpt.preset-handover")).toBeNull();
  fireEvent.click(action);
  expect(topic).toHaveValue(replace ? "Bản mới" : "Bản cũ");
  expect(Boolean(screen.queryByText("Giá trị không hợp lệ."))).toBe(replace);
});

it("transcribes the separate VoxCPM prompt when selected", async () => {
  step = "voice";
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, {
    ...DEFAULT_PARAMS, voice_name: "voxcpm:sample", voxcpm_high_fidelity: true,
    voxcpm_reference_upload: "a".repeat(32), voxcpm_separate_prompt: true, voxcpm_prompt_upload: "b".repeat(32),
  });
  const { requests } = open();
  fireEvent.click(await screen.findByRole("button", { name: "Nhận dạng lời mẫu" }));
  await screen.findByDisplayValue("Lời đã nhận dạng");
  expect(await requests.find((r) => r.url.endsWith("/transcript"))?.json()).toEqual({ upload_id: "b".repeat(32) });
});

it("saves a changed Kling emotion once and then rechecks", async () => {
  step = "voice";
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, { ...DEFAULT_PARAMS, voice_name: "useapi-kling:sample" });
  const { requests } = open();
  const field = await screen.findByRole("textbox", { name: /Cảm xúc giọng Kling/ });
  expect(requests.some((r) => r.method === "PATCH")).toBe(false);
  fireEvent.change(field, { target: { value: "happy" } });
  await waitFor(() => {
    const index = requests.findIndex((r) => r.method === "PATCH");
    expect(index).toBeGreaterThanOrEqual(0);
    expect(requests.slice(index + 1).some((r) => r.url.includes("/classic/check"))).toBe(true);
  }, { timeout: 2500 });
  const patches = requests.filter((r) => r.method === "PATCH");
  expect(patches).toHaveLength(1);
  expect((await patches[0].json()).changes).toEqual({ "app.useapi_kling_tts_emotion": "happy" });
});

it("quotes the current narration preview only and shows the server's coverage", async () => {
  step = "voice";
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, {
    ...DEFAULT_PARAMS, voice_name: "voice", video_subject: "Biển", video_source: "loomloom",
  });
  const { requests, navigate } = open();
  const listen = await screen.findByRole("button", { name: "Nghe thử" });
  await waitFor(() => expect(listen).toBeEnabled());
  fireEvent.click(listen);
  await screen.findByText("Dài 12.4 giây");
  navigate("visual");
  await screen.findByText("Giá tham khảo ￥0.700/giây");
  fireEvent.click(await screen.findByRole("button", { name: "Xem giá" }));
  await screen.findByText(/cần 3 cảnh.*Còn thiếu khoảng 7.4 giây/);
  expect((await requests.find((r) => r.url.endsWith("/loomloom/quote"))?.json()).narration_seconds).toBe(12.4);
  navigate("script");
  fireEvent.change(screen.getByRole("textbox", { name: "Chủ đề video" }), { target: { value: "Núi" } });
  navigate("visual");
  fireEvent.click(await screen.findByRole("button", { name: "Xem giá" }));
  await waitFor(() => expect(requests.filter((r) => r.url.endsWith("/loomloom/quote"))).toHaveLength(2));
  expect(await requests.filter((r) => r.url.endsWith("/loomloom/quote"))[1].json()).not.toHaveProperty("narration_seconds");
});

it("requires a fresh signature for a paid preview even with an old tick in the draft", async () => {
  step = "voice";
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, {
    ...DEFAULT_PARAMS, video_subject: "Biển", voice_name: "useapi-kling:sample", useapi_voice: true,
  });
  const { requests } = open(true);
  const tick = await screen.findByRole("checkbox", { name: /Tôi đồng ý trả phí/ });
  const listen = screen.getByRole("button", { name: "Nghe thử" });
  expect(listen).toBeDisabled();
  fireEvent.click(tick);
  expect(listen).toBeEnabled();
  fireEvent.click(listen);
  await waitFor(() => expect(requests.some((r) => r.url.endsWith("/classic/narration"))).toBe(true));
  const body = await requests.find((r) => r.url.endsWith("/classic/narration"))?.json();
  expect(body.consents).toEqual([{ id: "useapi_voice", signature: "a".repeat(64) }]);
  expect(tick).not.toBeChecked();
});

function selectUser(cleanup: (fn: () => void) => void) {
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", { configurable: true, value: vi.fn() });
  cleanup(() => { Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView"); });
  return userEvent.setup();
}

it("saves only the shared writer setting on a deliberate change", async ({ onTestFinished }) => {
  const user = selectUser(onTestFinished);
  const { requests } = open();
  const writer = await screen.findByRole("combobox", { name: "Dịch vụ viết" });
  await waitFor(() => expect(writer).toHaveTextContent("OpenAI"));
  await user.click(writer);
  await user.click(await screen.findByRole("option", { name: "Moonshot" }));
  await waitFor(() => expect(requests.filter((r) => r.method === "PATCH")).toHaveLength(1));
  expect((await requests.find((r) => r.method === "PATCH")!.json()).changes).toEqual({ "app.llm_provider": "moonshot" });
});

it("remembers a restored voice and clears it for a new service", async ({ onTestFinished }) => {
  const user = selectUser(onTestFinished);
  step = "voice";
  writeDraft(localStorage, "create-sources.draft", DRAFT_VERSION, { ...DEFAULT_PARAMS, voice_name: "kokoro:lan" });
  open();
  const service = await screen.findByRole("combobox", { name: "Dịch vụ đọc" });
  const voice = screen.getByRole("button", { name: "Giọng đọc" });
  await user.click(service);
  await user.click(await screen.findByRole("option", { name: "VoxCPM" }));
  expect(voice).not.toHaveTextContent("Lan");
  await user.click(service);
  await user.click(await screen.findByRole("option", { name: "Kokoro" }));
  expect(voice).toHaveTextContent("Lan");
});

it("shows a start failure once in the summary", async () => {
  const { report } = open(false, true);
  const start = await screen.findByRole("button", { name: "Tạo video" });
  await waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  expect(await screen.findAllByText(/Thiếu tư liệu/)).toHaveLength(1);
  expect(screen.getAllByText(/Chọn thêm ảnh/)).toHaveLength(1);
  expect(report).not.toHaveBeenCalled();
});

it("never shows a problem of the first source under the name of the source that replaced it", async () => {
  const asked: string[] = [];
  open(false, false, (body) => {
    const pexels = body.includes('"pexels"');
    asked.push(pexels ? "pexels" : "local");
    // The answer for the new source never arrives: the page must not fill the gap with the old one.
    return pexels
      ? Response.json({ ok: false, signature: "s", problems: [
          { field: "video_source", message: "Chưa có khóa API.", step: "source" },
          { field: "video_subject", message: "Nhập chủ đề hoặc kịch bản.", step: "script" },
        ] })
      : new Promise<Response>(() => {});
  });
  await waitFor(() => expect(asked).toEqual(["pexels", "local"]), { timeout: 3000 });
  expect(await screen.findByText(/Nhập chủ đề hoặc kịch bản/)).toBeVisible();
  expect(screen.queryByText(/Chưa có khóa API\./)).toBeNull();
  expect(screen.queryByRole("button", { name: "Xem giá" })).toBeNull();
});
