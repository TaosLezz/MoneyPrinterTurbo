import { describe, expect, it } from "vitest";

import { ITEM_KEY, STATE_KEY, messages } from "../messages";

// Every state the backend can send must have a sentence in both languages; never a raw word on screen.
const BACKEND_BATCH_STATES = ["writing", "ready", "running", "done", "partial", "failed", "cancelled", "interrupted"];
const BACKEND_ITEM_STATES = ["queued", "starting", "running", "done", "failed", "cancelled"];

describe("batch messages", () => {
  it("maps every batch state to a message in vi and en", () => {
    for (const state of BACKEND_BATCH_STATES) {
      const key = STATE_KEY[state];
      expect(key, state).toBeDefined();
      expect(messages.vi[key], state).toBeTruthy();
      expect(messages.en[key], state).toBeTruthy();
    }
  });

  it("maps every video state to a message in vi and en", () => {
    for (const state of BACKEND_ITEM_STATES) {
      const key = ITEM_KEY[state];
      expect(key, state).toBeDefined();
      expect(messages.vi[key], state).toBeTruthy();
      expect(messages.en[key], state).toBeTruthy();
    }
  });

  it("uses no English word or internal id in the Vietnamese text", () => {
    const vi = Object.values(messages.vi).filter((v): v is string => typeof v === "string");
    for (const text of vi) {
      expect(text).not.toMatch(/\b(queued|running|failed|cancelled|pending|null|undefined)\b/);
      expect(text).not.toMatch(/—/);
    }
  });
});
