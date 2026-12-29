import type { components } from "@/lib/api/schema";

export type FieldOut = components["schemas"]["app__controllers__studio__settings__FieldOut"];
export type SectionOut = components["schemas"]["SectionOut"];
export type CatalogueOut = components["schemas"]["app__controllers__studio__settings__CatalogueOut"];
export type SettingsOut = components["schemas"]["SettingsOut"];
export type PatchOut = components["schemas"]["PatchOut"];

export type SecretValue = { set: boolean; masked: string };
export type SecretList = { count: number; items: string[] };
export type ProviderEntryOut = components["schemas"]["ProviderEntryOut"];
