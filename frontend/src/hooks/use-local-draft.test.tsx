import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { useLocalDraft } from "./use-local-draft";

const isText = (value: unknown): value is { text: string } => typeof (value as { text?: unknown })?.text === "string";
const INITIAL = { text: "" };
const open = () => renderHook(() => useLocalDraft({ key: "t.draft", version: 1, initial: INITIAL, validate: isText }));

beforeEach(() => {
  window.localStorage.clear();
  vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

test("an edit made just before a reload is kept", () => {
  const first = open();
  act(() => first.result.current.set({ text: "vàng" }));
  act(() => void window.dispatchEvent(new Event("pagehide")));
  expect(open().result.current.value).toEqual({ text: "vàng" });
});

test("an edit made just before leaving the screen is kept", () => {
  const first = open();
  act(() => first.result.current.set({ text: "bạc" }));
  first.unmount();
  expect(open().result.current.value).toEqual({ text: "bạc" });
});

test("a discarded draft does not come back when the screen closes", () => {
  const first = open();
  act(() => first.result.current.set({ text: "bạc" }));
  act(() => first.result.current.discard());
  first.unmount();
  expect(open().result.current.value).toEqual(INITIAL);
});
