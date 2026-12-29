import { describe, expect, it } from "vitest";
import {
  activeChips,
  countActiveFilters,
  EMPTY_FILTERS,
  lengthPresetOf,
  parseLibraryParams,
  removeChip,
  toLibraryParams,
  type LibraryUrlState,
} from "../url-state";

const base: LibraryUrlState = { filters: EMPTY_FILTERS, sort: "date_desc", view: "grid", item: null };

function roundTrip(state: LibraryUrlState): LibraryUrlState {
  return parseLibraryParams(toLibraryParams(state));
}

describe("library URL state", () => {
  it("writes nothing for the default state, so a clean library has a clean address", () => {
    expect(toLibraryParams(base).toString()).toBe("");
  });

  it("round-trips every filter, sort, view and the open item", () => {
    const state: LibraryUrlState = {
      filters: {
        q: "biển đảo",
        kind: "clip",
        tags: ["180p", "ngang"],
        tagMode: "any",
        topic: "Biển",
        voice: "Nữ miền Nam",
        source: "Lượt xuất mới",
        style: "phim",
        state: "pending",
        orientation: "portrait",
        durationMin: 5,
        durationMax: 15,
        dateFrom: "2026-12-01",
        dateTo: "2026-12-30",
      },
      sort: "duration_desc",
      view: "list",
      item: "abc123",
    };
    expect(roundTrip(state)).toEqual(state);
  });

  it("falls back to defaults for unknown or broken values instead of failing", () => {
    const parsed = parseLibraryParams(
      new URLSearchParams("state=nope&orientation=diagonal&sort=random&view=table&from=2026-13&dmin=abc&tag=&tag=x&tag=x"),
    );
    expect(parsed.filters.state).toBeNull();
    expect(parsed.filters.orientation).toBeNull();
    expect(parsed.sort).toBe("date_desc");
    expect(parsed.view).toBe("grid");
    expect(parsed.filters.dateFrom).toBeNull();
    expect(parsed.filters.durationMin).toBeNull();
    expect(parsed.filters.tags).toEqual(["x"]);
  });

  it("drops a reversed duration or date range rather than sending a broken query", () => {
    const parsed = parseLibraryParams(new URLSearchParams("dmin=20&dmax=5&from=2026-12-30&to=2026-12-01"));
    expect(parsed.filters.durationMin).toBeNull();
    expect(parsed.filters.durationMax).toBeNull();
    expect(parsed.filters.dateFrom).toBeNull();
    expect(parsed.filters.dateTo).toBeNull();
  });

  it("caps tags at twenty and keeps the match mode only when it matters", () => {
    const many = Array.from({ length: 25 }, (_, i) => `t${i}`);
    const params = new URLSearchParams(many.map((t) => ["tag", t] as [string, string]));
    expect(parseLibraryParams(params).filters.tags).toHaveLength(20);
    const oneTag = toLibraryParams({ ...base, filters: { ...EMPTY_FILTERS, tags: ["a"], tagMode: "any" } });
    expect(oneTag.has("mode")).toBe(false);
  });

  it("counts and lists one chip per active filter, a tag on its own", () => {
    const f = { ...EMPTY_FILTERS, q: "mèo", tags: ["a", "b"], topic: "Biển", durationMin: 5, durationMax: 15 };
    expect(countActiveFilters(f)).toBe(5);
    const chips = activeChips(f);
    expect(chips.filter((c) => c.key === "tag")).toHaveLength(2);
    expect(chips.map((c) => c.key)).toContain("durationMin");
  });

  it("removes one tag without touching the others, and a range as a whole", () => {
    const f = { ...EMPTY_FILTERS, tags: ["a", "b"], durationMin: 5, durationMax: 15, dateFrom: "2026-12-01", dateTo: "2026-12-02" };
    const chips = activeChips(f);
    const tagA = chips.find((c) => c.key === "tag" && c.value === "a")!;
    expect(removeChip(f, tagA).tags).toEqual(["b"]);
    const duration = chips.find((c) => c.key === "durationMin")!;
    const withoutDuration = removeChip(f, duration);
    expect(withoutDuration.durationMin).toBeNull();
    expect(withoutDuration.durationMax).toBeNull();
    const dates = chips.find((c) => c.key === "dateFrom")!;
    expect(removeChip(f, dates).dateTo).toBeNull();
  });

  it("maps the length presets to seconds and back", () => {
    expect(lengthPresetOf(null, 5)).toBe("short");
    expect(lengthPresetOf(15, 60)).toBe("long");
    expect(lengthPresetOf(7, 9)).toBe("any");
  });
});
