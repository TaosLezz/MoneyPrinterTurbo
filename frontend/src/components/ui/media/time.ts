import { formatDuration } from "@/lib/format";

export { formatDuration };

/** "00:32" / "1:02:05" / "32,5" / "32.5" → seconds. Returns null when it cannot be read. */
export function parseTime(input: string): number | null {
  const text = input.trim().replace(",", ".");
  if (!text) return null;
  if (/^\d+(\.\d+)?$/.test(text)) return Number(text);
  const parts = text.split(":");
  if (parts.length < 2 || parts.length > 3) return null;
  const numbers = parts.map((p) => Number(p));
  if (numbers.some((n) => !Number.isFinite(n) || n < 0)) return null;
  return numbers.reduce((total, n) => total * 60 + n, 0);
}

export function clamp(value: number, min: number, max: number): number {
  if (Number.isNaN(value)) return min;
  return Math.min(max, Math.max(min, value));
}

/** Seconds → frame index at fps, and back. Used by frame stepping. */
export function snapToFrame(seconds: number, fps: number): number {
  const safeFps = fps > 0 ? fps : 30;
  return Math.round(seconds * safeFps) / safeFps;
}

/** Percent position of `value` inside [0, total], clamped. Returns 0 for an unknown total. */
export function percentOf(value: number, total: number | null | undefined): number {
  if (!total || total <= 0 || !Number.isFinite(value)) return 0;
  return clamp((value / total) * 100, 0, 100);
}

const COMMON_RATIOS = [[9, 16], [16, 9], [1, 1], [3, 4], [4, 3], [4, 5], [5, 4], [2, 3], [3, 2], [21, 9]];

/** "9:16" for width/height, also when the size was rounded to even pixels (320×568). Null when a side is missing. */
export function aspectLabel(width?: number | null, height?: number | null): string | null {
  if (!width || !height) return null;
  const common = COMMON_RATIOS.find(([w, h]) => Math.abs((width * h) / (height * w) - 1) < 0.01);
  if (common) return common.join(":");
  const gcd = (a: number, b: number): number => (b === 0 ? a : gcd(b, a % b));
  const d = gcd(width, height);
  return `${width / d}:${height / d}`;
}
