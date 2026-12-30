import type { components } from "@/lib/api/schema";
import { translate } from "@/i18n";
import { messages } from "./messages";

export type LocalOptions = components["schemas"]["LocalOptions"];
export type WriterOption = components["schemas"]["WriterOption"];
export type StartBody = components["schemas"]["StartIn"];

export type Writer = "ollama" | "openai" | "codex";
export type Style = "standard" | "review";

/** What the person chose. Never holds the writer key: that lives in component state for one start. */
export type LocalForm = {
  topic: string;
  /** "ai" = the writer writes the lines; "script" = the lines are typed here. */
  mode: "ai" | "script";
  script: string;
  writer: Writer;
  baseUrl: string;
  model: string;
  style: Style;
  voice: string;
  seconds: number;
  hermes: boolean;
  fresh: boolean;
  music: number;
  captions: boolean;
  dissolve: boolean;
  clips?: string[];
};

export const DRAFT_VERSION = 1;
export const TOPIC_LIMIT = 200;
export const LINE_LIMIT = 320;
export const SECONDS_PER_LINE = 5;
export const DEFAULT_SECONDS = 20;
export const DEFAULT_MUSIC = 21;
export const AUTO_VOICE = "trending";

export const DEFAULT_FORM: LocalForm = {
  topic: "",
  mode: "ai",
  script: "",
  writer: "ollama",
  baseUrl: "https://api.openai.com/v1",
  model: "gpt-4.1-mini",
  style: "standard",
  voice: AUTO_VOICE,
  seconds: DEFAULT_SECONDS,
  hermes: false,
  fresh: false,
  music: DEFAULT_MUSIC,
  captions: true,
  dissolve: true,
};

/** Type guard for a recovered draft: an older or damaged shape is ignored, not trusted. */
export function isLocalForm(value: unknown): value is LocalForm {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.topic === "string" &&
    (v.mode === "ai" || v.mode === "script") &&
    typeof v.script === "string" &&
    (v.writer === "ollama" || v.writer === "openai" || v.writer === "codex") &&
    typeof v.baseUrl === "string" &&
    typeof v.model === "string" &&
    (v.style === "standard" || v.style === "review") &&
    typeof v.voice === "string" &&
    typeof v.seconds === "number" &&
    typeof v.hermes === "boolean" &&
    typeof v.fresh === "boolean" &&
    typeof v.music === "number" &&
    typeof v.captions === "boolean" &&
    (v.clips === undefined || (Array.isArray(v.clips) && v.clips.length <= 12 &&
      v.clips.every(id => typeof id === "string" && /^[a-f0-9]{64}$/.test(id)) &&
      new Set(v.clips).size === v.clips.length)) &&
    typeof v.dissolve === "boolean"
  );
}

export type LineCheck = { number: number; text: string; chars: number; ok: boolean };
export type ScriptCheck = {
  expected: number;
  count: number;
  lines: LineCheck[];
  problems: string[];
  ok: boolean;
};

type Translate = ReturnType<typeof translate<keyof typeof messages.vi>>;

/**
 * The same rule as the engine (vn.local_options.manual_story): one non-empty line per
 * five seconds, each at most 320 characters, whitespace collapsed. The server checks again.
 */
export function checkScript(script: string, seconds: number, t: Translate = translate(messages, "vi")): ScriptCheck {
  const expected = Math.floor(seconds / SECONDS_PER_LINE);
  const lines: LineCheck[] = script
    .split(/\r?\n/)
    .filter((raw) => raw.trim() !== "")
    .map((raw, index) => {
      const text = raw.trim().split(/\s+/).join(" ");
      return { number: index + 1, text, chars: [...text].length, ok: [...text].length <= LINE_LIMIT };
    });
  const problems: string[] = [];
  if (lines.length === 0) problems.push(t("needLinesNone", { expected }));
  else if (lines.length !== expected) problems.push(t("needLinesSome", { expected, count: lines.length }));
  return {
    expected,
    count: lines.length,
    lines,
    problems,
    ok: problems.length === 0 && lines.every((line) => line.ok),
  };
}

export type Missing = { id: string; text: string; href?: string };

