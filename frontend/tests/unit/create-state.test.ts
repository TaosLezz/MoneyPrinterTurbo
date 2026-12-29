import { describe, expect, it } from "vitest";

import { DEFAULT_INPUT, canStart, chipSummary, isCreateInput, isStartKey, looksLikeScript, newIdempotencyKey, styleLabel } from "@/features/create/state";

describe("chip summary", () => {
  it("reads the current choices at a glance", () => {
    expect(chipSummary(DEFAULT_INPUT, "Tự động").join(" · ")).toBe("Tự động · 30 giây · 9:16 · 1 video · Giọng: Tự động");
  });
});

describe("draft shape", () => {
  it("accepts the composer's own fields", () => {
    expect(isCreateInput(DEFAULT_INPUT)).toBe(true);
  });

  it("refuses anything that is not the composer's shape", () => {
    expect(isCreateInput(null)).toBe(false);
    expect(isCreateInput({ ...DEFAULT_INPUT, topic: 3 })).toBe(false);
    expect(isCreateInput({ ...DEFAULT_INPUT, topic: "x".repeat(301) })).toBe(false);
    expect(isCreateInput({ ...DEFAULT_INPUT, script: 5 })).toBe(false);
  });
});

describe("paste and keys", () => {
  it("offers a script for several lines or a long block", () => {
    expect(looksLikeScript("một dòng")).toBe(false);
    expect(looksLikeScript("a\nb\nc")).toBe(true);
    expect(looksLikeScript("x".repeat(300))).toBe(true);
  });

  it("starts on Ctrl or Cmd with Enter only", () => {
    expect(isStartKey({ key: "Enter", ctrlKey: true, metaKey: false })).toBe(true);
    expect(isStartKey({ key: "Enter", ctrlKey: false, metaKey: true })).toBe(true);
    expect(isStartKey({ key: "Enter", ctrlKey: false, metaKey: false })).toBe(false);
  });
});

describe("start gate", () => {
  it("needs a topic, no blocking problem, and nothing pending", () => {
    expect(canStart({ ...DEFAULT_INPUT, topic: "Biển" }, 0, false)).toBe(true);
    expect(canStart(DEFAULT_INPUT, 0, false)).toBe(false);
    expect(canStart({ ...DEFAULT_INPUT, topic: "Biển" }, 1, false)).toBe(false);
    expect(canStart({ ...DEFAULT_INPUT, topic: "Biển" }, 0, true)).toBe(false);
  });
});

describe("labels and keys", () => {
  it("falls back to a readable label", () => {
    expect(styleLabel("auto", {})).toBe("Tự động");
    expect(styleLabel("creative", { creative: "Phim hoạt hình AI" })).toBe("Phim hoạt hình AI");
  });

  it("makes a fresh idempotency key per attempt", () => {
    expect(newIdempotencyKey(() => "abc")).toBe("home-abc");
    expect(newIdempotencyKey(() => "x")).not.toBe(newIdempotencyKey(() => "y"));
  });
});
