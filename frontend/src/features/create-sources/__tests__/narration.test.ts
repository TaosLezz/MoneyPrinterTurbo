import { describe, expect, it } from "vitest";

import { narrationKey } from "../narration";

const base = { text: "Cà phê giúp tỉnh táo.", voice: "mr-IN-AarohiNeural", rate: 1, volume: 1 };

describe("narrationKey (a preview is stale when any of its inputs changes)", () => {
  it("is the same for the same inputs", () => {
    expect(narrationKey(base)).toBe(narrationKey({ ...base }));
  });

  it.each([
    ["text", { text: "Khác" }],
    ["voice", { voice: "vi-VN-HoaiMyNeural" }],
    ["speed", { rate: 1.25 }],
    ["volume", { volume: 0.8 }],
  ])("changes when the %s changes", (_name, change) => {
    expect(narrationKey({ ...base, ...change })).not.toBe(narrationKey(base));
  });
});
