import { describe, expect, it } from "vitest";

import {
  DEFAULT_PARAMS,
  buildParams,
  consentFlags,
  isParams,
  keepConsents,
  mergeDraft,
  missingByStep,
  sourcesByGroup,
  stepOfProblem,
  summaryLines,
  type CatalogueOut,
  type ProblemOut,
  type SourceOut,
} from "../state";

const problem = (field: string, message = "x"): ProblemOut => ({ field, message, link: "" });

describe("buildParams", () => {
  it("sends uploaded clips as materials, in their order", () => {
    const body = buildParams({ ...DEFAULT_PARAMS, video_source: "local", video_materials: ["b", "a"] });
    expect(body.video_materials).toEqual([{ provider: "upload", url: "b" }, { provider: "upload", url: "a" }]);
  });

  it("leaves out empty strings and unset uploads so the server defaults apply", () => {
    const body = buildParams({ ...DEFAULT_PARAMS, video_script: "", custom_audio_file: null, video_subject: "Cà phê" });
    expect(body).not.toHaveProperty("video_script");
    expect(body).not.toHaveProperty("custom_audio_file");
    expect(body.video_subject).toBe("Cà phê");
    expect(body.video_source).toBe("pexels");
  });

  it("keeps false and zero, which are real choices", () => {
    const body = buildParams({ ...DEFAULT_PARAMS, subtitle_enabled: false, bgm_volume: 0, video_transition_mode: null });
    expect(body.subtitle_enabled).toBe(false);
    expect(body.bgm_volume).toBe(0);
    expect(body).not.toHaveProperty("video_transition_mode");
  });
});

describe("missing list", () => {
  it("maps each server problem to the step that holds its field", () => {
    expect(stepOfProblem(problem("video_subject"))).toBe("script");
    expect(stepOfProblem(problem("video_source"))).toBe("image");
    expect(stepOfProblem(problem("voice_name"))).toBe("voice");
    expect(stepOfProblem(problem("bgm_file"))).toBe("music");
    expect(stepOfProblem(problem("something_new"))).toBe("export");
  });

  it("counts gaps per step and shows nothing when there are none", () => {
    const counts = missingByStep([problem("video_subject"), problem("video_script"), problem("voice_name")]);
    expect(counts.script).toBe(2);
    expect(counts.voice).toBe(1);
    expect(counts.image).toBe(0);
    expect(missingByStep(undefined).script).toBe(0);
  });
});

describe("consents", () => {
  it("lists the flags the server asks for", () => {
    const check = {
      ok: false,
      problems: [],
      signature: "a".repeat(64),
      quotes: "none" as const,
      consents: [
        { provider: "aigei", flag: "confirm_aigei_charge", kind: "field" as const, label: "Aigei", sent: "", cost: "", part: "material" as const, signature: "" },
      ],
    };
    expect(consentFlags(check)).toEqual(["confirm_aigei_charge"]);
    expect(consentFlags(undefined)).toEqual([]);
  });

  it("clears a tick when the inputs change, and keeps it while the inputs stay the same", () => {
    expect(keepConsents(["confirm_aigei_charge"], "aaa", "bbb")).toEqual([]);
    expect(keepConsents(["confirm_aigei_charge"], "aaa", "aaa")).toEqual(["confirm_aigei_charge"]);
    expect(keepConsents(["confirm_aigei_charge"], null, "aaa")).toEqual(["confirm_aigei_charge"]);
  });
});

describe("drafts", () => {
  it("accepts a draft with the required keys and rejects a damaged one", () => {
    expect(isParams({ ...DEFAULT_PARAMS })).toBe(true);
    expect(isParams({ video_subject: 3 })).toBe(false);
    expect(isParams(null)).toBe(false);
  });

  it("fills keys a draft from an older version does not have, and drops unknown keys", () => {
    const merged = mergeDraft({ video_subject: "Mèo", legacy_key: "x" } as never);
    expect(merged.video_subject).toBe("Mèo");
    expect(merged.video_source).toBe("pexels");
    expect(merged).not.toHaveProperty("legacy_key");
  });
});

const sources: SourceOut[] = [
  { id: "pexels", label: "Pexels", group: "stock_video", kind: "stock", ready: false, missing: "", settings_link: "", paid: "none", fields: [], no_options_note: "" },
  { id: "codex_image", label: "Codex", group: "ai_image", kind: "ai_image", ready: true, missing: "", settings_link: "", paid: "none", fields: [], no_options_note: "" },
  { id: "local", label: "Của bạn", group: "local", kind: "local", ready: true, missing: "", settings_link: "", paid: "none", fields: [], no_options_note: "" },
];

describe("sources grouping", () => {
  it("keeps the group order and skips empty groups", () => {
    const groups = sourcesByGroup(sources);
    expect(groups.map((g) => g.group)).toEqual(["stock_video", "ai_image", "local"]);
    expect(groups[0].items[0].id).toBe("pexels");
  });
});

describe("summary", () => {
  it("fills the texts the page passes in, in order", () => {
    const catalogue = { sources } as unknown as CatalogueOut;
    const texts = {
      noSubject: "none",
      subject: (v: string) => `S:${v}`,
      source: (v: string) => `R:${v}`,
      aspect: (v: string) => `A:${v}`,
      subtitleOn: "on",
      subtitleOff: "off",
    };
    const lines = summaryLines({ ...DEFAULT_PARAMS, video_subject: "Mèo", video_aspect: "16:9" }, catalogue, texts, { "16:9": "Ngang" });
    expect(lines).toEqual(["S:Mèo", "R:Pexels", "A:Ngang", "on"]);
    expect(summaryLines({ ...DEFAULT_PARAMS, subtitle_enabled: false }, catalogue, texts, {})[0]).toBe("none");
  });
});
