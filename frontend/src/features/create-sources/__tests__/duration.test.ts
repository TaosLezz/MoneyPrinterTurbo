import { expect, it } from "vitest";
import { estimateNarration } from "../duration";

it("counts words, CJK characters and pauses at the selected speed", () => {
  const script = "Một hai ba bốn năm sáu bảy tám chín mười.";
  expect(estimateNarration(script, 1)).toEqual([3.4, 4.6]);
  expect(estimateNarration(script, 2)).toEqual([1.7, 2.3]);
  expect(estimateNarration("你好世界。こんにちは！", 1)).toEqual([2, 2.7]);
  expect(estimateNarration("   ", 1)).toBeNull();
  expect(estimateNarration("Xin", 0)).toEqual([1, 1]);
});
