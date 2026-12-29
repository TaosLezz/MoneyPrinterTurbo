import { describe, expect, it } from "vitest";

import {
  DEFAULT_FORM,
  buildRequestBody,
  callsText,
  clampCount,
  clampSeconds,
  isActiveState,
  missingPrices,
  requestStateLabel,
  validateForm,
} from "./logic";

describe("clampCount / clampSeconds", () => {
  it("keeps the count between 1 and 50", () => {
    expect(clampCount(0)).toBe(1);
    expect(clampCount(51)).toBe(50);
    expect(clampCount(3.4)).toBe(3);
    expect(clampCount(Number.NaN)).toBe(1);
  });

  it("snaps seconds to the 5 second grid within 15 to 90", () => {
    expect(clampSeconds(12)).toBe(15);
    expect(clampSeconds(33)).toBe(35);
    expect(clampSeconds(120)).toBe(90);
  });
});

describe("validateForm", () => {
  it("asks for a topic first", () => {
    expect(validateForm({ ...DEFAULT_FORM, topic: "   " }, [], false).topic).toContain("Nhập chủ đề");
  });

  it("passes a plain free form", () => {
    expect(validateForm({ ...DEFAULT_FORM, topic: "Tại sao vàng tăng giá?" }, [], false)).toEqual({});
  });

  it("asks for prices when a spending limit is set and a paid writer is ready", () => {
    const form = { ...DEFAULT_FORM, topic: "x", budgetUsd: 2 };
    expect(validateForm(form, ["gpt-x"], true).prices).toBeDefined();
    const priced = { ...form, prices: { "gpt-x": { read: 1, write: 2 } } };
    expect(validateForm(priced, ["gpt-x"], true)).toEqual({});
  });
});

describe("buildRequestBody", () => {
  it("sends prices and consent only for the paid writers that are ready", () => {
    const form = {
      ...DEFAULT_FORM,
      topic: "  Vàng  ",
      prices: { "gpt-x": { read: 1, write: 2 }, other: { read: 9, write: 9 } },
    };
    const body = buildRequestBody(form, ["gpt-x"], true);
    expect(body.topic).toBe("Vàng");
    expect(body.prices).toEqual({ "gpt-x": { read: 1, write: 2 } });
    expect(body.consent).toBe(true);
    expect(body.aspect_ratio).toBe("9:16");
  });

  it("never sends consent when nothing is paid", () => {
    expect(buildRequestBody({ ...DEFAULT_FORM, topic: "x" }, [], true).consent).toBe(false);
  });
});

describe("helpers", () => {
  it("lists paid writers without a price", () => {
    expect(missingPrices({ ...DEFAULT_FORM, prices: { a: { read: 0, write: 0 } } }, ["a", "b"])).toEqual(["b"]);
  });

  it("writes the calls estimate in plain words", () => {
    expect(callsText(2, 2)).toBe("2 lần gọi nguồn viết");
    expect(callsText(2, 5)).toBe("2–5 lần gọi nguồn viết");
  });

  it("labels states and tells active ones apart", () => {
    expect(requestStateLabel("running")).toBe("Đang viết");
    expect(isActiveState("queued")).toBe(true);
    expect(isActiveState("done")).toBe(false);
  });
});

import {
  buildBlocker,
  changedShots,
  groupProblems,
  isGlbFile,
  parseTab,
  percentOf,
  projectIdOfFilm,
  stemOf,
  validateShot,
} from "./logic";

describe("tabs", () => {
  it("falls back to the topic tab", () => {
    expect(parseTab("scenes")).toBe("scenes");
    expect(parseTab("nope")).toBe("topic");
    expect(parseTab(null)).toBe("topic");
  });
});

describe("storyboard edits", () => {
  const before = [
    { id: "s1", narration: "Một", duration: 4 },
    { id: "s2", narration: "Hai", duration: 3 },
  ];

  it("sends only the shots and fields that changed", () => {
    const after = [
      { id: "s1", narration: "Một mới", duration: 4 },
      { id: "s2", narration: "Hai", duration: 3 },
    ];
    expect(changedShots(before, after)).toEqual([{ id: "s1", narration: "Một mới" }]);
  });

  it("refuses an empty duration and a long narration before the request", () => {
    expect(validateShot({ id: "s1", narration: "", duration: 0 })).toContain("Độ dài");
    expect(validateShot({ id: "s1", narration: "x".repeat(601), duration: 2 })).toContain("Lời đọc");
    expect(validateShot({ id: "s1", narration: "ok", duration: 2 })).toBeNull();
  });

  it("groups engine checks by scene and keeps the rest under no scene", () => {
    const groups = groupProblems(["s2: Thiếu mô hình", "Âm thanh quá to", "s1: Kit không đúng"], ["s1", "s2"]);
    expect(groups).toEqual([
      { scene: "s1", items: ["Kit không đúng"] },
      { scene: "s2", items: ["Thiếu mô hình"] },
      { scene: null, items: ["Âm thanh quá to"] },
    ]);
  });

  it("says why a build is not allowed", () => {
    expect(buildBlocker({ problems: 0, dirty: false, building: false })).toBeNull();
    expect(buildBlocker({ problems: 2, dirty: false, building: false })).toContain("lỗi kiểm tra");
    expect(buildBlocker({ problems: 0, dirty: true, building: false })).toContain("Lưu");
  });
});

describe("builds and models", () => {
  it("reports only engine percentages", () => {
    expect(percentOf(0.426)).toBe(43);
    expect(percentOf(null)).toBeNull();
  });

  it("uses the project id of a film", () => {
    expect(projectIdOfFilm("t1")).toBe("creative:t1");
  });

  it("handles file names of models", () => {
    expect(stemOf("dino.glb")).toBe("dino");
    expect(isGlbFile("DINO.GLB")).toBe(true);
    expect(isGlbFile("dino.fbx")).toBe(false);
  });
});
