import { describe, expect, it } from "vitest";

import {
  assertNoSecrets,
  readDraft,
  SecretFieldError,
  stripSecrets,
  writeDraft,
  type DraftStorage,
} from "@/lib/drafts";

function memory(): DraftStorage & { map: Map<string, string> } {
  const map = new Map<string, string>();
  return {
    map,
    getItem: (k) => map.get(k) ?? null,
    setItem: (k, v) => void map.set(k, v),
    removeItem: (k) => void map.delete(k),
  };
}

const isScript = (value: unknown): value is { title: string } =>
  typeof value === "object" && value !== null && typeof (value as { title?: unknown }).title === "string";

describe("drafts", () => {
  it("round-trips a versioned draft", () => {
    const store = memory();
    writeDraft(store, "k", 1, { title: "Biển" }, 1000);
    expect(readDraft(store, "k", 1, isScript)).toEqual({ data: { title: "Biển" }, savedAt: 1000 });
  });

  it("ignores a draft from another version", () => {
    const store = memory();
    writeDraft(store, "k", 1, { title: "Biển" });
    expect(readDraft(store, "k", 2, isScript)).toBeNull();
  });

  it("ignores broken JSON and data that fails validation", () => {
    const store = memory();
    store.setItem("k", "{not json");
    expect(readDraft(store, "k", 1, isScript)).toBeNull();
    store.setItem("k", JSON.stringify({ v: 1, savedAt: 1, data: { title: 3 } }));
    expect(readDraft(store, "k", 1, isScript)).toBeNull();
  });

  it("refuses to save a secret-looking field", () => {
    const store = memory();
    expect(() => writeDraft(store, "k", 1, { title: "x", apiKey: "abc" })).toThrow(SecretFieldError);
    expect(() => writeDraft(store, "k", 1, { nested: { authToken: "t" } })).toThrow(SecretFieldError);
    expect(store.map.size).toBe(0);
  });

  it("strips secret-looking fields that were stored by hand", () => {
    const store = memory();
    store.setItem("k", JSON.stringify({ v: 1, savedAt: 1, data: { title: "x", password: "p", nested: { secret: "s", ok: 1 } } }));
    const loaded = readDraft(store, "k", 1, (v): v is { title: string } => typeof v === "object" && v !== null);
    expect(loaded?.data).toEqual({ title: "x", nested: { ok: 1 } });
  });

  it("does not flag ordinary names", () => {
    expect(() => assertNoSecrets({ keyword: "a", tokenCount: 3 })).toThrow();
    expect(() => assertNoSecrets({ keyword: "a", title: "b" })).not.toThrow();
    expect(stripSecrets({ monkey: 1 })).toEqual({ monkey: 1 });
  });
});
