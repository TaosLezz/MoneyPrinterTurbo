import { describe, expect, it } from "vitest";
import {
  canCompare,
  clickSelect,
  EMPTY_SELECTION,
  moveFocus,
  retainVisible,
  selectAll,
  toggleFocus,
} from "../selection";

const ids = ["a", "b", "c", "d", "e", "f", "g", "h"];

describe("selection", () => {
  it("a plain click selects exactly one item and sets the anchor", () => {
    const s = clickSelect(EMPTY_SELECTION, ids, "c");
    expect(s.ids).toEqual(["c"]);
    expect(s.anchor).toBe("c");
  });

  it("Ctrl or Cmd toggles without losing the rest", () => {
    let s = clickSelect(EMPTY_SELECTION, ids, "a");
    s = clickSelect(s, ids, "d", { additive: true });
    expect(s.ids).toEqual(["a", "d"]);
    s = clickSelect(s, ids, "a", { additive: true });
    expect(s.ids).toEqual(["d"]);
  });

  it("Shift selects the whole range from the anchor, in either direction", () => {
    const anchored = clickSelect(EMPTY_SELECTION, ids, "b");
    expect(clickSelect(anchored, ids, "e", { shift: true }).ids).toEqual(["b", "c", "d", "e"]);
    expect(clickSelect(anchored, ids, "a", { shift: true }).ids).toEqual(["a", "b"]);
  });

  it("Shift without an anchor behaves like a plain click", () => {
    expect(clickSelect(EMPTY_SELECTION, ids, "f", { shift: true }).ids).toEqual(["f"]);
  });

  it("arrow keys move one item, clamped at both ends", () => {
    let s = clickSelect(EMPTY_SELECTION, ids, "a");
    s = moveFocus(s, ids, 1);
    expect(s.focus).toBe("b");
    expect(s.ids).toEqual(["b"]);
    expect(moveFocus(clickSelect(EMPTY_SELECTION, ids, "h"), ids, 1).focus).toBe("h");
    expect(moveFocus(clickSelect(EMPTY_SELECTION, ids, "a"), ids, -1).focus).toBe("a");
  });

  it("Shift with arrows extends the range; vertical moves jump a row of columns", () => {
    let s = clickSelect(EMPTY_SELECTION, ids, "a");
    s = moveFocus(s, ids, 1, true);
    expect(s.ids).toEqual(["a", "b"]);
    const grid = clickSelect(EMPTY_SELECTION, ids, "a");
    expect(moveFocus(grid, ids, 1, false, 3).focus).toBe("d");
  });

  it("Space toggles only the focused item", () => {
    let s = clickSelect(EMPTY_SELECTION, ids, "a");
    s = moveFocus(s, ids, 2, false);
    expect(s.ids).toEqual(["c"]);
    s = toggleFocus(s);
    expect(s.ids).toEqual([]);
    s = toggleFocus(s);
    expect(s.ids).toEqual(["c"]);
  });

  it("selects everything loaded and keeps only what is still on screen", () => {
    expect(selectAll(ids).ids).toHaveLength(8);
    const s = { ids: ["a", "zz"], anchor: "zz", focus: "a" };
    const kept = retainVisible(s, ids);
    expect(kept.ids).toEqual(["a"]);
    expect(kept.anchor).toBeNull();
    expect(kept.focus).toBe("a");
  });

  it("compare needs two to four items", () => {
    expect(canCompare({ ids: ["a"], anchor: null, focus: null })).toBe(false);
    expect(canCompare({ ids: ["a", "b"], anchor: null, focus: null })).toBe(true);
    expect(canCompare({ ids: ["a", "b", "c", "d"], anchor: null, focus: null })).toBe(true);
    expect(canCompare({ ids: ["a", "b", "c", "d", "e"], anchor: null, focus: null })).toBe(false);
  });
});
