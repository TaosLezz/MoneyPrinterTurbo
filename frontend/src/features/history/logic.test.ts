import { describe, expect, it } from "vitest";

import type { Job } from "@/types/job";
import { dayKey, filterHistory, groupByDay, historyJobs, pageOf, resultOf, sortHistory } from "./logic";

function job(id: string, overrides: Partial<Job> = {}): Job {
  return {
    id,
    engine: "classic",
    title: id,
    state: "done",
    stage: "",
    stages: [],
    progress: null,
    created_at: null,
    started_at: null,
    finished_at: null,
    elapsed: null,
    problem: null,
    facts: {},
    outputs: [],
    project_id: null,
    parent_id: null,
    can_cancel: false,
    can_retry: false,
    can_delete: false,
    has_log: false,
    ...overrides,
  };
}

const UTC = { timeZone: "UTC" };

describe("resultOf", () => {
  it("maps states to the three result groups", () => {
    expect(resultOf({ state: "done" })).toBe("done");
    expect(resultOf({ state: "failed" })).toBe("failed");
    expect(resultOf({ state: "interrupted" })).toBe("failed");
    expect(resultOf({ state: "cancelled" })).toBe("cancelled");
    expect(resultOf({ state: "running" })).toBeNull();
  });
});

describe("historyJobs and sortHistory", () => {
  it("keeps only ended runs and sorts newest end first", () => {
    const jobs = [
      job("active", { state: "running" }),
      job("early", { finished_at: 100 }),
      job("late", { finished_at: 300 }),
      job("no-end", { created_at: 200 }),
    ];
    expect(historyJobs(jobs).map((j) => j.id)).toEqual(["early", "late", "no-end"]);
    expect(sortHistory(historyJobs(jobs)).map((j) => j.id)).toEqual(["late", "no-end", "early"]);
  });
});

describe("filterHistory", () => {
  const jobs = [
    job("Biển Đông", { engine: "anime", state: "done" }),
    job("Phố cổ", { engine: "classic", state: "failed", problem: { code: "x", message: "Thiếu giọng nói", hint: "" } }),
    job("Trăng", { engine: "classic", state: "cancelled" }),
  ];

  it("filters by engine and result", () => {
    expect(filterHistory(jobs, { engine: "classic", result: "all", search: "" }).map((j) => j.id)).toEqual(["Phố cổ", "Trăng"]);
    expect(filterHistory(jobs, { engine: null, result: "failed", search: "" }).map((j) => j.id)).toEqual(["Phố cổ"]);
  });

  it("searches without diacritics and includes the failure message", () => {
    expect(filterHistory(jobs, { engine: null, result: "all", search: "bien dong" }).map((j) => j.id)).toEqual(["Biển Đông"]);
    expect(filterHistory(jobs, { engine: null, result: "all", search: "giong noi" }).map((j) => j.id)).toEqual(["Phố cổ"]);
  });
});

describe("groupByDay", () => {
  it("groups consecutive jobs by their local day, keeping the order", () => {
    const day = 86400;
    const base = Date.UTC(2026, 11, 29, 12) / 1000;
    const jobs = [
      job("a", { finished_at: base + 3600 }),
      job("b", { finished_at: base }),
      job("c", { finished_at: base - day }),
    ];
    const groups = groupByDay(jobs, UTC);
    expect(groups.map((g) => g.key)).toEqual(["2026-12-29", "2026-12-28"]);
    expect(groups[0].jobs.map((j) => j.id)).toEqual(["a", "b"]);
  });

  it("puts jobs with no time in their own group", () => {
    expect(groupByDay([job("x")], UTC)[0].key).toBe("unknown");
  });

  it("formats the day as YYYY-MM-DD", () => {
    expect(dayKey(Date.UTC(2026, 0, 2) / 1000, UTC)).toBe("2026-01-02");
  });
});

describe("pageOf", () => {
  it("slices and clamps the page", () => {
    const items = Array.from({ length: 65 }, (_, i) => i);
    expect(pageOf(items, 1, 30)).toEqual({ items: items.slice(0, 30), pageCount: 3, page: 1 });
    expect(pageOf(items, 9, 30).page).toBe(3);
    expect(pageOf([], 1, 30)).toEqual({ items: [], pageCount: 1, page: 1 });
  });
});
