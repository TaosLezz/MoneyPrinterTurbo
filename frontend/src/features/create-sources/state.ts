import type { components } from "@/lib/api/schema";

export type CheckOut = components["schemas"]["app__studio__classic__admission__CheckOut"];
export type ProblemOut = components["schemas"]["app__studio__classic__admission__ProblemOut"];
export type ConsentOut = components["schemas"]["ConsentOut"];
export type CatalogueOut = components["schemas"]["app__studio__classic__catalogue__CatalogueOut"];
export type SourceOut = components["schemas"]["app__studio__classic__catalogue__SourceOut"];
export type FieldOut = components["schemas"]["app__studio__classic__models__FieldOut"];

/** Values the form edits. Keys are TaskVideoRequest fields; the catalogue decides which ones a source or step shows. */
export type Params = Record<string, string | number | boolean | string[] | null>;

export const DRAFT_KEY = "create-sources.draft";
export const DRAFT_VERSION = 1;
export const STEPS = ["script", "image", "voice", "music", "subtitle", "export"] as const;
export type StepId = (typeof STEPS)[number];

export const DEFAULT_PARAMS: Params = {
  writerKind: "local",
  custom_position: null,
  subtitle_animation: null,
  subtitle_display_mode: null,
  rounded_subtitle_background: null,
  text_background_color: null,
  video_fit_mode: null,
  image_motion: null,
  video_clip_speed: null,
  n_threads: null,
  voxcpm_reference_upload: null,
  voxcpm_prompt_upload: null,
  voxcpm_prompt_text: "",
  voxcpm_high_fidelity: false,
  voxcpm_separate_prompt: false,
  video_subject: "",
  video_script: "",
  video_terms: "",
  video_language: "",
  paragraph_number: 1,
  video_script_prompt: "",
  custom_system_prompt: "",
  video_source: "pexels",
  match_materials_to_script: false,
  video_aspect: "9:16",
  video_concat_mode: "random",
  video_transition_mode: null,
  video_clip_duration: 5,
  video_count: 1,
  voice_name: "",
  voice_mode: "tts",
  voice_volume: 1,
  voice_rate: 1,
  custom_audio_file: null,
  video_materials: null,
  bgm_type: "random",
  bgm_volume: 0.2,
  bgm_file: null,
  preset_song: null,
  sonilo_bgm_prompt: "",
  video_music_prompt: "",
  subtitle_enabled: true,
  subtitle_position: "bottom",
  font_name: "", // blank: the server picks a font that can draw the script
  font_size: 60,
  text_fore_color: "#FFFFFF",
  stroke_color: "#000000",
  stroke_width: 1.5,
};

/** Fields whose value is an upload id from the uploads API (never a path typed by the person). */
export const UPLOAD_FIELDS = ["custom_audio_file", "bgm_file"] as const;

export function isParams(value: unknown): value is Params {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const v = value as Record<string, unknown>;
  return typeof v.video_subject === "string" && typeof v.video_source === "string";
}

/** Consent ticks: a confirm_*_charge flag and the named paid-voice flag. */
export const CONSENT_FLAG = /^(confirm_.+_charge|useapi_voice)$/;

export function mergeDraft(draft: Partial<Params>, catalogue?: CatalogueOut): Params {
  const out: Params = { ...DEFAULT_PARAMS };
  for (const key of Object.keys(DEFAULT_PARAMS)) {
    if (draft[key] !== undefined) out[key] = draft[key] as Params[string];
  }
  if (catalogue) {
    for (const group of [...catalogue.groups, ...catalogue.sources, ...catalogue.tts]) {
      for (const field of group.fields ?? []) {
        if (draft[field.param] !== undefined) out[field.param] = draft[field.param] as Params[string];
      }
    }
  }
  return out;
}

/** The body the server takes: empty strings and unset uploads are left out, so defaults apply. */
export function buildParams(form: Params): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(form)) {
    if (key === "writerKind" || value === null || (value === "" && key !== "bgm_type")) continue;
    body[key] = value;
  }
  // The form keeps upload ids; the request takes materials.
  if (Array.isArray(form.video_materials)) body.video_materials = form.video_materials.map((url) => ({ provider: "upload", url }));
  // The request requires the topic key even when it is empty: the check then reports it as a missing field.
  body.video_subject = String(form.video_subject ?? "");
  return body;
}

/** The consent flags a person may tick: the field names on the request (confirm_*_charge). */
export function consentFlags(check: CheckOut | undefined): string[] {
  return (check?.consents ?? []).map((c) => c.flag);
}

