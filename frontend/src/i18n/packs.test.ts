import { describe, expect, it } from "vitest";

import { defineMessages, LOCALE_NAMES, LOCALES, pick, translate } from "./index";
import { loadPack } from "./packs";

const messages = defineMessages({
  vi: { cancel: "Hủy", odd: "Chữ thử {n}" },
  en: { cancel: "Cancel", odd: "A text no pack has {n}" },
});

describe("language packs", () => {
  it("shows English until the pack is there, then its language", async () => {
    expect(translate(messages, "de")("cancel")).toBe("Cancel");
    await loadPack("de");
    expect(translate(messages, "de")("cancel")).toBe("Abbrechen");
  });

  it("keeps the English text, with its values, where a pack has no translation", async () => {
    await loadPack("ko");
    expect(translate(messages, "ko")("odd", { n: 3 })).toBe("A text no pack has 3");
    expect(pick("Hủy", "Cancel", "vi")).toBe("Hủy");
  });

  it("names every language", () => {
    for (const locale of LOCALES) expect(LOCALE_NAMES[locale]).toBeTruthy();
  });
});
