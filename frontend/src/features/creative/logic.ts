/** Pure rules of the topic → films form. No React here: tested in logic.test.ts. */

export const COUNT_MIN = 1;
export const COUNT_MAX = 10;
export const SECONDS_MIN = 15;
export const SECONDS_MAX = 90;
export const SECONDS_STEP = 5;
export const BUDGET_MAX = 100;
export const TOPIC_MAX = 300;

export const RATIOS = ["9:16", "16:9", "1:1"] as const;
export type Ratio = (typeof RATIOS)[number];

export type Price = { read: number; write: number };

export type CreativeForm = {
  topic: string;
  count: number;
  seconds: number;
  aspectRatio: Ratio;
  style: string;
  /** true: build the draft at once; false: write the storyboards only. */
  build: boolean;
  /** Spending limit in USD. 0 means no limit. */
  budgetUsd: number;
  /** Prices the person typed for each paid writer, USD per million tokens. */
  prices: Record<string, Price>;
  /** Character of the store whose voice narrates. "" keeps the default voice. */
  characterId?: string;
};

export const DEFAULT_FORM: CreativeForm = {
  topic: "",
  count: 1,
  seconds: 30,
  aspectRatio: "9:16",
  style: "",
  build: false,
  budgetUsd: 0,
  prices: {},
  characterId: "",
};

export type FormErrors = Partial<Record<"topic" | "count" | "seconds" | "budgetUsd" | "prices" | "consent", string>>;

export function clampCount(n: number): number {
  return Math.min(COUNT_MAX, Math.max(COUNT_MIN, Math.round(Number.isFinite(n) ? n : COUNT_MIN)));
}

/** Snaps to the 5-second grid the engine uses (15 to 90 s). */
export function clampSeconds(n: number): number {
  const snapped = Math.round((Number.isFinite(n) ? n : SECONDS_MIN) / SECONDS_STEP) * SECONDS_STEP;
  return Math.min(SECONDS_MAX, Math.max(SECONDS_MIN, snapped));
}

/**
 * Checks what the engine would refuse anyway, so the message comes before the click.
 * `paid` lists the paid writers that are ready to run (from the readiness answer).
 */
export function validateForm(form: CreativeForm, paid: readonly string[], consent: boolean): FormErrors {
  const errors: FormErrors = {};
  if (form.topic.trim().length === 0) errors.topic = "Nhập chủ đề để bắt đầu.";
  else if (form.topic.trim().length > TOPIC_MAX) errors.topic = `Chủ đề dài tối đa ${TOPIC_MAX} ký tự.`;
  if (form.count < COUNT_MIN || form.count > COUNT_MAX) errors.count = `Chọn từ ${COUNT_MIN} đến ${COUNT_MAX} phim.`;
  if (form.seconds < SECONDS_MIN || form.seconds > SECONDS_MAX) errors.seconds = `Chọn từ ${SECONDS_MIN} đến ${SECONDS_MAX} giây.`;
  if (form.budgetUsd < 0 || form.budgetUsd > BUDGET_MAX) errors.budgetUsd = `Giới hạn chi tiêu từ 0 đến ${BUDGET_MAX} USD.`;
  if (form.budgetUsd > 0 && missingPrices(form, paid).length > 0) {
    errors.prices = "Nhập giá của nguồn trả phí để tính được giới hạn chi tiêu.";
  }
  // Consent is per run and needed whenever a paid writer may bill; the server refuses without it.
  if (paid.length > 0 && !consent) errors.consent = "Đánh dấu ô đồng ý để dùng nguồn trả phí cho lượt này.";
  return errors;
}

/** Paid writers whose price is not typed yet (zero counts as typed only when it is not blank). */
export function missingPrices(form: CreativeForm, paid: readonly string[]): string[] {
  return paid.filter((name) => form.prices[name] === undefined);
}

export function needsConsent(paid: readonly string[]): boolean {
  return paid.length > 0;
}

/** Body for POST /api/v1/studio/creative/requests. Prices go only for the paid writers that are ready. */
export function buildRequestBody(form: CreativeForm, paid: readonly string[], consent: boolean) {
  const prices: Record<string, Price> = {};
  for (const name of paid) {
    const price = form.prices[name];
    if (price) prices[name] = { read: price.read, write: price.write };
  }
  return {
    topic: form.topic.trim(),
    count: clampCount(form.count),
    seconds: clampSeconds(form.seconds),
    aspect_ratio: form.aspectRatio,
    style: form.style.trim(),
    build: form.build,
    budget_usd: Math.min(BUDGET_MAX, Math.max(0, form.budgetUsd)),
    consent: paid.length > 0 ? consent : false,
    // Sent only when a character is chosen: without it the body is the same as before.
    ...(form.characterId ? { character_id: form.characterId } : {}),
    prices,
  };
}

/** Words for the number of model calls, from the estimate endpoint. */
export function callsText(min: number, max: number): string {
  if (min === max) return `${min} lần gọi nguồn viết`;
  return `${min}–${max} lần gọi nguồn viết`;
}

