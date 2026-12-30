import { describe, expect, it } from "vitest";
import { buildDisplayRows, tileAspect } from "../library-list";
import type { LibraryItem } from "../api";

function item(id: string, topic: string): LibraryItem {
  return { id, topic } as unknown as LibraryItem;
}

describe("buildDisplayRows", () => {
  it("without grouping chunks every columns items into one row", () => {
    const items = [item("a", ""), item("b", "x"), item("c", "y")];
    const { rows, rowOfIndex } = buildDisplayRows(items, 2, false, "Chưa có chủ đề");
    expect(rows.map((r) => r.kind)).toEqual(["items", "items"]);
    expect(rowOfIndex).toEqual([0, 0, 1]);
  });

  it("with grouping starts a heading per topic and never mixes topics in one row", () => {
    const items = [item("a", "Anime"), item("b", "Anime"), item("c", "Biển"), item("d", "")];
    const { rows, rowOfIndex } = buildDisplayRows(items, 2, true, "Chưa có chủ đề");
    expect(rows.map((r) => (r.kind === "header" ? `H:${r.label}` : `R:${r.start}-${r.end}`))).toEqual([
      "H:Anime",
      "R:0-2",
      "H:Biển",
      "R:2-3",
      "H:Chưa có chủ đề",
      "R:3-4",
    ]);
    expect(rowOfIndex).toEqual([1, 1, 3, 5]);
  });
});

describe("tileAspect", () => {
  const of = (...kinds: string[]) => tileAspect(kinds.map((kind) => ({ kind }) as unknown as LibraryItem));

  it("gives every tile one box, low only when the list holds nothing but sound", () => {
    expect(of("video", "image", "audio")).toBe(1);
    expect(of("audio", "audio")).toBe(3);
    expect(of()).toBe(1);
  });
});
