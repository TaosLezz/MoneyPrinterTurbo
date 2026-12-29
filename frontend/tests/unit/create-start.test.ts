import { describe, expect, it } from "vitest";

import { DEFAULT_INPUT, clampTopic, showCounter, startKeyFor, type CreateInput } from "@/features/create/state";
import { listJobsPath } from "@/lib/api/jobs";

const input = (patch: Partial<CreateInput> = {}): CreateInput => ({ ...DEFAULT_INPUT, topic: "Biển", ...patch });

describe("start keys", () => {
  it("reuses the key for the same request (double click, reload, retry)", () => {
    let calls = 0;
    const make = () => `k${++calls}`;
    const first = startKeyFor(undefined, input(), make);
    const again = startKeyFor(first, input(), make);
    expect(again.key).toBe(first.key);
    expect(calls).toBe(1);
  });

  it("renews the key when the request changed", () => {
    const first = startKeyFor(undefined, input(), () => "a");
    const changed = startKeyFor(first, input({ seconds: 45 }), () => "b");
    expect(changed.key).toBe("b");
  });

  it("ignores whitespace around the topic", () => {
    const first = startKeyFor(undefined, input({ topic: "Biển" }), () => "a");
    expect(startKeyFor(first, input({ topic: "  Biển  " }), () => "b").key).toBe("a");
  });
});

describe("counter and topic limit", () => {
  it("shows the counter only from 80 % of the limit", () => {
    expect(showCounter(100, 300)).toBe(false);
    expect(showCounter(239, 300)).toBe(false);
    expect(showCounter(240, 300)).toBe(true);
  });

  it("cuts pasted text to the limit", () => {
    expect(clampTopic("x".repeat(400), 300)).toHaveLength(300);
    expect(clampTopic("ngắn")).toBe("ngắn");
  });
});

describe("jobs filter", () => {
  it("never sends a group name the backend does not know", () => {
    expect(listJobsPath({ state: "active" })).toBe("/api/v1/studio/jobs?limit=200");
    expect(listJobsPath({ state: "finished" })).toBe("/api/v1/studio/jobs?limit=200");
    expect(listJobsPath({})).toBe("/api/v1/studio/jobs?limit=200");
    expect(listJobsPath({ parentId: "batch:p1" })).toBe("/api/v1/studio/jobs?limit=200&parent=batch%3Ap1");
  });
});
