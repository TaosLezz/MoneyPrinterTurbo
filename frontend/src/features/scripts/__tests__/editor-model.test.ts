import { describe, expect, it } from "vitest";

import {
  EMPTY_DOC,
  MAX_LINES,
  docStats,
  insertAfter,
  lineSeconds,
  mergeWithNext,
  moveLine,
  patchLine,
  removeAt,
  replaceWithText,
  sameContent,
  splitAt,
  toPlainText,
  type Doc,
  newLine,
} from "../editor-model";

function docOf(...texts: string[]): Doc {
  return { ...EMPTY_DOC, lines: texts.map((text) => newLine(text)) };
}

describe("editor model", () => {
  it("inserts a scene after the given index, or first when there is none", () => {
    const doc = docOf("một", "ba");
    expect(insertAfter(doc, 0, "hai").lines.map((l) => l.text)).toEqual(["một", "hai", "ba"]);
    expect(insertAfter(EMPTY_DOC, -1, "x").lines).toHaveLength(1);
  });

  it("does not grow past the scene limit", () => {
    const full = { ...EMPTY_DOC, lines: Array.from({ length: MAX_LINES }, () => newLine("x")) };
    expect(insertAfter(full, 0).lines).toHaveLength(MAX_LINES);
  });

  it("splits at an offset and trims both halves; nothing is created for an empty half", () => {
    const split = splitAt(docOf("Vàng tăng giá. Lạm phát cao."), 0, 15);
    expect(split.lines.map((l) => l.text)).toEqual(["Vàng tăng giá.", "Lạm phát cao."]);
    expect(splitAt(docOf("abc"), 0, 0).lines).toHaveLength(1);
    expect(splitAt(docOf("abc"), 0, 3).lines).toHaveLength(1);
  });

  it("merges a scene into the one before it, keeping the first id", () => {
    const doc = docOf("một", "hai", "ba");
    const merged = mergeWithNext(doc, 0);
    expect(merged.lines.map((l) => l.text)).toEqual(["một hai", "ba"]);
    expect(merged.lines[0].id).toBe(doc.lines[0].id);
    expect(mergeWithNext(doc, 2)).toBe(doc);
  });

  it("removes and moves scenes, and leaves out-of-range moves alone", () => {
    const doc = docOf("a", "b", "c");
    expect(removeAt(doc, 1).lines.map((l) => l.text)).toEqual(["a", "c"]);
    expect(moveLine(doc, 0, 2).lines.map((l) => l.text)).toEqual(["b", "c", "a"]);
    expect(moveLine(doc, 2, 0).lines.map((l) => l.text)).toEqual(["c", "a", "b"]);
    expect(moveLine(doc, 1, 1)).toBe(doc);
    expect(moveLine(doc, 9, 0)).toBe(doc);
  });

  it("patches one scene and nothing else", () => {
    const doc = docOf("a", "b");
    const next = patchLine(doc, 1, { speaker: "An" });
    expect(next.lines[1].speaker).toBe("An");
    expect(next.lines[0]).toBe(doc.lines[0]);
  });

  it("estimates reading time with the same speed as the server, unless the person set one", () => {
    expect(lineSeconds(newLine("một hai ba bốn"))).toBe(1);
    expect(lineSeconds({ ...newLine("một hai"), seconds: 3.5 })).toBe(3.5);
    expect(docStats(docOf("một hai", "ba")).words).toBe(3);
  });

  it("replaces the scenes from plain text, one per non-empty line", () => {
    const doc = replaceWithText(docOf("cũ"), "  Một   hai \n\n Ba \n");
    expect(doc.lines.map((l) => l.text)).toEqual(["Một hai", "Ba"]);
  });

  it("exports speaker prefixes only when a speaker is set", () => {
    const doc = patchLine(docOf("Chào.", "Tạm biệt."), 0, { speaker: "An" });
    expect(toPlainText(doc)).toBe("An: Chào.\nTạm biệt.");
  });

  it("compares content without ids", () => {
    const a = docOf("x");
    const b = { ...a, lines: a.lines.map((l) => ({ ...l, id: "other" })) };
    expect(sameContent(a, b)).toBe(true);
    expect(sameContent(a, docOf("y"))).toBe(false);
  });
});

import { pushHistory, redoHistory, undoHistory } from "@/hooks/use-undoable";

describe("undo history", () => {
  it("keeps at least 50 steps and walks back through them", () => {
    let state = { past: [] as number[], present: 0, future: [] as number[] };
    for (let i = 1; i <= 60; i += 1) state = pushHistory(state, i, 100);
    for (let i = 0; i < 50; i += 1) state = undoHistory(state);
    expect(state.present).toBe(10);
    state = redoHistory(state);
    expect(state.present).toBe(11);
  });

  it("drops the oldest steps beyond the limit", () => {
    let state = { past: [] as number[], present: 0, future: [] as number[] };
    for (let i = 1; i <= 120; i += 1) state = pushHistory(state, i, 100);
    expect(state.past).toHaveLength(100);
  });
});
