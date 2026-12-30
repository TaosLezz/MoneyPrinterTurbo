import { matchesQuery as matchesQueryText } from "@/components/ui/search-text";
import type { VoiceOut } from "./api";
import { displayName, languageName, shortLine } from "./names";
import type { Locale } from "@/i18n";

export type TabKey = "all" | "favourite" | "recent" | "local" | "service" | "profile" | "reference";

export type LanguageFacet = { code: string; name: string; count: number };

/**
 * Language facet order: Vietnamese first, then languages of favourites and recents,
 * then English (the interface language), then everything else by name.
 */
export function languageFacets(items: VoiceOut[], locale: Locale = "vi"): LanguageFacet[] {
  const counts = new Map<string, number>();
  for (const v of items) {
    const code = v.language ?? "";
    counts.set(code, (counts.get(code) ?? 0) + 1);
  }
  const usedBy = new Set(items.filter((v) => v.favourite || v.recent).map((v) => v.language ?? ""));
  const rank = (code: string) => {
    if (code.startsWith("vi")) return 0;
    if (usedBy.has(code)) return 1;
    if (code.startsWith("en")) return 2;
    return 3;
  };
  return [...counts.entries()]
    .map(([code, count]) => ({ code, count, name: languageName(code || null, locale) }))
    .sort((a, b) => rank(a.code) - rank(b.code) || a.name.localeCompare(b.name, locale));
}

/** Provider facet, with its count. */
export function providerFacets(items: VoiceOut[]): { provider: string; count: number }[] {
  const m = new Map<string, number>();
  for (const v of items) m.set(v.provider, (m.get(v.provider) ?? 0) + 1);
  return [...m.entries()].map(([provider, count]) => ({ provider, count })).sort((a, b) => b.count - a.count);
}

/** Ready voices first, unavailable after (kept visible, quiet). */
export function orderForList(items: VoiceOut[]) {
  const ready = items.filter((v) => v.state === "ready");
  const other = items.filter((v) => v.state !== "ready");
  return { ready, other };
}

/** Search over the human name, language name and code, style and provider. Ignores Vietnamese diacritics. */
export function voiceMatches(v: VoiceOut, query: string) {
  const hay = [displayName(v), v.name, languageName(v.language ?? null), shortLine(v), languageName(v.language ?? null, "en"), v.language, v.provider].filter(Boolean).join(" ");
  return matchesQueryText(hay, query);
}

export function tabFilter(tab: TabKey, v: VoiceOut) {
  switch (tab) {
    case "favourite": return v.favourite;
    case "recent": return v.recent;
    case "local": return v.source === "local";
    case "service": return v.source === "api";
    case "profile": return v.kind === "profile";
    case "reference": return v.id.includes("ref-");
    default: return true;
  }
}

export function tabCounts(items: VoiceOut[]): Record<TabKey, number> {
  const keys: TabKey[] = ["all", "favourite", "recent", "local", "service", "profile", "reference"];
  return Object.fromEntries(keys.map((k) => [k, items.filter((v) => tabFilter(k, v)).length])) as Record<TabKey, number>;
}
