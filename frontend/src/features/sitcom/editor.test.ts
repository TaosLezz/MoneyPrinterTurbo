import { describe, expect, it } from "vitest";

import {
  addLine,
  deleteLine,
  dialogueProblem,
  lineProblem,
  makeLine,
  moveLine,
  setRole,
  setText,
  toStoryPayload,
  type Line,
} from "./editor";

const sample = (): Line[] => [
  { id: "a", role: 0, text: "Con ơi, tiền sao mất giá vậy?" },
  { id: "b", role: 2, text: "Tại lạm phát đó bố, mọi thứ lên giá." },
];

describe("lineProblem mirrors vn.sitcom.validate_pairs", () => {
  it("accepts an ordinary Vietnamese line", () => {
    expect(lineProblem("Con ơi, tiền sao mất giá vậy?")).toBeNull();
  });
  it("refuses empty, one-word, too long and piped lines", () => {
    expect(lineProblem("   ")).toBe("empty");
    expect(lineProblem("Vâng.")).toBe("too_short");
    expect(lineProblem("a ".repeat(29).trim())).toBe("too_long");
    expect(lineProblem("Hôm nay | mai")).toBe("pipe");
    expect(lineProblem("x".repeat(166).replace(/x/g, "xy "))).toBe("too_long");
  });
  it("refuses investment advice phrasing", () => {
    expect(lineProblem("Con nên mua vàng ngay bây giờ nhé bố")).toBe("advice");
  });
});

describe("dialogueProblem", () => {
  it("passes a valid dialogue", () => {
    expect(dialogueProblem(sample())).toBeNull();
  });
  it("points at the exact line", () => {
    const lines = sample();
    lines[1] = { ...lines[1], text: "Vâng." };
    expect(dialogueProblem(lines)).toEqual({ reason: "line", index: 1, problem: "too_short" });
  });
  it("needs at least two lines", () => {
    expect(dialogueProblem(sample().slice(0, 1))).toEqual({ reason: "too_few" });
  });
  it("caps at 24 lines", () => {
    const many = Array.from({ length: 25 }, (_, i) => makeLine(0, `Câu số ${i} ở đây.`));
    expect(dialogueProblem(many)).toEqual({ reason: "too_many" });
  });
});

describe("editing operations", () => {
  it("adds after a given row, or at the end", () => {
    const lines = sample();
    expect(addLine(lines, 1, 0).map((l) => l.role)).toEqual([0, 1, 2]);
    expect(addLine(lines, 1, null)).toHaveLength(3);
  });
  it("deletes one row and keeps the others in order", () => {
    expect(deleteLine(sample(), 0).map((l) => l.id)).toEqual(["b"]);
  });
  it("moves a row up and down, and ignores moves past the edges", () => {
    const lines = sample();
    expect(moveLine(lines, 1, -1).map((l) => l.id)).toEqual(["b", "a"]);
    expect(moveLine(lines, 0, -1)).toBe(lines);
    expect(moveLine(lines, 1, 1)).toBe(lines);
  });
  it("changes a role or text without touching other rows", () => {
    const lines = sample();
    expect(setRole(lines, 0, 1)[0].role).toBe(1);
    expect(setText(lines, 1, "Mới")[1].text).toBe("Mới");
    expect(lines[1].text).toBe("Tại lạm phát đó bố, mọi thứ lên giá.");
  });
  it("sends the trimmed role/text pairs", () => {
    expect(toStoryPayload([{ ...sample()[0], text: "  Con ơi, tiền sao mất giá vậy?  " }])).toEqual([
      { role: 0, text: "Con ơi, tiền sao mất giá vậy?" },
    ]);
  });
});

import { parseDialogue } from "./editor";

describe("parseDialogue", () => {
  it("reads named speakers and keeps the last speaker for plain rows", () => {
    const lines = parseDialogue("Bố Bình: Con ơi, sao vàng lên giá?\nVinh: Tại nhu cầu tăng đó bố.\n\nMẹ Ly: Ừ, giữ vàng cũng tốn kém.\nVà còn gì nữa không ạ?");
    expect(lines.map((l) => l.role)).toEqual([0, 2, 1, 1]);
    expect(lines[3].text).toBe("Và còn gì nữa không ạ?");
  });
});
