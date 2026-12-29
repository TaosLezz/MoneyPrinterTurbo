// Pure rules of the trends screen: what the next step is, what the numbers allow, and how a score is read.

export type TrendState = "discovered" | "separated" | "evaluated" | "saved";
export type NextStep = "separate" | "evaluate" | "enroll" | "use";

export const LIMITS = {
  start: [0, 37],
  duration: [3, 12],
  other: [0, 37],
  length: [3, 12],
} as const;

/** The one action the person should take now, from the state the engine reports. */
export function nextStep(state: string): NextStep {
  if (state === "separated") return "evaluate";
  if (state === "evaluated") return "enroll";
  if (state === "saved") return "use";
  return "separate";
}

export type OffsetField = keyof typeof LIMITS;

export function offsetOutOfRange(field: OffsetField, value: number | null): boolean {
  if (value === null || Number.isNaN(value)) return true;
  const [low, high] = LIMITS[field];
  return value < low || value > high;
}

/** The engine refuses two overlapping segments; the screen says so before the click. */
export function segmentsOverlap(o: { start: number; duration: number; other: number; length: number }): boolean {
  return Math.min(o.start + o.duration, o.other + o.length) > Math.max(o.start, o.other);
}

/** The engine's own rule (vn/profiles.py MIN_SIMILARITY): a take is saved only at or above this score. */
export const SAVE_THRESHOLD = 0.45;

/** Similarity compares timbre. The screen shows the number and whether it reaches the save rule, never a share of people. */
export function reachesSaveRule(score: number | null | undefined): boolean | null {
  if (score === null || score === undefined) return null;
  return score >= SAVE_THRESHOLD;
}

export function formatViews(count: number): string {
  return new Intl.NumberFormat("vi-VN").format(count);
}

export function formatDateVi(iso: string): string {
  const [y, m, d] = iso.split("-");
  return y && m && d ? `${d}/${m}/${y}` : iso;
}
