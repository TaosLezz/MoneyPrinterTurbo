import { describe, expect, it } from "vitest";

import { DEFAULT_FORM, LINE_LIMIT, buildStartBody, checkScript, isLocalForm, readiness, type LocalOptions } from "../state";

const READY_OPTIONS = {
  engine: { ready: true, reason: "", hint: "" },
  hermes: { ready: true, reason: "", hint: "" },
  writers: [
    { id: "ollama", label: "Ollama", ready: true, reason: "", hint: "", consent_text: null, needs: [] },
    { id: "openai", label: "API", ready: true, reason: "", hint: "", consent_text: "Đồng ý", needs: [] },
    { id: "codex", label: "Codex", ready: false, reason: "Không có Codex", hint: "Cài đặt Codex", consent_text: "Dùng Codex", needs: [] },
  ],
} as unknown as LocalOptions;

describe("checkScript", () => {
  it("needs one non-empty line per five seconds", () => {
    const ok = checkScript("Một.\nHai.\nBa.\nBốn.", 20);
    expect(ok.expected).toBe(4);
    expect(ok.ok).toBe(true);
    expect(checkScript("Một.\nHai.", 20).problems[0]).toContain("Cần 4 dòng");
    expect(checkScript("", 10).problems[0]).toContain("chưa có dòng nào");
  });

  it("collapses whitespace and skips blank lines, like the engine", () => {
    const check = checkScript("  Một   hai  \n\n\n  Ba  ", 10);
    expect(check.lines.map((line) => line.text)).toEqual(["Một hai", "Ba"]);
  });

  it("flags a line over the limit without stopping the count", () => {
    const long = "x".repeat(LINE_LIMIT + 1);
    const check = checkScript(`ngắn\n${long}`, 10);
    expect(check.lines[1].ok).toBe(false);
    expect(check.ok).toBe(false);
    expect(check.problems).toEqual([]);
  });

  it("counts characters, not bytes, for Vietnamese", () => {
    expect(checkScript("ệệệ", 5).lines[0].chars).toBe(3);
  });
});

describe("isLocalForm", () => {
  it("accepts the defaults and rejects a damaged draft", () => {
    expect(isLocalForm(DEFAULT_FORM)).toBe(true);
    expect(isLocalForm({ ...DEFAULT_FORM, writer: "unknown" })).toBe(false);
    expect(isLocalForm(null)).toBe(false);
  });
});

describe("readiness", () => {
  it("is ready with a topic and a ready writer, and says what the video will be", () => {
    const result = readiness({ form: { ...DEFAULT_FORM, topic: "Vàng" }, options: READY_OPTIONS, consentGiven: false, voiceLabel: "Tự động" });
    expect(result.canStart).toBe(true);
    expect(result.made.join(" ")).toContain("Video 20 giây, 4 cảnh");
  });

  it("names every missing piece with a way to fix it", () => {
    const result = readiness({ form: { ...DEFAULT_FORM, topic: "", writer: "codex" }, options: READY_OPTIONS, consentGiven: false, voiceLabel: "x" });
    expect(result.canStart).toBe(false);
    const ids = result.missing.map((item) => item.id);
    expect(ids).toContain("topic");
    expect(ids).toContain("codex-consent");
    expect(READY_OPTIONS.writers.find((w) => w.id === "codex")?.reason).toBe("Không có Codex");
  });

  it("needs consent for the API writer and its address and model", () => {
    const form = { ...DEFAULT_FORM, topic: "Vàng", writer: "openai" as const, baseUrl: "", model: "" };
    const result = readiness({ form, options: READY_OPTIONS, consentGiven: false, voiceLabel: "x" });
    expect(result.missing.map((item) => item.id)).toEqual(expect.arrayContaining(["api-fields", "api-consent"]));
  });

  it("uses the typed script and skips the writer when the lines are the script", () => {
    const form = { ...DEFAULT_FORM, topic: "Vàng", mode: "script" as const, writer: "codex" as const, script: "a\nb\nc\nd" };
    const result = readiness({ form, options: READY_OPTIONS, consentGiven: false, voiceLabel: "x" });
    expect(result.canStart).toBe(true);
    expect(result.made.join(" ")).toContain("Lời đọc giữ nguyên");
  });
});

describe("buildStartBody", () => {
  it("sends the writer key only for the API writer and never as a stored field", () => {
    const form = { ...DEFAULT_FORM, topic: " Vàng   tăng ", writer: "openai" as const, baseUrl: "https://x.test/v1", model: "m" };
    const body = buildStartBody(form, "sk-secret", true, "local-abcdefgh");
    expect(body.topic).toBe("Vàng tăng");
    expect(body.api_key).toBe("sk-secret");
    expect(body.consents).toEqual({ api: true, codex: false });
    const other = buildStartBody({ ...form, writer: "ollama" }, "sk-secret", true, "local-abcdefgh");
    expect(other.api_key).toBeNull();
    expect(other.consents.api).toBe(false);
  });

  it("keeps the own script only in script mode", () => {
    const body = buildStartBody({ ...DEFAULT_FORM, topic: "x", mode: "ai", script: "ignored" }, "", false, "k-12345678");
    expect(body.script).toBeNull();
  });
});

it("keeps clip order and blocks incomplete selections after length changes", () => {
  const clips = ["b".repeat(64), "a".repeat(64)];
  const form = { ...DEFAULT_FORM, topic: "Biển", seconds: 10, clips };
  const input = { form, options: READY_OPTIONS, voiceLabel: "Ly", consentGiven: false };
  expect(readiness(input).canStart).toBe(true);
  expect(buildStartBody(form, "", false, "run")).toMatchObject({ clip_mode: "ordered", clips });
  expect(readiness({ ...input, form: { ...form, seconds: 15 } }).canStart).toBe(false);
  expect(isLocalForm({ ...form, clips: ["../file"] })).toBe(false);
  expect(isLocalForm({ ...form, clips: [clips[0], clips[0]] })).toBe(false);
});
