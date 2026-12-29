/**
 * The library's state lives in the URL: filters, sort, view and the open item.
 * Pure functions only, so that back, reload and shared links behave the same and can be tested.
 */

import { translate } from "@/i18n";
import { messages } from "./messages";

export const SORTS = [
  "date_desc",
  "date_asc",
  "title_asc",
  "title_desc",
  "duration_asc",
  "duration_desc",
  "runs_desc",
  "topic_asc",
] as const;
export type LibrarySort = (typeof SORTS)[number];

export const STATES = ["done", "unknown", "error", "pending", "processing", "missing"] as const;
export type LibraryState = (typeof STATES)[number];

export const ORIENTATIONS = ["landscape", "portrait", "square"] as const;
export type LibraryOrientation = (typeof ORIENTATIONS)[number];

export const VIEWS = ["grid", "list"] as const;
export type LibraryView = (typeof VIEWS)[number];

export const TAG_LIMIT = 20;
const TEXT_LIMIT = 200;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export interface LibraryFilters {
  q: string;
  kind: string | null;
  tags: string[];
  tagMode: "any" | "all";
  topic: string | null;
  voice: string | null;
  source: string | null;
  style: string | null;
  state: LibraryState | null;
  orientation: LibraryOrientation | null;
  durationMin: number | null;
  durationMax: number | null;
  dateFrom: string | null;
  dateTo: string | null;
}

export interface LibraryUrlState {
  filters: LibraryFilters;
  sort: LibrarySort;
  view: LibraryView;
  item: string | null;
}

export const EMPTY_FILTERS: LibraryFilters = {
  q: "",
  kind: null,
  tags: [],
  tagMode: "all",
  topic: null,
  voice: null,
  source: null,
  style: null,
  state: null,
  orientation: null,
  durationMin: null,
  durationMax: null,
  dateFrom: null,
  dateTo: null,
};

export const DEFAULT_SORT: LibrarySort = "date_desc";

function text(value: string | null, limit = TEXT_LIMIT): string | null {
  const cleaned = (value ?? "").trim().slice(0, limit);
  return cleaned ? cleaned : null;
}

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

