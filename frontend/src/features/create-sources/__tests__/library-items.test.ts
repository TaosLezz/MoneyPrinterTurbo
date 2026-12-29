import { describe, expect, it } from "vitest";

import { MAX_LIBRARY_ITEMS, parseItemIds } from "../library-items";

describe("parseItemIds", () => {
  it("reads comma-separated ids, drops empty and malformed ones, keeps each id once", () => {
    expect(parseItemIds("abc,def, abc ,,bad$id")).toEqual(["abc", "def"]);
    expect(parseItemIds(null)).toEqual([]);
  });

  it("caps the list", () => {
    const many = Array.from({ length: MAX_LIBRARY_ITEMS + 5 }, (_, i) => `id${i}`).join(",");
    expect(parseItemIds(many)).toHaveLength(MAX_LIBRARY_ITEMS);
  });
});