export type Readiness = {
  /** The button can start. */
  canStart: boolean;
  missing: Missing[];
  /** Plain sentences describing what will be made, for the summary card. */
  made: string[];
};

/**
 * What the summary card shows and what blocks the start. `voiceLabel` comes from the
 * voice list; the writer comes from the options; `consentGiven` from the inline checkbox.
 */
export function readiness(input: {
  form: LocalForm;
  options: LocalOptions | undefined;
  consentGiven: boolean;
  voiceLabel: string;
}, t: Translate = translate(messages, "vi")): Readiness {
  const { form, options, consentGiven, voiceLabel } = input;
  const missing: Missing[] = [];
  const made: string[] = [];
  const topic = form.topic.trim().replace(/\s+/g, " ");
  const check = checkScript(form.script, form.seconds, t);
  const scriptMode = form.mode === "script";

  if (topic === "") missing.push({ id: "topic", text: t("needTopic") });
  if (scriptMode && !check.ok) missing.push({ id: "script", text: check.problems[0] ?? t("fixLines") });
  if (scriptMode && check.lines.some((line) => !line.ok)) missing.push({ id: "script-length", text: t("lineTooLong", { limit: LINE_LIMIT }) });

  if (options?.engine && !options.engine.ready) {
    missing.push({ id: "engine", text: options.engine.reason, href: "/settings" });
  }

  const writer = options?.writers.find((w) => w.id === form.writer);
  if (!scriptMode && writer) {
    if (!writer.ready) missing.push({ id: "writer", text: writer.reason || t("writerNotReady"), href: "/settings" });
    if (form.writer === "openai") {
      if (form.baseUrl.trim() === "" || form.model.trim() === "") missing.push({ id: "api-fields", text: t("needApiFields") });
      if (!consentGiven) missing.push({ id: "api-consent", text: t("needApiConsent") });
    }
    if (form.writer === "codex" && !consentGiven) missing.push({ id: "codex-consent", text: t("needCodexConsent") });
  }

  const scenes = Math.floor(form.seconds / SECONDS_PER_LINE);
  if (form.clips && form.clips.length !== scenes) {
    missing.push({ id: "clips", text: t("clipCount", { scenes, count: form.clips.length }) });
  }
  made.push(scriptMode ? t("madeScript", { seconds: form.seconds, count: check.count, scenes }) : t("madeAi", { seconds: form.seconds, scenes }));
  made.push(t("madeVoice", { voice: voiceLabel }));
  made.push(t("madeStyle", { style: form.style === "review" ? t("styleReview") : t("styleStandard") }));
  made.push(scriptMode ? t("madeKeep") : t("madeWriter", { writer: writer?.label ?? form.writer }));
  made.push(t("madeAudio", { music: form.music, captions: form.captions ? t("withCaptions") : t("noCaptions") }));

  return { canStart: missing.length === 0, missing, made };
}

export function buildStartBody(form: LocalForm, apiKey: string, consentGiven: boolean, idempotencyKey: string): StartBody {
  const scriptMode = form.mode === "script";
  const body: StartBody = {
    topic: form.topic.trim().replace(/\s+/g, " "),
    voice: form.voice,
    seconds: form.seconds,
    style: form.style,
    writer: form.writer,
    hermes: form.hermes,
    fresh: form.fresh,
    script: scriptMode ? form.script : null,
    clip_mode: form.clips ? "ordered" : "auto",
    clips: form.clips ?? [],
    music: form.music,
    captions: form.captions,
    dissolve: form.dissolve,
    base_url: form.writer === "openai" ? form.baseUrl.trim() : "",
    model: form.writer === "openai" ? form.model.trim() : "",
    consents: {
      api: form.writer === "openai" && consentGiven,
      codex: form.writer === "codex" && consentGiven,
    },
    api_key: form.writer === "openai" && apiKey !== "" ? apiKey : null,
    idempotency_key: idempotencyKey,
  };
  return body;
}

/** Makes a new key for a new start. Random, so two different starts never share one. */
export function newIdempotencyKey(): string {
  const bytes = new Uint8Array(12);
  globalThis.crypto.getRandomValues(bytes);
  return `local-${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
}
