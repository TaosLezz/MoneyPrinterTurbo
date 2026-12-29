/**
 * Formatters for the Vietnamese default. Numbers and dates use vi-VN; durations
 * are always mm:ss (or h:mm:ss past an hour) so they line up in tabular figures.
 */
export const DEFAULT_LOCALE = "vi-VN";

/** 0 → "00:00", 32.4 → "00:32", 3725 → "1:02:05". Negative and invalid values show "--:--". */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return "--:--";
  }
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const mm = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(mm)}:${pad(ss)}` : `${pad(mm)}:${pad(ss)}`;
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"] as const;

/** 1536 → "1,5 KB" (vi decimal comma). Uses binary steps, the way file managers do. */
export function formatFileSize(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) return "--";
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const digits = unit === 0 || value >= 100 ? 0 : 1;
  return `${new Intl.NumberFormat(DEFAULT_LOCALE, {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value)} ${BYTE_UNITS[unit]}`;
}

export function formatNumber(value: number | null | undefined, options?: Intl.NumberFormatOptions): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return new Intl.NumberFormat(DEFAULT_LOCALE, options).format(value);
}

export function formatPercent(fraction: number | null | undefined): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return "--";
  return `${formatNumber(Math.round(Math.min(1, Math.max(0, fraction)) * 100))}%`;
}

/** Date and time in vi-VN, for example "29/12/2026 14:05". Pass a Date or epoch milliseconds. */
export function formatDateTime(value: Date | number | null | undefined): string {
  if (value === null || value === undefined) return "--";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "--";
  return new Intl.DateTimeFormat(DEFAULT_LOCALE, {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/**
 * Relative time in Vietnamese: "vừa xong", "5 phút trước", "2 giờ trước", "3 ngày trước".
 * The backend sends `created_at` in seconds since 1970; pass `unit: "s"` for those.
 */
export function formatRelative(
  value: Date | number | null | undefined,
  now: number = Date.now(),
  unit: "ms" | "s" = "ms",
): string {
  if (value === null || value === undefined) return "--";
  const time = value instanceof Date ? value.getTime() : unit === "s" ? value * 1000 : value;
  if (!Number.isFinite(time)) return "--";
  const diffSeconds = Math.round((now - time) / 1000);
  if (diffSeconds < 45) return "vừa xong";
  const minutes = Math.round(diffSeconds / 60);
  if (minutes < 60) return `${minutes} phút trước`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} ngày trước`;
  return formatDateTime(time);
}
