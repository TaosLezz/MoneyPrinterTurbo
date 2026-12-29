/** Pure formatting and rules of the analysis screen. Limits match app/studio/analysis/report.py. */
import { format } from "@/i18n";

import { messages } from "./messages";

/** A translator of this feature's messages; the Vietnamese table is the default. */
export type Translate = (key: keyof typeof messages.vi, values?: Record<string, string | number>) => string;
const vietnamese: Translate = (key, values) => format(messages.vi[key], values);

export const LIMIT_BYTES = 150 * 1024 * 1024;
export const MAX_SECONDS = 120;

/** Seconds as 00:02.4 (tenths), in the tabular mono face. */
export function clock(seconds: number): string {
  const safe = Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
  const minutes = Math.floor(safe / 60);
  const rest = safe - minutes * 60;
  return `${String(minutes).padStart(2, "0")}:${rest.toFixed(1).padStart(4, "0")}`;
}

/** Seconds with a Vietnamese decimal comma: 2,40 s. */
export function seconds(value: number, digits = 2): string {
  return `${value.toFixed(digits).replace(".", ",")} s`;
}

/** dBFS with a true minus sign and one decimal: −3,2 dBFS. */
export function dbfs(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(1).replace(".", ",").replace("-", "−")} dBFS`;
}

export function bytesText(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** The first problem with a file chosen for analysis, or null when it can be sent. */
export function fileProblem(file: { name: string; size: number }, t: Translate = vietnamese): string | null {
  if (!/\.mp4$/i.test(file.name)) return t("fileNotMp4");
  if (file.size > LIMIT_BYTES) return t("fileTooLarge");
  return null;
}

/** Day, month and time: 30/12 00:16. */
export function whenText(epochSeconds: number | null | undefined): string {
  if (!epochSeconds) return "";
  const at = new Date(epochSeconds * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(at.getDate())}/${pad(at.getMonth() + 1)} ${pad(at.getHours())}:${pad(at.getMinutes())}`;
}


export function newKey(prefix: string): string {
  const random = Math.random().toString(36).slice(2, 10).padEnd(8, "0");
  return `${prefix}-${Date.now().toString(36)}-${random}`;
}

/** The sentence to show for a failed request, or a plain fallback. Never a stack trace. */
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
