import { describe, expect, it } from "vitest";

import { batchEngineOf, batchPrefillHref, prefillFromParams } from "../prefill";

describe("home → batch prefill", () => {
  it("maps the home styles to batch engines", () => {
    expect(batchEngineOf("local")).toBe("local");
    expect(batchEngineOf("sitcom")).toBe("sitcom");
    expect(batchEngineOf("stock")).toBe("classic");
    expect(batchEngineOf("creative")).toBe("creative");
    expect(batchEngineOf("review")).toBeUndefined();
  });

  it("builds the link with topic, count, length, ratio, style and engine", () => {
    const href = batchPrefillHref({ topic: "Tại sao vàng tăng giá?", count: 3, seconds: 30, ratio: "9:16", engine: "local" });
    const params = new URL(href, "http://x").searchParams;
    expect(new URL(href, "http://x").pathname).toBe("/create/batch");
    expect(params.get("topic")).toBe("Tại sao vàng tăng giá?");
    expect(params.get("count")).toBe("3");
    expect(params.get("seconds")).toBe("30");
    expect(params.get("ratio")).toBe("9:16");
    expect(params.get("engine")).toBe("local");
  });

  it("reads the link back and drops anything it does not know", () => {
    const back = prefillFromParams({ topic: "Vàng", count: "12", seconds: "45", ratio: "4:3", engine: "review", style: "x" });
    expect(back).toEqual({ topic: "Vàng", count: 10, seconds: 45, ratio: undefined, style: "x", engine: undefined });
    expect(prefillFromParams({ count: "abc" }).count).toBeUndefined();
  });
});
