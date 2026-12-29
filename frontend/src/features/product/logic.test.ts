import { describe, expect, it } from "vitest";

import { copyValue, framesDone, photoStillKept, UPLOAD_TTL_MS } from "./logic";

describe("copyValue", () => {
  it("a blank field lets AI or the style decide (null)", () => {
    expect(copyValue({ text: "   ", hidden: false })).toBeNull();
  });
  it("hidden sends an empty string, whatever is typed", () => {
    expect(copyValue({ text: "Tai nghe", hidden: true })).toBe("");
  });
  it("typed text is trimmed", () => {
    expect(copyValue({ text: "  Tai nghe X  ", hidden: false })).toBe("Tai nghe X");
  });
});

describe("photo draft expiry", () => {
  it("keeps a photo for 47 hours, then asks again", () => {
    const now = 1_000_000_000_000;
    expect(photoStillKept(now - 1000, now)).toBe(true);
    expect(photoStillKept(now - UPLOAD_TTL_MS - 1, now)).toBe(false);
  });
});

describe("framesDone", () => {
  it("reports frames only when the engine reported a fraction", () => {
    expect(framesDone(null, 720)).toBeNull();
    expect(framesDone(0.5, 720)).toBe(360);
    expect(framesDone(1.4, 720)).toBe(720);
  });
});