/** A consent is valid only for the exact inputs it was given for. Any change to the inputs clears the ticks. */
export function keepConsents(ticked: string[], previousSignature: string | null, nextSignature: string | null): string[] {
  if (previousSignature === null || previousSignature === nextSignature) return ticked;
  return [];
}

/** Which steps still have something missing, from the server's problem list. The field name is the param. */
export const STEP_OF_FIELD: Record<string, StepId> = {
  video_subject: "script",
  video_script: "script",
  video_terms: "script",
  video_source: "image",
  video_materials: "image",
  voxcpm_reference_upload: "voice",
  voxcpm_prompt_upload: "voice",
  voxcpm_prompt_text: "voice",
  voice_name: "voice",
  custom_audio_file: "voice",
  bgm_file: "music",
  font_name: "subtitle",
};

export function stepOfProblem(problem: ProblemOut): StepId {
  return STEP_OF_FIELD[problem.field] ?? "export";
}

/** The step marks shown on the rail: only real gaps. */
export function missingByStep(problems: ProblemOut[] | undefined): Record<StepId, number> {
  const counts: Record<StepId, number> = { script: 0, image: 0, voice: 0, music: 0, subtitle: 0, export: 0 };
  for (const p of problems ?? []) counts[stepOfProblem(p)] += 1;
  return counts;
}

/** The sources of one group, in the order of the old select. Labels are the step's own texts (messages). */
export const GROUP_ORDER = ["stock_video", "ai_video", "ai_image", "local"] as const;

export function sourcesByGroup(sources: SourceOut[]): Array<{ group: string; items: SourceOut[] }> {
  return GROUP_ORDER.map((group) => ({ group, items: sources.filter((s) => s.group === group) })).filter((g) => g.items.length > 0);
}

/** The summary lines in people words. The caller passes its texts, so this file holds no Vietnamese. */
export type SummaryTexts = {
  noSubject: string;
  subject: (value: string) => string;
  source: (value: string) => string;
  aspect: (value: string) => string;
  subtitleOn: string;
  subtitleOff: string;
};

export function summaryLines(form: Params, catalogue: CatalogueOut | undefined, texts: SummaryTexts, aspectLabel: Record<string, string>): string[] {
  const source = catalogue?.sources.find((s) => s.id === form.video_source);
  return [
    form.video_subject ? texts.subject(String(form.video_subject)) : texts.noSubject,
    texts.source(source?.label ?? String(form.video_source)),
    texts.aspect(aspectLabel[String(form.video_aspect)] ?? String(form.video_aspect)),
    form.subtitle_enabled ? texts.subtitleOn : texts.subtitleOff,
  ];
}

/** What the page remembers about an upload to show it: the id is what the form keeps, this is only for the thumbnail and the name. */
export type FileMeta = { name: string; url: string; kind: "video" | "image" | "audio" | "text" | "file" };
export type FileMetaMap = Record<string, FileMeta>;
export const FILES_KEY = "create-sources.files";
export const FILES_VERSION = 1;
export function isFileMap(value: unknown): value is FileMetaMap {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A field shows only when its rule holds: each `visible_when` entry names a param and the values that show it ("*" = any value set). */
export function isVisible(rule: Record<string, string[]> | null | undefined, form: Params): boolean {
  if (!rule) return true;
  return Object.entries(rule).every(([param, allowed]) => {
    const value = form[param];
    const set = value !== null && value !== undefined && value !== "" && value !== false;
    if (allowed.includes("*")) return set;
    if (typeof value === "boolean") return allowed.some((item) => item.toLowerCase() === String(value));
    if (Array.isArray(value)) return value.some((item) => allowed.includes(item));
    return allowed.includes(String(value));
  });
}

/** Keys a saved settings dump may not carry into the form: uploads are ids of this session's files, never restored from a dump. */
const NOT_FROM_A_DUMP = ["writerKind", "voxcpm_reference_upload", "voxcpm_prompt_upload", "custom_audio_file", "bgm_file", "video_materials"];

/** A settings dump (a VideoParams-like object, from a finished run or a preset) as a draft patch. Pure: no state, no I/O. */
export function presetToDraftPatch(params: Record<string, unknown>): Partial<Params> {
  const picked: Partial<Params> = {};
  for (const key of Object.keys(DEFAULT_PARAMS)) {
    if (NOT_FROM_A_DUMP.includes(key)) continue;
    if (params[key] !== undefined && params[key] !== null) picked[key] = params[key] as Params[string];
  }
  return picked;
}
