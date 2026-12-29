import { usePreferences } from "@/stores/preferences";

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
 * The other languages of the app (`LOCALES`) show English here; names of
 * providers and options come translated from the backend.
 */
export const LOCALES = [
  "vi", "en", "zh", "az", "ca", "de", "es", "fr", "id", "it", "ko", "pt", "ru", "tr",
] as const;
export type Locale = (typeof LOCALES)[number];

type Catalogue<K extends string> = { vi: Record<K, string>; en: Record<K, string> };

export function defineMessages<K extends string>(messages: Catalogue<K>): Catalogue<K> {
  return messages;
}

type Values = Record<string, string | number>;

export function format(text: string, values?: Values) {
  return values ? text.replace(/\{(\w+)\}/g, (all, key) => String(values[key] ?? all)) : text;
}

export function translate<K extends string>(messages: Catalogue<K>, locale: Locale) {
  const table = locale === "vi" ? messages.vi : messages.en;
  return (key: K, values?: Values) => format(table[key], values);
}

export function useT<K extends string>(messages: Catalogue<K>) {
  return translate(messages, usePreferences((state) => state.locale));
}
