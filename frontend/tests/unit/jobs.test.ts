import { describe, expect, it } from "vitest";

import { applyJobEvent, sortJobs } from "@/lib/api/jobs";
import type { Job } from "@/types/job";

const job = (id: string, state: Job["state"], created = 1): Job => ({
  id, engine: "classic", title: id, state, stage: "", stages: [], progress: null,
  created_at: created, started_at: null, finished_at: null, elapsed: null, problem: null,
  facts: {}, outputs: [], project_id: null, parent_id: null,
  can_cancel: false, can_retry: false, can_delete: false, has_log: false,
});

describe("job stream events", () => {
  it("replaces a snapshot", () => {
    const next = applyJobEvent([job("x", "done")], { type: "snapshot", data: { jobs: [job("a", "running")] } });
    expect(next.map((j) => j.id)).toEqual(["a"]);
  });

  it("updates a known job in place and adds an unknown one", () => {
    const start = [job("a", "queued", 1)];
    const updated = applyJobEvent(start, { type: "job", data: job("a", "running", 1) });
    expect(updated[0].state).toBe("running");
    const added = applyJobEvent(updated, { type: "job", data: job("b", "queued", 2) });
    expect(added.map((j) => j.id).sort()).toEqual(["a", "b"]);
  });

  it("removes by id", () => {
    const next = applyJobEvent([job("a", "done"), job("b", "done")], { type: "removed", data: { id: "a" } });
    expect(next.map((j) => j.id)).toEqual(["b"]);
  });

  it("does not mutate the previous list", () => {
    const start = [job("a", "queued")];
    applyJobEvent(start, { type: "job", data: job("a", "done") });
    expect(start[0].state).toBe("queued");
  });

  it("starts from nothing when the cache is empty", () => {
    expect(applyJobEvent(undefined, { type: "job", data: job("a", "running") })).toHaveLength(1);
  });
});

describe("sortJobs", () => {
  it("puts active jobs first, then newest first", () => {
    const sorted = sortJobs([job("old-done", "done", 1), job("new-done", "done", 9), job("run", "running", 2)]);
    expect(sorted.map((j) => j.id)).toEqual(["run", "new-done", "old-done"]);
  });
});
