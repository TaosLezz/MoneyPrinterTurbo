/** Pure rules of the anime screens. The same limits as app/studio/anime/spec.py. */
import { format } from "@/i18n";

import { messages } from "./messages";

export const BRIEF_MAX = 1200;
export const SHOT_MIN = 8;
export const SHOT_MAX = 420;
export const SHOTS = 3;
export const SEED_MIN = 0;
export const SEED_MAX = 99999999;
export const SEED_DEFAULT = 74136;

/** A translator of this feature's messages: the screen passes its own `t`; the Vietnamese table is the default. */
export type Translate = (key: keyof typeof messages.vi, values?: Record<string, string | number>) => string;
const vietnamese: Translate = (key, values) => format(messages.vi[key], values);

export function briefProblem(text: string, t: Translate = vietnamese): string | null {
  const cleaned = text.trim();
  if (!cleaned) return t("writeShotsNeedBrief");
  if (cleaned.length > BRIEF_MAX) return t("briefTooLong", { max: BRIEF_MAX });
  return null;
}

/** The first problem with the three shots, or null when they can be rendered. */
export function shotsProblem(shots: string[], t: Translate = vietnamese): string | null {
  for (let i = 0; i < SHOTS; i += 1) {
    const text = (shots[i] ?? "").trim();
    if (text.length < SHOT_MIN) return t("shotTooShort", { n: i + 1, min: SHOT_MIN });
    if (text.length > SHOT_MAX) return t("shotTooLong", { n: i + 1, max: SHOT_MAX });
  }
  return null;
}

export function seedProblem(seed: number, t: Translate = vietnamese): string | null {
  if (!Number.isInteger(seed) || seed < SEED_MIN || seed > SEED_MAX) return t("seedHelp", { min: SEED_MIN, max: SEED_MAX });
  return null;
}

export function newKey(prefix: string): string {
  const random = Math.random().toString(36).slice(2, 10).padEnd(8, "0");
  return `${prefix}-${Date.now().toString(36)}-${random}`;
}

/** The message to show for a failed request: the server's sentence, else a plain fallback. Never a stack trace. */
export function errorText(error: unknown, fallback = vietnamese("genericError")): string {
  if (error && typeof error === "object" && "message" in error && typeof (error as { message: unknown }).message === "string") {
    return (error as { message: string }).message || fallback;
  }
  return fallback;
}

export function hintOf(error: unknown): string {
  if (error && typeof error === "object" && "hint" in error && typeof (error as { hint: unknown }).hint === "string") {
    return (error as { hint: string }).hint;
  }
  return "";
}
