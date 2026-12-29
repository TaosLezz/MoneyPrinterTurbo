import { describe, expect, it } from "vitest";

import { SCENE_LABEL_MAX, sceneLabel } from "./scene-label";

describe("sceneLabel", () => {
  it("uses the narration when it is short", () => {
    expect(sceneLabel({ index: 1, name: "hook", text: "Nếu rút cạn đại dương" })).toBe("Nếu rút cạn đại dương");
  });

  it("cuts at a word and never goes over the limit", () => {
    const label = sceneLabel({ index: 2, name: "sunda", text: "Mới rút tám mươi mét, bạn đã đi bộ được một mạch từ Cà Mau sang tận đảo Borneo." });
    expect(label.endsWith("…")).toBe(true);
    expect(label.length).toBeLessThanOrEqual(SCENE_LABEL_MAX);
    expect(label.startsWith("Mới rút tám mươi mét,")).toBe(true);
  });

  it("cuts a single long word by characters", () => {
    const label = sceneLabel({ index: 3, text: "a".repeat(60) });
    expect(label.length).toBe(SCENE_LABEL_MAX);
  });

  it("falls back to the id, then to the number, when there are no words", () => {
    expect(sceneLabel({ index: 4, name: "ridge", text: "   " })).toBe("ridge");
    expect(sceneLabel({ index: 5, name: null, text: null })).toBe("5");
  });
});
