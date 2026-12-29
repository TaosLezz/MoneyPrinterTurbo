/** Pure rules of the anime screen. The same limits as app/studio/anime/spec.py. */

export const BRIEF_MAX = 1200;
export const SHOT_MIN = 8;
export const SHOT_MAX = 420;
export const SHOTS = 3;
export const SEED_MIN = 0;
export const SEED_MAX = 99999999;
export const SEED_DEFAULT = 74136;

export function briefProblem(text: string): string | null {
  const cleaned = text.trim();
  if (!cleaned) return "Nhập kịch bản để viết ba cảnh.";
  if (cleaned.length > BRIEF_MAX) return `Kịch bản dài tối đa ${BRIEF_MAX} ký tự.`;
  return null;
}

/** The first problem with the three shots, in plain Vietnamese, or null when they can be rendered. */
export function shotsProblem(shots: string[]): string | null {
  for (let i = 0; i < SHOTS; i += 1) {
    const text = (shots[i] ?? "").trim();
    if (text.length < SHOT_MIN) return `Cảnh ${i + 1} cần ít nhất ${SHOT_MIN} ký tự.`;
    if (text.length > SHOT_MAX) return `Cảnh ${i + 1} dài tối đa ${SHOT_MAX} ký tự.`;
  }
  return null;
}

export function seedProblem(seed: number): string | null {
  if (!Number.isInteger(seed) || seed < SEED_MIN || seed > SEED_MAX) return `Seed từ ${SEED_MIN} đến ${SEED_MAX}.`;
  return null;
}

export function newKey(prefix: string): string {
  const random = Math.random().toString(36).slice(2, 10).padEnd(8, "0");
  return `${prefix}-${Date.now().toString(36)}-${random}`;
}

/** The message to show for a failed request: the server's sentence, else a plain fallback. */
export function errorText(error: unknown, fallback = "Chưa thực hiện được. Thử lại sau."): string {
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
