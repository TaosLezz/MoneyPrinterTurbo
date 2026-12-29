"use client";

import { useEffect, useRef } from "react";

/**
 * Keyboard shortcuts. A shortcut is written like "mod+k", "?" or "shift+/".
 * `mod` is Cmd on macOS and Ctrl elsewhere. Shortcuts are ignored while the
 * person types in a field (unless `allowInInput` is set) and inside dialogs
 * that opt out.
 */
export type ShortcutSpec = {
  key: string;
  mod?: boolean;
  shift?: boolean;
  alt?: boolean;
};

export function parseShortcut(combo: string): ShortcutSpec {
  const parts = combo.toLowerCase().split("+").map((part) => part.trim());
  const key = parts[parts.length - 1];
  return {
    key: key === "/" ? "?" : key,
    mod: parts.includes("mod"),
    shift: parts.includes("shift"),
    alt: parts.includes("alt"),
  };
}

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

export function matchesShortcut(event: KeyboardEvent, spec: ShortcutSpec, isMac: boolean): boolean {
  const mod = isMac ? event.metaKey : event.ctrlKey;
  if (Boolean(spec.mod) !== mod) return false;
  if (Boolean(spec.alt) !== event.altKey) return false;
  if (spec.key === "?") return event.key === "?" || (event.key === "/" && event.shiftKey);
  // Shift changes the letter's case; compare lower-case keys and check shift separately.
  if (spec.shift !== event.shiftKey && spec.key.length === 1 && /[a-z]/.test(spec.key)) return false;
  return event.key.toLowerCase() === spec.key;
}

export function useShortcut(
  combo: string,
  handler: (event: KeyboardEvent) => void,
  options: { enabled?: boolean; allowInInput?: boolean } = {},
) {
  const latest = useRef(handler);
  useEffect(() => {
    latest.current = handler;
  });
  const { enabled = true, allowInInput = false } = options;

  useEffect(() => {
    if (!enabled) return;
    const spec = parseShortcut(combo);
    const isMac = typeof navigator !== "undefined" && /mac/i.test(navigator.platform);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented) return;
      if (!allowInInput && isTypingTarget(event.target)) return;
      if (!matchesShortcut(event, spec, isMac)) return;
      event.preventDefault();
      latest.current(event);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [combo, enabled, allowInInput]);
}
