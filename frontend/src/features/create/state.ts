import { translate } from "@/i18n";
import { messages } from "./messages";
/**
 * Pure logic of the Home composer: defaults, the summary shown on the chips, the
 * draft's shape, and the example topics. No React here, so it is unit-tested directly.
 */

export type CreateInput = {
  topic: string;
  script?: string;
  style: string;
  seconds: number;
  ratio: string;
  count: number;
  voice: string;
  pending?: PendingStart;
};

export const DEFAULT_INPUT: CreateInput = {
  topic: "",
  script: "",
  style: "auto",
  seconds: 30,
  ratio: "9:16",
  count: 1,
  voice: "auto",
};

export const RATIO_OPTIONS = ["9:16", "16:9", "1:1"] as const;
export const SECONDS_OPTIONS = [15, 30, 45, 60, 90] as const;
export const COUNT_OPTIONS = [1, 2, 3, 5] as const;

/** Keys of the create messages. */
export const EXAMPLE_TOPICS = [
  "exampleGold",
  "exampleMoney",
  "exampleSleep",
] as const;

export const DRAFT_KEY = "mpt.create.draft";
export const DRAFT_VERSION = 1;

/** The draft is only the composer's text and choices. Anything else is ignored. */
export function isCreateInput(value: unknown): value is CreateInput {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.topic === "string" &&
    v.topic.length <= 300 &&
    typeof v.style === "string" &&
    typeof v.seconds === "number" &&
    typeof v.ratio === "string" &&
    typeof v.count === "number" &&
    typeof v.voice === "string" &&
    (v.script === undefined || (typeof v.script === "string" && v.script.length <= 20000)) &&
    (v.pending === undefined ||
      (typeof v.pending === "object" && v.pending !== null &&
        typeof (v.pending as PendingStart).key === "string" &&
        typeof (v.pending as PendingStart).fingerprint === "string"))
  );
}

type Translate = ReturnType<typeof translate<keyof typeof messages.vi>>;

export function styleLabel(style: string, labels: Record<string, string>, t: Translate = translate(messages, "vi")): string {
  // "Automatic" is ours to name; the other style names come from the server.
  if (style === "auto") return t("chipAuto");
  return labels[style] ?? style;
}

/**
 * The compact summary on the chips, read at a glance:
 * "Tự động · 30 giây · 9:16 · 1 video · Giọng: Tự động".
 */
export function chipSummary(
  input: CreateInput,
  styleText: string,
  voiceText?: string,
  t: Translate = translate(messages, "vi"),
): string[] {
  return [
    styleText,
    t("chipSeconds", { count: input.seconds }),
    input.ratio,
    t("chipVideos", { count: input.count }),
    t("chipVoiceValue", { name: voiceText ?? t("chipAuto") }),
  ];
}

/** A pasted block with several lines can be used as the script. */
export function looksLikeScript(text: string): boolean {
  const lines = text.split(/\r?\n/).filter((line) => line.trim().length > 0);
  return lines.length >= 3 || text.length > 280;
}

/** Ctrl/Cmd+Enter starts; plain Enter makes a new line. */
export function isStartKey(event: { key: string; ctrlKey: boolean; metaKey: boolean }): boolean {
  return event.key === "Enter" && (event.ctrlKey || event.metaKey);
}

export function canStart(input: CreateInput, blocking: number, pending: boolean): boolean {
  return input.topic.trim().length > 0 && blocking === 0 && !pending;
}

/** Keeps the idempotency key for one attempt so a double click starts only one run. */
export function newIdempotencyKey(random: () => string = () => globalThis.crypto.randomUUID()): string {
  return `home-${random()}`;
}

/** The request sent to /create/plan and /create/quick (same fields, trimmed topic). */
export function requestBody(input: CreateInput) {
  return {
    topic: input.topic.trim(),
    script: input.script ?? "",
    style: input.style,
    count: input.count,
    seconds: input.seconds,
    ratio: input.ratio,
    voice: input.voice,
  };
}

/** Pending start: the key is kept with the draft until a start is confirmed. */
export type PendingStart = { key: string; fingerprint: string };

/** Same request → same key, so a double click, a reload or a retry after a lost answer never starts twice. */
export function startKeyFor(
  pending: PendingStart | undefined,
  input: CreateInput,
  makeKey: () => string = newKey,
): PendingStart {
  const fingerprint = JSON.stringify(requestBody(input));
  if (pending && pending.fingerprint === fingerprint) return pending;
  return { key: makeKey(), fingerprint };
}

function newKey(): string {
  return `home-${globalThis.crypto.randomUUID()}`;
}

/** Shows the counter only near the limit, so the box stays calm. */
export const COUNTER_FROM = 0.8;
export function showCounter(length: number, max: number): boolean {
  return length >= Math.floor(max * COUNTER_FROM);
}

/** Keeps the topic within its limit (pasted text is cut, not rejected). */
export function clampTopic(text: string, max = 300): string {
  return text.length > max ? text.slice(0, max) : text;
}

/** The topic of a pasted script: its first line, short enough for a title. */
export function topicFromScript(script: string, max = 80): string {
  const first = script.split(/\r?\n/).map((line) => line.trim()).find(Boolean) ?? "";
  if (first.length <= max) return first;
  const cut = first.slice(0, max);
  return cut.slice(0, cut.lastIndexOf(" ") > 20 ? cut.lastIndexOf(" ") : max);
}

export function scriptLines(script: string): number {
  return script.split(/\r?\n/).filter((line) => line.trim()).length;
}