function number(value: string | null): number | null {
  if (value === null || value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 && parsed <= 86400 ? parsed : null;
}

function day(value: string | null): string | null {
  return value !== null && DATE.test(value) ? value : null;
}

/** Reads the URL. Unknown or broken values fall back to the default, never to an error. */
export function parseLibraryParams(params: URLSearchParams): LibraryUrlState {
  let durationMin = number(params.get("dmin"));
  let durationMax = number(params.get("dmax"));
  if (durationMin !== null && durationMax !== null && durationMin > durationMax) {
    durationMin = null;
    durationMax = null;
  }
  let dateFrom = day(params.get("from"));
  let dateTo = day(params.get("to"));
  if (dateFrom && dateTo && dateFrom > dateTo) {
    dateFrom = null;
    dateTo = null;
  }
  const tags = params
    .getAll("tag")
    .map((tag) => tag.trim())
    .filter(Boolean)
    .slice(0, TAG_LIMIT);

  return {
    filters: {
      q: text(params.get("q")) ?? "",
      kind: text(params.get("kind"), 20),
      tags: [...new Set(tags)],
      tagMode: params.get("mode") === "any" ? "any" : "all",
      topic: text(params.get("topic")),
      voice: text(params.get("voice")),
      source: text(params.get("source")),
      style: text(params.get("style")),
      state: oneOf(params.get("state"), STATES),
      orientation: oneOf(params.get("orientation"), ORIENTATIONS),
      durationMin,
      durationMax,
      dateFrom,
      dateTo,
    },
    sort: oneOf(params.get("sort"), SORTS) ?? DEFAULT_SORT,
    view: oneOf(params.get("view"), VIEWS) ?? "grid",
    item: text(params.get("item"), 80),
  };
}

/** Writes the URL. Default values are left out so that a clean library has a clean address. */
export function toLibraryParams(state: LibraryUrlState): URLSearchParams {
  const { filters: f } = state;
  const out = new URLSearchParams();
  if (f.q) out.set("q", f.q);
  if (f.kind) out.set("kind", f.kind);
  for (const tag of f.tags) out.append("tag", tag);
  if (f.tags.length > 1 && f.tagMode === "any") out.set("mode", "any");
  if (f.topic) out.set("topic", f.topic);
  if (f.voice) out.set("voice", f.voice);
  if (f.source) out.set("source", f.source);
  if (f.style) out.set("style", f.style);
  if (f.state) out.set("state", f.state);
  if (f.orientation) out.set("orientation", f.orientation);
  if (f.durationMin !== null) out.set("dmin", String(f.durationMin));
  if (f.durationMax !== null) out.set("dmax", String(f.durationMax));
  if (f.dateFrom) out.set("from", f.dateFrom);
  if (f.dateTo) out.set("to", f.dateTo);
  if (state.sort !== DEFAULT_SORT) out.set("sort", state.sort);
  if (state.view !== "grid") out.set("view", state.view);
  if (state.item) out.set("item", state.item);
  return out;
}

type Translate = ReturnType<typeof translate<keyof typeof messages.vi>>;

export type FilterKey = Exclude<keyof LibraryFilters, "q" | "tagMode"> | "q";

/** One removable chip per active filter. A tag is its own chip. */
export interface FilterChip {
  key: FilterKey | "tag";
  value: string;
  label: string;
}

export function activeChips(
  f: LibraryFilters,
  labelOf: (key: FilterKey, value: string) => string = (_k, v) => v,
  t: Translate = translate(messages, "vi"),
): FilterChip[] {
  const chips: FilterChip[] = [];
  if (f.q) chips.push({ key: "q", value: f.q, label: t("chipSearch", { value: f.q }) });
  if (f.kind) chips.push({ key: "kind", value: f.kind, label: t("chipKind", { value: labelOf("kind", f.kind) }) });
  for (const tag of f.tags) chips.push({ key: "tag", value: tag, label: t("chipTag", { value: tag }) });
  if (f.topic) chips.push({ key: "topic", value: f.topic, label: t("chipTopic", { value: labelOf("topic", f.topic) }) });
  if (f.voice) chips.push({ key: "voice", value: f.voice, label: t("chipVoice", { value: labelOf("voice", f.voice) }) });
  if (f.source) chips.push({ key: "source", value: f.source, label: t("chipSource", { value: labelOf("source", f.source) }) });
  if (f.style) chips.push({ key: "style", value: f.style, label: t("chipStyle", { value: labelOf("style", f.style) }) });
  if (f.state) chips.push({ key: "state", value: f.state, label: t("chipState", { value: labelOf("state", f.state) }) });
  if (f.orientation) chips.push({ key: "orientation", value: f.orientation, label: t("chipOrientation", { value: labelOf("orientation", f.orientation) }) });
  if (f.durationMin !== null || f.durationMax !== null) {
    chips.push({ key: "durationMin", value: "duration", label: t("chipDuration", { value: durationLabel(f.durationMin, f.durationMax, t) }) });
  }
  if (f.dateFrom || f.dateTo) {
    chips.push({ key: "dateFrom", value: "date", label: t("chipDate", { value: `${f.dateFrom ?? "…"} → ${f.dateTo ?? "…"}` }) });
  }
  return chips;
}

export function durationLabel(min: number | null, max: number | null, t: Translate = translate(messages, "vi")): string {
  if (min !== null && max !== null) return t("rangeSeconds", { min, max });
  if (min !== null) return t("fromSeconds", { min });
  return t("toSeconds", { max: max ?? "" });
}

/** Removes one chip. A tag is removed alone; the duration and date ranges go together. */
export function removeChip(f: LibraryFilters, chip: FilterChip): LibraryFilters {
  switch (chip.key) {
    case "q":
      return { ...f, q: "" };
    case "tag":
      return { ...f, tags: f.tags.filter((tag) => tag !== chip.value) };
    case "durationMin":
      return { ...f, durationMin: null, durationMax: null };
    case "dateFrom":
      return { ...f, dateFrom: null, dateTo: null };
    default:
      return { ...f, [chip.key]: null };
  }
}

export function countActiveFilters(f: LibraryFilters): number {
  return activeChips(f).length;
}

/** Quick length presets for the length filter (seconds). */
export const LENGTH_PRESETS = [
  { value: "any", label: "lengthAny", min: null, max: null },
  { value: "short", label: "lengthShort", min: null, max: 5 },
  { value: "medium", label: "lengthMedium", min: 5, max: 15 },
  { value: "long", label: "lengthLong", min: 15, max: 60 },
  { value: "very-long", label: "lengthVeryLong", min: 60, max: null },
] as const;

export function lengthPresetOf(min: number | null, max: number | null): string {
  return LENGTH_PRESETS.find((p) => p.min === min && p.max === max)?.value ?? "any";
}
