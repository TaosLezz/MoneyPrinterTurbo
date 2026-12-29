import { describe, expect, it } from "vitest";

import { isTypingTarget, matchesShortcut, parseShortcut } from "@/hooks/use-shortcut";

const key = (init: KeyboardEventInit) => new KeyboardEvent("keydown", init);

describe("shortcuts", () => {
  it("parses combos", () => {
    expect(parseShortcut("mod+k")).toEqual({ key: "k", mod: true, shift: false, alt: false });
    expect(parseShortcut("?")).toEqual({ key: "?", mod: false, shift: false, alt: false });
  });

  it("uses Cmd on macOS and Ctrl elsewhere", () => {
    const spec = parseShortcut("mod+k");
    expect(matchesShortcut(key({ key: "k", metaKey: true }), spec, true)).toBe(true);
    expect(matchesShortcut(key({ key: "k", ctrlKey: true }), spec, true)).toBe(false);
    expect(matchesShortcut(key({ key: "k", ctrlKey: true }), spec, false)).toBe(true);
  });

  it("matches ? with or without shift", () => {
    const spec = parseShortcut("?");
    expect(matchesShortcut(key({ key: "?" }), spec, false)).toBe(true);
    expect(matchesShortcut(key({ key: "/", shiftKey: true }), spec, false)).toBe(true);
    expect(matchesShortcut(key({ key: "k" }), spec, false)).toBe(false);
  });

  it("recognises typing targets", () => {
    const input = document.createElement("input");
    const div = document.createElement("div");
    expect(isTypingTarget(input)).toBe(true);
    expect(isTypingTarget(div)).toBe(false);
    expect(isTypingTarget(null)).toBe(false);
  });
});