/** Plain state label for a request row. */
export function requestStateLabel(state: string): string {
  switch (state) {
    case "queued":
      return "Đang chờ";
    case "running":
      return "Đang viết";
    case "done":
      return "Xong";
    case "written":
      return "Đã viết kịch bản";
    case "failed":
      return "Lỗi";
    case "idle":
      return "Chưa chạy";
    default:
      return "Đang xử lý";
  }
}

export function isActiveState(state: string): boolean {
  return state === "queued" || state === "running";
}

// ---- Tabs and selection in the URL --------------------------------------------------------

export const TABS = ["topic", "scenes", "models"] as const;
export type Tab = (typeof TABS)[number];

/** Unknown or missing tab → the topic tab, as the old page did. */
export function parseTab(value: string | null | undefined): Tab {
  return (TABS as readonly string[]).includes(value ?? "") ? (value as Tab) : "topic";
}

// ---- Storyboard editor --------------------------------------------------------------------

export const SCENE_DURATION_MAX = 120;
export const NARRATION_MAX = 600;

export type ShotDraft = { id: string; narration: string; duration: number };
export type ShotEditOut = { id: string; narration?: string | null; duration?: number | null };

/** Only the shots and fields that changed. The engine refuses anything it does not accept. */
export function changedShots(original: readonly ShotDraft[], draft: readonly ShotDraft[]): ShotEditOut[] {
  const before = new Map(original.map((s) => [s.id, s]));
  const out: ShotEditOut[] = [];
  for (const shot of draft) {
    const prior = before.get(shot.id);
    if (!prior) continue;
    const edit: ShotEditOut = { id: shot.id };
    if (shot.narration !== prior.narration) edit.narration = shot.narration;
    if (shot.duration !== prior.duration) edit.duration = shot.duration;
    if (edit.narration !== undefined || edit.duration !== undefined) out.push(edit);
  }
  return out;
}

export function validateShot(shot: ShotDraft): string | null {
  if (!(shot.duration > 0) || shot.duration > SCENE_DURATION_MAX) return `Độ dài cảnh từ 0 đến ${SCENE_DURATION_MAX} giây.`;
  if (shot.narration.length > NARRATION_MAX) return `Lời đọc tối đa ${NARRATION_MAX} ký tự.`;
  return null;
}

export type ProblemGroup = { scene: string | null; items: string[] };

/**
 * Groups the engine's checks by scene. A problem that starts with "<shot id>: " belongs to that
 * scene; the rest is shown once under "Chung" (the whole storyboard).
 */
export function groupProblems(problems: readonly string[], shotIds: readonly string[]): ProblemGroup[] {
  const known = new Set(shotIds);
  const groups = new Map<string | null, string[]>();
  for (const problem of problems) {
    const match = /^([A-Za-z0-9_-]+): (.*)$/.exec(problem);
    const scene = match && known.has(match[1]) ? match[1] : null;
    const text = scene && match ? match[2] : problem;
    groups.set(scene, [...(groups.get(scene) ?? []), text]);
  }
  const ordered: ProblemGroup[] = shotIds.filter((id) => groups.has(id)).map((id) => ({ scene: id, items: groups.get(id) ?? [] }));
  if (groups.has(null)) ordered.push({ scene: null, items: groups.get(null) ?? [] });
  return ordered;
}

/** Why building is not allowed right now, in plain words; null when it is. */
export function buildBlocker(opts: { problems: number; dirty: boolean; building: boolean }): string | null {
  if (opts.building) return "Đang dựng. Dừng trước khi dựng lại.";
  if (opts.dirty) return "Lưu bản sửa trước khi dựng.";
  if (opts.problems > 0) return "Sửa các lỗi kiểm tra trước khi dựng.";
  return null;
}

export const BUILD_ACTIVE = ["queued", "running"] as const;
export function isBuildActive(state: string): boolean {
  return (BUILD_ACTIVE as readonly string[]).includes(state);
}

export function buildStateLabel(state: string): string {
  switch (state) {
    case "queued":
      return "Đang chờ";
    case "running":
      return "Đang dựng";
    case "finished":
      return "Xong";
    case "failed":
      return "Lỗi";
    case "cancelled":
      return "Đã dừng";
    case "interrupted":
      return "Bị gián đoạn";
    default:
      return "Chưa dựng";
  }
}

/** Percent from the engine (0 to 1), or null when the engine reports none. */
export function percentOf(value: number | null | undefined): number | null {
  if (value === null || value === undefined || !Number.isFinite(value)) return null;
  return Math.round(Math.min(1, Math.max(0, value)) * 100);
}

/** Project id of a creative film: the same id the projects list uses. */
export function projectIdOfFilm(film: string): string {
  return `creative:${film}`;
}

// ---- 3D models ----------------------------------------------------------------------------

export const MODEL_MAX_MEGABYTES_DEFAULT = 100;

/** Name of a model file without its extension, for the default name. */
export function stemOf(fileName: string): string {
  const dot = fileName.lastIndexOf(".");
  return dot > 0 ? fileName.slice(0, dot) : fileName;
}

export function isGlbFile(fileName: string): boolean {
  return fileName.toLowerCase().endsWith(".glb");
}
