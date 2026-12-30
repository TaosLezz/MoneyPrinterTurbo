import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { buildParams, DEFAULT_PARAMS, isVisible, mergeDraft, type CatalogueOut } from "../state";
import catalogue from "./fixtures/catalogue.json";

/**
 * Every field of the classic catalogue (fixture = GET /api/v1/studio/classic/catalogue, generated from the backend)
 * must be shown by a step. A field passes when a step names it (param="x" or "x" in the step source), or accesses it on the form. Adding a catalogue field without a step fails this test.
 */
const here = dirname(fileURLToPath(import.meta.url));
const stepsDir = join(here, "..", "steps");
const stepSource = [
  ...readdirSync(stepsDir).filter((f) => f.endsWith(".tsx")).map((f) => readFileSync(join(stepsDir, f), "utf8")),
  readFileSync(join(here, "..", "index.tsx"), "utf8"),
].join("\n");

type Field = { param: string; group: string };
type Cat = {
  groups: Array<{ id: string; fields: Array<{ param: string }> }>;
  tts: Array<{ id: string; fields?: Array<{ param: string }> }>;
  sources: Array<{ id: string; fields?: Array<{ param: string }> }>;
  excluded: Record<string, string>;
};
const cat = catalogue as unknown as Cat;
const groupFields: Field[] = cat.groups.flatMap((g) => g.fields.map((f) => ({ param: f.param, group: g.id })));
const providerFields: Field[] = cat.tts.flatMap((t) => (t.fields ?? []).map((f) => ({ param: f.param, group: `tts:${t.id}` })));
const sourceFields: Field[] = cat.sources.flatMap((s) => (s.fields ?? []).map((f) => ({ param: f.param, group: `source:${s.id}` })));
const catalogueFields: Field[] = [...groupFields, ...providerFields, ...sourceFields];

describe("catalogue coverage", () => {
  it("has the fields it was generated from", () => {
    expect(catalogueFields.length).toBeGreaterThan(30);
  });

  it("every catalogue field is shown by a step, or is excluded by the server with a reason", () => {
    // Provider and source fields are checked structurally below: the wrapper renders their descriptors by name-free code.
    const missing = groupFields
      .map((f) => f.param)
      .filter((param, index, all) => all.indexOf(param) === index)
      .filter((param) => !cat.excluded[param])
      .filter((param) => !stepSource.includes(`"${param}"`) && !stepSource.includes(`form.${param}`));
    expect(missing).toEqual([]);
  });

  it("provider fields (VoxCPM, Kling…) and source fields are rendered by the generic wrapper", () => {
    expect(stepSource).toContain("catalogue?.tts");
    expect(stepSource).toContain("current?.fields");
    expect(providerFields.length).toBeGreaterThan(0);
  });

  it("keeps every editable catalogue field through the next draft merge", () => {
    const draft = Object.fromEntries(catalogueFields.map(({ param }) => [param, "edited"]));
    expect(mergeDraft(draft, catalogue as unknown as CatalogueOut)).toMatchObject(draft);
  });

  it("offers all five subtitle positions when subtitles are on", () => {
    const position = (catalogue as unknown as CatalogueOut).groups.flatMap((group) => group.fields).find((field) => field.param === "subtitle_position")!;
    expect(isVisible(position.visible_when, DEFAULT_PARAMS)).toBe(true);
    expect(isVisible(position.visible_when, { subtitle_enabled: false })).toBe(false);
    expect(position.options?.map((option) => option.value)).toEqual(["bottom", "top", "center", "two_thirds_bottom", "custom"]);
  });

  it("keeps the writer locally and sends the VoxCPM choices with the request", () => {
    const draft = mergeDraft({ writerKind: "loomloom", voxcpm_high_fidelity: true, voxcpm_prompt_text: "Mẫu" });
    expect(draft.writerKind).toBe("loomloom");
    expect(buildParams(draft)).not.toHaveProperty("writerKind");
    expect(buildParams(draft)).toMatchObject({ voxcpm_high_fidelity: true, voxcpm_prompt_text: "Mẫu" });
  });
});
