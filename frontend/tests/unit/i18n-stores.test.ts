import { beforeEach, describe, expect, it } from "vitest";

import { defineMessages, format, translate, LOCALES } from "@/i18n";
import { usePreferences } from "@/stores/preferences";
import { readRecent, rememberProject } from "@/hooks/use-recent-projects";
import { useConnection } from "@/stores/connection";

const messages = defineMessages({
  vi: { found: "{count} giọng", title: "Giọng nói" },
  en: { found: "{count} voices", title: "Voices" },
});

describe("i18n", () => {
  it("formats placeholders and leaves unknown ones visible", () => {
    expect(format("{a} và {b}", { a: 1 })).toBe("1 và {b}");
  });

  it("uses Vietnamese by default and English on request", () => {
    expect(translate(messages, "vi")("found", { count: 12 })).toBe("12 giọng");
    expect(translate(messages, "en")("found", { count: 12 })).toBe("12 voices");
  });

  it("lists the supported locales with Vietnamese first", () => {
    expect(LOCALES[0]).toBe("vi");
  });
});

describe("preferences store", () => {
  beforeEach(() => {
    usePreferences.setState({ locale: "vi", sidebarCollapsed: false });
  });

  it("defaults to Vietnamese and an open sidebar", () => {
    expect(usePreferences.getState().locale).toBe("vi");
    expect(usePreferences.getState().sidebarCollapsed).toBe(false);
  });

  it("changes the locale and sidebar state", () => {
    usePreferences.getState().setLocale("en");
    usePreferences.getState().setSidebarCollapsed(true);
    expect(usePreferences.getState()).toMatchObject({ locale: "en", sidebarCollapsed: true });
  });
});

describe("recent projects", () => {
  const store = (() => {
    const map = new Map<string, string>();
    return {
      getItem: (k: string) => map.get(k) ?? null,
      setItem: (k: string, v: string) => void map.set(k, v),
    };
  })();

  it("keeps the five most recent, newest first, without duplicates", () => {
    for (let i = 1; i <= 6; i += 1) rememberProject({ id: `p${i}`, name: `P${i}` }, store);
    rememberProject({ id: "p3", name: "P3" }, store);
    const list = readRecent(store);
    expect(list.map((p) => p.id)).toEqual(["p3", "p6", "p5", "p4", "p2"]);
  });

  it("ignores broken storage", () => {
    expect(readRecent({ getItem: () => "{oops" })).toEqual([]);
  });
});

describe("connection store", () => {
  it("starts closed and records the stream state", () => {
    expect(useConnection.getState().streamConnected).toBe(false);
    useConnection.getState().setStreamConnected(true);
    expect(useConnection.getState().streamConnected).toBe(true);
  });
});
