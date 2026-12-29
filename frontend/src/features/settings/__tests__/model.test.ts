import { describe, expect, it } from "vitest";

import {
  EMPTY_DRAFT,
  buildPatch,
  clearDraftValue,
  dirtyCount,
  isDirty,
  isFieldVisible,
  matchesQuery,
  providerStatus,
  setDraftValue,
  sortProviders,
  toggleRemovedItem,
} from "../model";
import type { FieldOut, SettingsOut } from "../types";

const field = (over: Partial<FieldOut>): FieldOut =>
  ({ path: "app.x", label: "X", type: "text", default: null, options: [], help: "", required: false,
     min: null, max: null, costs: "none", sends: "none", group: "", runtime_only: false, ...over }) as FieldOut;

describe("draft", () => {
  it("starts clean and becomes dirty on one edit", () => {
    expect(isDirty(EMPTY_DRAFT)).toBe(false);
    const d = setDraftValue(EMPTY_DRAFT, "app.hide_config", true);
    expect(isDirty(d)).toBe(true);
  });

  it("sends only changed fields, never the untouched ones", () => {
    let d = setDraftValue(EMPTY_DRAFT, "app.hide_config", true);
    d = setDraftValue(d, "app.max_concurrent_tasks", 4);
    expect(buildPatch(d)).toEqual({ changes: { "app.hide_config": true, "app.max_concurrent_tasks": 4 }, clear: [], remove: {} });
  });

  it("an explicit clear is its own operation and removes a pending edit of that field", () => {
    let d = setDraftValue(EMPTY_DRAFT, "app.api_key", "sk-new");
    d = clearDraftValue(d, "app.api_key");
    expect(buildPatch(d)).toEqual({ changes: {}, clear: ["app.api_key"], remove: {} });
  });

  it("editing a field after clearing it cancels the clear", () => {
    let d = clearDraftValue(EMPTY_DRAFT, "app.api_key");
    d = setDraftValue(d, "app.api_key", "sk-again");
    expect(buildPatch(d)).toEqual({ changes: { "app.api_key": "sk-again" }, clear: [], remove: {} });
  });
});

describe("provider status", () => {
  const fields = [
    field({ path: "app.openai_api_key", type: "secret", required: true, group: "openai" }),
    field({ path: "app.ollama_base_url", type: "url", group: "ollama" }),
  ];
  const settings = (set: boolean): SettingsOut =>
    ({ revision: "r", advanced: [], pending: [], values: { "app.openai_api_key": { set, masked: set ? "sk-…abcd" : "" } } }) as unknown as SettingsOut;

  it("is in use when it is the active provider", () => {
    expect(providerStatus("openai", fields, settings(false), "openai")).toBe("active");
  });
  it("is configured when its required key is set, missing otherwise", () => {
    expect(providerStatus("openai", fields, settings(true), "")).toBe("configured");
    expect(providerStatus("openai", fields, settings(false), "")).toBe("missing");
  });
  it("needs no key when it has no required secret", () => {
    expect(providerStatus("ollama", fields, settings(false), "")).toBe("none");
  });
  it("orders in use, ready, none, then missing key", () => {
    const sorted = sortProviders([
      { label: "c", status: "missing" as const },
      { label: "b", status: "none" as const },
      { label: "a", status: "configured" as const },
      { label: "d", status: "active" as const },
    ]).map((p) => p.status);
    expect(sorted).toEqual(["active", "configured", "none", "missing"]);
  });
});

describe("search", () => {
  it("ignores accents and case", () => {
    expect(matchesQuery("Khóa API", "khoa")).toBe(true);
    expect(matchesQuery("Địa chỉ", "dia")).toBe(true);
    expect(matchesQuery("Pexels", "pixabay")).toBe(false);
  });
});

describe("removing one key and the publish options", () => {
  it("marks a key for removal, unmarks it, and sends the positions only on save", () => {
    let d = toggleRemovedItem(EMPTY_DRAFT, "app.pexels_api_keys", 1);
    expect(isDirty(d)).toBe(true);
    expect(dirtyCount(d)).toBe(1);
    d = toggleRemovedItem(d, "app.pexels_api_keys", 0);
    expect(buildPatch(d).remove).toEqual({ "app.pexels_api_keys": [0, 1] });
    d = toggleRemovedItem(d, "app.pexels_api_keys", 1);
    d = toggleRemovedItem(d, "app.pexels_api_keys", 0);
    expect(isDirty(d)).toBe(false);
    expect(buildPatch(d)).toEqual({ changes: {}, clear: [], remove: {} });
  });

  it("keeps the removal when another field is edited", () => {
    let d = toggleRemovedItem(EMPTY_DRAFT, "app.pexels_api_keys", 0);
    d = setDraftValue(d, "app.max_concurrent_tasks", 2);
    expect(buildPatch(d).remove).toEqual({ "app.pexels_api_keys": [0] });
    expect(buildPatch(d).changes).toEqual({ "app.max_concurrent_tasks": 2 });
  });

  it("shows the YouTube options only when YouTube is chosen", () => {
    expect(isFieldVisible("app.upload_post_youtube_made_for_kids", ["tiktok"])).toBe(false);
    expect(isFieldVisible("app.upload_post_youtube_made_for_kids", ["tiktok", "youtube"])).toBe(true);
    expect(isFieldVisible("app.upload_post_youtube_privacy_status", undefined)).toBe(false);
    expect(isFieldVisible("app.upload_post_username", [])).toBe(true);
  });
});
