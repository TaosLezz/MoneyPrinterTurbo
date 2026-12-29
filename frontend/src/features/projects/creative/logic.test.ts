import { describe, expect, it } from "vitest";

import { canRebuild, clock, filmNameOf, moodKey, rulerPercent, scoreText, sortFindings } from "./logic";

describe("film page rules", () => {
  it("reads the film name from the job id", () => {
    expect(filmNameOf("creative:drained-ocean-50")).toBe("drained-ocean-50");
    expect(filmNameOf("vietnamese:abc")).toBe("vietnamese:abc");
  });

  it("places a time on the ruler and never beyond it", () => {
    expect(rulerPercent(15, 30)).toBe(50);
    expect(rulerPercent(40, 30)).toBe(100);
    expect(rulerPercent(5, null)).toBeNull();
    expect(rulerPercent(Number.NaN, 30)).toBeNull();
  });

  it("writes time as m:ss.t", () => {
    expect(clock(0)).toBe("0:00.0");
    expect(clock(19.94)).toBe("0:19.9");
    expect(clock(125.2)).toBe("2:05.2");
    expect(clock(-1)).toBe("--:--");
  });

  it("shows a score against its maximum", () => {
    expect(scoreText(12, 15)).toBe("12 / 15");
    expect(scoreText(7.25, 10)).toBe("7.3 / 10");
  });

  it("lists the major findings first, then by time", () => {
    const sorted = sortFindings([
      { severity: "minor", start: 1 },
      { severity: "major", start: 9 },
      { severity: "minor", start: 0 },
    ]);
    expect(sorted.map((f) => [f.severity, f.start])).toEqual([["major", 9], ["minor", 0], ["minor", 1]]);
  });

  it("names a mood in plain words and never shows an internal id", () => {
    expect(moodKey("curious")).toBe("moodCurious");
    expect(moodKey("unknown_mood_x")).toBe("moodOther");
    expect(moodKey("")).toBeNull();
  });

  it("allows a rebuild only with a storyboard the editor can save", () => {
    expect(canRebuild("abc")).toBe(true);
    expect(canRebuild(null)).toBe(false);
  });
});
