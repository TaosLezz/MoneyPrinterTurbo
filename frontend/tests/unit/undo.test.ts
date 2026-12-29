import { describe, expect, it } from "vitest";

import { pushHistory, redoHistory, undoHistory } from "@/hooks/use-undoable";

describe("undo history", () => {
  it("records steps, then undoes and redoes them", () => {
    let state = { past: [], present: "a", future: [] } as { past: string[]; present: string; future: string[] };
    state = pushHistory(state, "b", 10);
    state = pushHistory(state, "c", 10);
    expect(state.present).toBe("c");
    state = undoHistory(state);
    expect(state.present).toBe("b");
    state = redoHistory(state);
    expect(state.present).toBe("c");
  });

  it("drops redo steps after a new change", () => {
    let state = { past: ["a"], present: "b", future: ["c"] };
    state = pushHistory(state, "d", 10);
    expect(state.future).toEqual([]);
    expect(state.present).toBe("d");
  });

  it("caps the history length", () => {
    let state = { past: [], present: 0, future: [] } as { past: number[]; present: number; future: number[] };
    for (let i = 1; i <= 5; i += 1) state = pushHistory(state, i, 3);
    expect(state.past).toEqual([2, 3, 4]);
  });

  it("does nothing when there is nothing to undo or redo", () => {
    const state = { past: [], present: 1, future: [] };
    expect(undoHistory(state)).toBe(state);
    expect(redoHistory(state)).toBe(state);
  });

  it("does not record an identical value", () => {
    const state = { past: [], present: 1, future: [] };
    expect(pushHistory(state, 1, 10)).toBe(state);
  });
});
