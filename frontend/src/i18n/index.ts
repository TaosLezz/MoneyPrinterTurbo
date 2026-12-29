import { usePreferences } from "@/stores/preferences";

import { packText, usePackVersion } from "./packs";

/**
 * Vietnamese is the source language. A feature keeps its own texts next to its
 * code, so that two features never edit one file:
 *
 *   // features/voices/messages.ts
 *   export const messages = defineMessages({
 *     vi: { title: "Giọng nói", found: "{count} giọng" },
 *     en: { title: "Voices", found: "{count} voices" },
 *   });
 *   // in a component
 *   const t = useT(messages);
 *   t("found", { count: 12 });
 *
 * The other languages (`LOCALES`) come from `packs/<language>.json`: English text → translated
 * text. A text that a pack does not have yet is shown in English. `pnpm i18n:packs` keeps them.
 */
export const LOCALES = [
  "vi", "en", "zh", "az", "ca", "de", "es", "fr", "id", "it", "ko", "pt", "ru", "tr",
] as const;
export type Locale = (typeof LOCALES)[number];

/** Each language is named in itself, so that its readers find it. */
export const LOCALE_NAMES: Record<Locale, string> = {
  vi: "Tiếng Việt",
  en: "English",
  zh: "简体中文",
  az: "Azərbaycanca",
  ca: "Català",
  de: "Deutsch",
  es: "Español",
  fr: "Français",
  id: "Bahasa Indonesia",
  it: "Italiano",
  ko: "한국어",
  pt: "Português",
  ru: "Русский",
  tr: "Türkçe",
};

type Catalogue<K extends string> = { vi: Record<K, string>; en: Record<K, string> };

export function defineMessages<K extends string>(messages: Catalogue<K>): Catalogue<K> {
  return messages;
}

type Values = Record<string, string | number>;

export function format(text: string, values?: Values) {
  return values ? text.replace(/\{(\w+)\}/g, (all, key) => String(values[key] ?? all)) : text;
}

/** One text that has its Vietnamese and English next to each other, as in the navigation. */
export function pick(vi: string, en: string, locale: Locale): string {
  return locale === "vi" ? vi : packText(locale, en);
}

export function translate<K extends string>(messages: Catalogue<K>, locale: Locale) {
  return (key: K, values?: Values) => format(pick(messages.vi[key], messages.en[key], locale), values);
}

export function useT<K extends string>(messages: Catalogue<K>) {
  usePackVersion(); // renders again when the pack of the chosen language has arrived
  return translate(messages, usePreferences((state) => state.locale));
}
