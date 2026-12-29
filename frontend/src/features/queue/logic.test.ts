import { describe, expect, it } from "vitest";

import type { Job } from "@/types/job";
import {
  endedAt,
  elapsedWords,
  filterLogText,
  restoreHref,
  engineLabel,
  jobActions,
  measuredPercent,
  parseLastVisit,
  splitQueue,
  waitingPlace,
} from "./logic";

function job(overrides: Partial<Job> & { id: string }): Job {
  return {
    engine: "classic",
    title: overrides.id,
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

const NOW = 1_800_000_000;

describe("engineLabel", () => {
  it("uses plain names and hides unknown ids", () => {
    expect(engineLabel("anime")).toBe("Hoạt hình");
    expect(engineLabel("some-internal-id")).toBe("Việc khác");
  });
});

describe("splitQueue", () => {
  const jobs = [
    job({ id: "r1", state: "running", started_at: NOW - 100 }),
    job({ id: "r2", state: "running", started_at: NOW - 10 }),
    job({ id: "q1", state: "queued", created_at: NOW - 50 }),
    job({ id: "q2", state: "queued", created_at: NOW - 90 }),
    job({ id: "old", state: "done", finished_at: NOW - 3 * 3600 }),
    job({ id: "fresh-failed", state: "failed", finished_at: NOW - 60 }),
    job({ id: "cancelled", state: "cancelled", finished_at: NOW - 120 }),
  ];

  it("shows running newest start first and waiting in start order", () => {
    const sections = splitQueue(jobs, null, NOW);
    expect(sections.running.map((j) => j.id)).toEqual(["r2", "r1"]);
    expect(sections.waiting.map((j) => j.id)).toEqual(["q2", "q1"]);
  });

  it("limits ended jobs to the last 24 hours when there was no visit", () => {
    const sections = splitQueue(jobs, null, NOW);
    expect(sections.ended.map((j) => j.id)).toEqual(["fresh-failed", "cancelled", "old"]);
  });

  it("limits ended jobs to those since the last visit", () => {
    const sections = splitQueue(jobs, NOW - 100, NOW);
    expect(sections.ended.map((j) => j.id)).toEqual(["fresh-failed"]);
  });

  it("uses creation time when a finished job has no end time", () => {
    expect(endedAt(job({ id: "x", created_at: 5 }))).toBe(5);
  });
});

describe("waitingPlace", () => {
  it("gives the place in the waiting order", () => {
    const jobs = [
      job({ id: "q1", state: "queued", created_at: 20 }),
      job({ id: "q2", state: "queued", created_at: 10 }),
    ];
    expect(waitingPlace(jobs, jobs[1])).toBe(1);
    expect(waitingPlace(jobs, jobs[0])).toBe(2);
    expect(waitingPlace(jobs, job({ id: "done", state: "done" }))).toBeNull();
  });
});

describe("measuredPercent", () => {
  it("returns null when the engine did not measure", () => {
    expect(measuredPercent(null)).toBeNull();
    expect(measuredPercent(undefined)).toBeNull();
    expect(measuredPercent(Number.NaN)).toBeNull();
  });
  it("rounds and clamps measured values", () => {
    expect(measuredPercent(0.456)).toBe(46);
    expect(measuredPercent(1.4)).toBe(100);
    expect(measuredPercent(-1)).toBe(0);
  });
});

describe("jobActions", () => {
  it("offers cancel only for an active cancellable job", () => {
    expect(jobActions(job({ id: "a", state: "running", can_cancel: true })).cancel).toBe(true);
    expect(jobActions(job({ id: "a", state: "done", can_cancel: true })).cancel).toBe(false);
  });
  it("offers retry for finished failures and not for done jobs", () => {
    expect(jobActions(job({ id: "a", state: "failed", can_retry: true })).retry).toBe(true);
    expect(jobActions(job({ id: "a", state: "done", can_retry: true })).retry).toBe(false);
  });
});

describe("parseLastVisit", () => {
  it("reads only positive numbers", () => {
    expect(parseLastVisit(null)).toBeNull();
    expect(parseLastVisit("abc")).toBeNull();
    expect(parseLastVisit("0")).toBeNull();
    expect(parseLastVisit("1798484747")).toBe(1798484747);
  });
});

describe("restoreHref", () => {
  it("links a classic run to the Create screen with its task id", () => {
    expect(restoreHref({ id: "classic:abc12345", engine: "classic" })).toBe("/create/sources?restore=abc12345");
  });
  it("has no link for other engines or a bare id", () => {
    expect(restoreHref({ id: "anime:20261230-001606", engine: "anime" })).toBeNull();
    expect(restoreHref({ id: "classic:", engine: "classic" })).toBeNull();
  });
});

describe("filterLogText", () => {
  const log = "starting\nERROR: model failed\nall good\nCảnh báo: thiếu font\n";
  it("keeps every line when the filter is off", () => {
    expect(filterLogText(log, false)).toBe(log);
  });
  it("keeps only lines that name a problem", () => {
    expect(filterLogText(log, true)).toBe("ERROR: model failed\nCảnh báo: thiếu font");
  });
});

describe("elapsedWords", () => {
  it("says the time in words", () => {
    expect(elapsedWords(45)).toBe("45 giây");
    expect(elapsedWords(180)).toBe("3 phút");
    expect(elapsedWords(3720)).toBe("1 giờ 2 phút");
    expect(elapsedWords(7200)).toBe("2 giờ");
    expect(elapsedWords(null)).toBeNull();
  });
});
