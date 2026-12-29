import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import catalogue from "./fixtures/catalogue.json";

/**
 * Every field of the classic catalogue (fixture = GET /api/v1/studio/classic/catalogue, generated from the backend)
 * must be shown by a step. A field passes when a step names it (param="x" or "x" in the step source), or when
 * it is one of the reasoned exceptions below. Adding a catalogue field without a step fails this test.
 */
const here = dirname(fileURLToPath(import.meta.url));
const stepsDir = join(here, "..", "steps");
const stepSource = [
  ...readdirSync(stepsDir).filter((f) => f.endsWith(".tsx")).map((f) => readFileSync(join(stepsDir, f), "utf8")),
  readFileSync(join(here, "..", "index.tsx"), "utf8"),
].join("\n");

/** Fields a step renders by other code (a slider, a select, a conditional branch), with the reason. */
const EXCEPTIONS: Record<string, string> = {
  paragraph_number: "script step: Slider in the Advanced group, bound to form.paragraph_number",
  video_language: "script step: language Select bound to form.video_language",
  sonilo_bgm_prompt: "music step: textarea in the Sonilo branch (form.sonilo_bgm_prompt)",
  bgm_file: "music step: upload id set by the own-file upload (form.bgm_file), not a catalogue control",
  video_music_prompt: "music step: textarea in the useapi/elevenlabs branch (form.video_music_prompt)",
};

type Field = { param: string; group: string };
const groups = (catalogue as unknown as { groups: Array<{ id: string; fields: Array<{ param: string }> }> }).groups;
const catalogueFields: Field[] = groups.flatMap((g) => g.fields.map((f) => ({ param: f.param, group: g.id })));

describe("catalogue coverage", () => {
  it("has the fields it was generated from", () => {
    expect(catalogueFields.length).toBeGreaterThan(30);
  });

  it("every catalogue field is shown by a step, or is a reasoned exception", () => {
    const missing = catalogueFields
      .map((f) => f.param)
      .filter((param, index, all) => all.indexOf(param) === index)
      .filter((param) => !EXCEPTIONS[param])
      .filter((param) => !stepSource.includes(`"${param}"`));
    expect(missing).toEqual([]);
  });

  it("the exceptions still exist in the catalogue (no stale reasons)", () => {
    const params = new Set(catalogueFields.map((f) => f.param));
    for (const key of Object.keys(EXCEPTIONS)) expect(params.has(key), key).toBe(true);
  });

  it("source-specific fields are rendered generically by the picture step", () => {
    expect(readFileSync(join(stepsDir, "image.tsx"), "utf8")).toContain("current?.fields");
  });
});
