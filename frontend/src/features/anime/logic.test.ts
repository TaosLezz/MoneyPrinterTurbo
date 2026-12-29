import { describe, expect, it } from "vitest";

import { briefProblem, errorText, hintOf, newKey, seedProblem, shotsProblem } from "./logic";

describe("anime rules", () => {
  it("asks for a brief and caps it at 1200 characters", () => {
    expect(briefProblem("   ")).toBe("Nhập kịch bản để viết ba cảnh.");
    expect(briefProblem("a".repeat(1201))).toBe("Kịch bản dài tối đa 1200 ký tự.");
    expect(briefProblem("Một cô gái đi qua biển mây.")).toBeNull();
  });

  it("names the first shot that is too short or too long", () => {
    expect(shotsProblem(["abcdefgh", "ngắn", "abcdefgh"])).toBe("Cảnh 2 cần ít nhất 8 ký tự.");
    expect(shotsProblem(["abcdefgh", "abcdefgh"])).toBe("Cảnh 3 cần ít nhất 8 ký tự.");
    expect(shotsProblem(["abcdefgh", "a".repeat(421), "abcdefgh"])).toBe("Cảnh 2 dài tối đa 420 ký tự.");
    expect(shotsProblem(["abcdefgh", "abcdefgh", "abcdefgh"])).toBeNull();
  });

  it("keeps the seed inside the engine range", () => {
    expect(seedProblem(74136)).toBeNull();
    expect(seedProblem(-1)).toBe("Seed từ 0 đến 99999999.");
    expect(seedProblem(1.5)).not.toBeNull();
  });

  it("makes keys the server accepts (8 to 80 characters)", () => {
    const key = newKey("anime");
    expect(key.length).toBeGreaterThanOrEqual(8);
    expect(key.length).toBeLessThanOrEqual(80);
    expect(newKey("anime")).not.toBe(key);
  });

  it("shows the server sentence and hint, never a stack trace", () => {
    const error = Object.assign(new Error("GPU đang bận."), { hint: "Chờ tác vụ hiện tại kết thúc." });
    expect(errorText(error)).toBe("GPU đang bận.");
    expect(hintOf(error)).toBe("Chờ tác vụ hiện tại kết thúc.");
    expect(errorText(null)).toBe("Chưa thực hiện được. Thử lại sau.");
  });
});
