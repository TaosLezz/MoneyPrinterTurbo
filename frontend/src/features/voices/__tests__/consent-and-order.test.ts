import { describe, expect, it } from "vitest";
import { confirmProvider, isConfirmed, isConsentError } from "../consent";
import { pickerOrder } from "../voice-picker";
import { settingsHref } from "../settings-link";
import { ApiError } from "@/lib/api/errors";
import type { VoiceOut } from "../api";

function voice(id: string, extra: Partial<VoiceOut> = {}): VoiceOut {
  return { id, name: id, provider: "edge", engine: "edge", kind: "tts", source: "api", state: "ready", style: [], adjustable: [], favourite: false, recent: false, ...extra } as VoiceOut;
}

describe("consent memory", () => {
  it("remembers a confirmation per provider only for this session", () => {
    expect(isConfirmed("test-provider-a")).toBe(false);
    confirmProvider("test-provider-a");
    expect(isConfirmed("test-provider-a")).toBe(true);
    expect(isConfirmed("test-provider-b")).toBe(false);
  });

  it("recognises the server's consent_required answer only", () => {
    expect(isConsentError(new ApiError(402, "consent_required", "x"))).toBe(true);
    expect(isConsentError(new ApiError(500, "server_error", "x"))).toBe(false);
    expect(isConsentError(new Error("x"))).toBe(false);
  });
});

describe("settings links", () => {
  it("maps the server's tts section to the voice section", () => {
    expect(settingsHref("/settings/tts?provider=siliconflow")).toBe("/settings/voice?provider=siliconflow");
    expect(settingsHref("/settings/llm?provider=x")).toBe("/settings/llm?provider=x");
    expect(settingsHref(null)).toBeNull();
  });
});

describe("picker order", () => {
  it("puts favourites first, then recent, then the rest, keeping each group's order", () => {
    const order = pickerOrder([
      voice("a"),
      voice("b", { recent: true }),
      voice("c", { favourite: true }),
      voice("d"),
      voice("e", { favourite: true, recent: true }),
    ]).map((v) => v.id);
    expect(order).toEqual(["c", "e", "b", "a", "d"]);
  });
});
