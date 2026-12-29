import { describe, expect, it } from "vitest";

import { formatDuration, formatFileSize, formatPercent, formatRelative } from "@/lib/format";

describe("formatDuration", () => {
  it("prints mm:ss and h:mm:ss", () => {
    expect(formatDuration(0)).toBe("00:00");
    expect(formatDuration(32.9)).toBe("00:32");
    expect(formatDuration(125)).toBe("02:05");
    expect(formatDuration(3725)).toBe("1:02:05");
  });

  it("shows a placeholder for unknown or invalid values", () => {
    expect(formatDuration(null)).toBe("--:--");
    expect(formatDuration(-1)).toBe("--:--");
    expect(formatDuration(Number.NaN)).toBe("--:--");
  });
});

describe("formatFileSize", () => {
  it("uses binary steps and the Vietnamese decimal comma", () => {
    expect(formatFileSize(512)).toBe("512 B");
    expect(formatFileSize(1536)).toBe("1,5 KB");
    expect(formatFileSize(5 * 1024 ** 3)).toBe("5,0 GB");
  });

  it("handles missing sizes", () => {
    expect(formatFileSize(null)).toBe("--");
  });
});

describe("formatPercent", () => {
  it("clamps to 0..100", () => {
    expect(formatPercent(0.5)).toBe("50%");
    expect(formatPercent(1.7)).toBe("100%");
    expect(formatPercent(-1)).toBe("0%");
    expect(formatPercent(undefined)).toBe("--");
  });
});

describe("formatRelative", () => {
  const now = Date.UTC(2026, 11, 29, 12, 0, 0);
  it("speaks in Vietnamese at each scale", () => {
    expect(formatRelative(now - 10_000, now)).toBe("vừa xong");
    expect(formatRelative(now - 5 * 60_000, now)).toBe("5 phút trước");
    expect(formatRelative(now - 2 * 3600_000, now)).toBe("2 giờ trước");
    expect(formatRelative(now - 3 * 86400_000, now)).toBe("3 ngày trước");
  });

  it("reads seconds since 1970 when told so", () => {
    expect(formatRelative((now - 5 * 60_000) / 1000, now, "s")).toBe("5 phút trước");
  });
});
