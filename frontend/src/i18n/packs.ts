import { create } from "zustand";

import type { Locale } from "./index";

type Pack = Record<string, string>;

/** Each pack is its own chunk: a person who reads Vietnamese or English loads none. */
const LOADERS: Partial<Record<Locale, () => Promise<{ default: Pack }>>> = {
  zh: () => import("./packs/zh.json"),
  az: () => import("./packs/az.json"),
  ca: () => import("./packs/ca.json"),
  de: () => import("./packs/de.json"),
  es: () => import("./packs/es.json"),
  fr: () => import("./packs/fr.json"),
  id: () => import("./packs/id.json"),
  it: () => import("./packs/it.json"),
  ko: () => import("./packs/ko.json"),
  pt: () => import("./packs/pt.json"),
  ru: () => import("./packs/ru.json"),
  tr: () => import("./packs/tr.json"),
};

const loaded = new Map<Locale, Pack>();
const useVersion = create<{ version: number }>(() => ({ version: 0 }));

/** Loads the pack of a language once. Without a network answer the English text stays. */
export async function loadPack(locale: Locale): Promise<void> {
  const load = LOADERS[locale];
  if (!load || loaded.has(locale)) return;
  try {
    loaded.set(locale, (await load()).default);
    useVersion.setState((state) => ({ version: state.version + 1 }));
  } catch {
    // The next choice of the language tries again.
  }
}

export function packText(locale: Locale, english: string): string {
  return loaded.get(locale)?.[english] || english;
}

export const usePackVersion = () => useVersion((state) => state.version);
