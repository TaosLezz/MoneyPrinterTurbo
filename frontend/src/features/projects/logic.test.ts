import { describe, expect, it } from "vitest";

import type { Job, MediaRef } from "@/types/job";
import { clampVersion, deleteSummary, primaryOutput, projectRatio, projectStateTone, stateFilterParam } from "./logic";

function file(name: string, overrides: Partial<MediaRef> = {}): MediaRef {
  return {
    url: `/u/${name}`,
    download: `/u/${name}?download=1`,
    kind: "video",
    name,
    mime: "video/mp4",
    size: 1536,
    poster: null,
    duration: null,
    width: 1080,
    height: 1920,
    ...overrides,
  };
}

function job(overrides: Partial<Job>): Pick<Job, "state" | "outputs"> {
  return { state: "done", outputs: [], ...overrides } as Pick<Job, "state" | "outputs">;
}

describe("primaryOutput", () => {
  it("prefers the first video over other files", () => {
    const doc = file("notes.txt", { kind: "text" });
    const video = file("film.mp4");
    expect(primaryOutput(job({ outputs: [doc, video] }))).toBe(video);
    expect(primaryOutput(job({ outputs: [doc] }))).toBe(doc);
    expect(primaryOutput(job({ outputs: [] }))).toBeNull();
  });
});

describe("projectStateTone", () => {
  it("shows no state for a finished project", () => {
    expect(projectStateTone({ state: "done" })).toBeNull();
  });
  it("shows the state that is not normal", () => {
    expect(projectStateTone({ state: "running" })).toBe("running");
    expect(projectStateTone({ state: "failed" })).toBe("failed");
    expect(projectStateTone({ state: "interrupted" })).toBe("failed");
  });
});

describe("projectRatio", () => {
  it("gives the ratio of the main file", () => {
    expect(projectRatio(job({ outputs: [file("a.mp4", { width: 1920, height: 1080 })] }))).toBe("16:9");
    expect(projectRatio(job({ outputs: [file("a.mp4", { width: null, height: null })] }))).toBeNull();
  });
});

describe("stateFilterParam", () => {
  it("maps the filter to the server value", () => {
    expect(stateFilterParam("all")).toBeUndefined();
    expect(stateFilterParam("done")).toBe("done");
    expect(stateFilterParam("failed")).toBe("failed");
  });
});

describe("deleteSummary", () => {
  it("lists each file with its size and totals them", () => {
    const summary = deleteSummary([file("a.mp4", { size: 1536 }), file("b.srt", { kind: "text", size: null })]);
    expect(summary.count).toBe(2);
    expect(summary.bytes).toBe(1536);
    expect(summary.lines).toEqual(["a.mp4 (1,5 KB)", "b.srt"]);
  });
});

describe("clampVersion", () => {
  it("keeps the index inside the list", () => {
    expect(clampVersion(5, 2)).toBe(1);
    expect(clampVersion(-1, 2)).toBe(0);
    expect(clampVersion(0, 0)).toBe(0);
  });
});
