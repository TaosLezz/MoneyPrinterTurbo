import { describe, expect, it } from "vitest";
import { formatDateVi, nextStep, offsetOutOfRange, reachesSaveRule, segmentsOverlap, SAVE_THRESHOLD } from "../logic";

describe("nextStep", () => {
  it("follows the engine states in order", () => {
    expect(nextStep("discovered")).toBe("separate");
    expect(nextStep("separated")).toBe("evaluate");
    expect(nextStep("evaluated")).toBe("enroll");
    expect(nextStep("saved")).toBe("use");
  });

  it("falls back to separate for an unknown state", () => {
    expect(nextStep("")).toBe("separate");
  });
});

describe("offsetOutOfRange", () => {
  it("uses the engine limits: start and other 0 to 37, lengths 3 to 12", () => {
    expect(offsetOutOfRange("start", 37)).toBe(false);
    expect(offsetOutOfRange("start", 37.5)).toBe(true);
    expect(offsetOutOfRange("duration", 2.9)).toBe(true);
    expect(offsetOutOfRange("length", 12)).toBe(false);
    expect(offsetOutOfRange("other", null)).toBe(true);
  });
});

describe("segmentsOverlap", () => {
  it("is true when the two segments share time, as the engine refuses them", () => {
    expect(segmentsOverlap({ start: 0, duration: 5, other: 2, length: 5 })).toBe(true);
    expect(segmentsOverlap({ start: 0, duration: 5, other: 5, length: 5 })).toBe(false);
  });
});

describe("reachesSaveRule", () => {
  it("uses the engine's save threshold and is null without a score", () => {
    expect(SAVE_THRESHOLD).toBe(0.45);
    expect(reachesSaveRule(0.45)).toBe(true);
    expect(reachesSaveRule(0.44)).toBe(false);
    expect(reachesSaveRule(null)).toBeNull();
  });
});

describe("formatDateVi", () => {
  it("writes the day first", () => {
    expect(formatDateVi("2026-12-01")).toBe("01/12/2026");
  });
});
