/**
 * Pure rules of the settings screen: what is dirty, what is sent, and how a provider looks.
 * No React here, so every rule can be tested without a browser.
 */
import type { FieldOut, SecretList, SecretValue, SettingsOut } from "./types";

/** Edits the user made in this screen. Only these keys are ever sent. */
export type Draft = {
  /** Typed or chosen values, keyed by catalogue path. */
  values: Record<string, unknown>;
  /** Secrets or text the user emptied on purpose. */
  cleared: string[];
  /** Single keys to delete from a key list, by position in the saved list. */
  removed: Record<string, number[]>;
};

export const EMPTY_DRAFT: Draft = { values: {}, cleared: [], removed: {} };

export function isDirty(draft: Draft): boolean {
  return Object.keys(draft.values).length > 0 || draft.cleared.length > 0 || Object.keys(draft.removed).length > 0;
}

/** Number of edits waiting: fields, emptied keys and removed keys together. */
export function dirtyCount(draft: Draft): number {
  return Object.keys(draft.values).length + draft.cleared.length + Object.keys(draft.removed).length;
}

export function setDraftValue(draft: Draft, path: string, value: unknown): Draft {
  const { [path]: _drop, ...rest } = draft.values;
  void _drop;
  return { ...draft, values: { ...rest, [path]: value }, cleared: draft.cleared.filter((p) => p !== path) };
}

export function clearDraftValue(draft: Draft, path: string): Draft {
  const { [path]: _drop, ...rest } = draft.values;
  void _drop;
  return { ...draft, values: rest, cleared: draft.cleared.includes(path) ? draft.cleared : [...draft.cleared, path] };
}

/** Marks (or unmarks) one key of a saved list for removal. Nothing is sent until the save bar is used. */
export function toggleRemovedItem(draft: Draft, path: string, index: number): Draft {
  const current = draft.removed[path] ?? [];
  const next = current.includes(index) ? current.filter((i) => i !== index) : [...current, index].sort((a, b) => a - b);
  const { [path]: _drop, ...rest } = draft.removed;
  void _drop;
  return { ...draft, removed: next.length ? { ...rest, [path]: next } : rest };
}

/** The request body: only changed fields. An untouched secret is not in it, so it keeps its value. */
export function buildPatch(draft: Draft): { changes: Record<string, unknown>; clear: string[]; remove: Record<string, number[]> } {
  return { changes: { ...draft.values }, clear: [...draft.cleared], remove: { ...draft.removed } };
}

/** A field only shows when it applies: YouTube options only when YouTube is one of the platforms. */
export function isFieldVisible(path: string, platforms: unknown): boolean {
  if (path.startsWith("app.upload_post_youtube_")) {
    return Array.isArray(platforms) && platforms.includes("youtube");
  }
  return true;
}

/** The value a field shows when there is no draft: secrets are reduced by the server. */
export function currentValue(field: FieldOut, settings: SettingsOut | undefined): unknown {
  return settings?.values[field.path] ?? field.default ?? null;
}

export function secretOf(field: FieldOut, settings: SettingsOut | undefined): SecretValue {
  const v = settings?.values[field.path] as SecretValue | undefined;
  return v && typeof v === "object" && "set" in v ? v : { set: false, masked: "" };
}

export function listOf(field: FieldOut, settings: SettingsOut | undefined): SecretList {
  const v = settings?.values[field.path] as SecretList | undefined;
  return v && typeof v === "object" && "count" in v ? v : { count: 0, items: [] };
}

export type ProviderStatus = "active" | "configured" | "missing" | "none";

/** Readiness from the catalogue: every required secret is set. The server decides the final rule. */
export function providerStatus(
  providerId: string,
  fields: FieldOut[],
  settings: SettingsOut | undefined,
  activeId: string | undefined,
): ProviderStatus {
  if (activeId === providerId) return "active";
  const own = fields.filter((f) => f.group === providerId);
  const required = own.filter((f) => f.required && (f.type === "secret" || f.type === "secret_list"));
  if (required.length === 0) return "none";
  const complete = required.every((f) => (f.type === "secret" ? secretOf(f, settings).set : listOf(f, settings).count > 0));
  return complete ? "configured" : "missing";
}

const RANK: Record<ProviderStatus, number> = { active: 0, configured: 1, none: 2, missing: 3 };

/** Order for the provider list: in use, then ready, then the rest, then the ones that need a key. */
export function sortProviders<T extends { status: ProviderStatus; label: string }>(items: T[]): T[] {
  return [...items].sort((a, b) => RANK[a.status] - RANK[b.status] || a.label.localeCompare(b.label, "vi"));
}

/** Search across label, path and group, accent-insensitive. */
export function matchesQuery(text: string, query: string): boolean {
  const q = normalize(query);
  return q === "" || normalize(text).includes(q);
}

export function normalize(text: string): string {
  return text.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "").replace(/đ/g, "d").trim();
}

/** Bytes for people: 512 B, 1,4 MB. */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  return `${i === 0 ? value.toFixed(0) : value.toFixed(1).replace(".", ",")} ${units[i]}`;
}

/** Provider ids of the LLM list that sign in with an account; the value is the login id the API uses. */
export const LOGIN_FOR_PROVIDER: Record<string, "chatgpt" | "codex" | "kimi"> = {
  openai_chatgpt: "chatgpt",
  openai_codex: "codex",
  kimi_code: "kimi",
};
