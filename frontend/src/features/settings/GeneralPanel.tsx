"use client";
import * as React from "react";
import { useTheme } from "next-themes";

import { Field, SegmentedControl } from "@/components/ui";
import { useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";

import { useSaveSettings, useSettingsValues } from "./api";
import { messages } from "./messages";
import { EMPTY_DRAFT } from "./model";

/** Appearance is kept in this browser. Language is also written to the configuration (ui.language), as the old page does. */
export function GeneralPanel() {
  const t = useT(messages);
  const { theme, setTheme } = useTheme();
  const locale = usePreferences((s) => s.locale);
  const setLocale = usePreferences((s) => s.setLocale);
  const values = useSettingsValues();
  const save = useSaveSettings();
  const [note, setNote] = React.useState<string | null>(null);

  const chooseLanguage = async (v: "vi" | "en") => {
    setLocale(v);
    setNote(null);
    if (!values.data) return;
    try {
      await save.mutateAsync({ draft: { ...EMPTY_DRAFT, values: { "ui.language": v } }, revision: values.data.revision });
    } catch {
      setNote(t("languageSaveFailed"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id="setting-theme" label={t("themeLabel")}>
        {() => (
          <SegmentedControl
            label={t("themeLabel")}
            value={theme ?? "system"}
            onValueChange={(v) => setTheme(v)}
            options={[
              { value: "light", label: t("themeLight") },
              { value: "dark", label: t("themeDark") },
              { value: "system", label: t("themeSystem") },
            ]}
          />
        )}
      </Field>
      <Field id="setting-language" label={t("languageLabel")} hint={t("languageNote")}>
        {() => (
          <SegmentedControl
            label={t("languageLabel")}
            value={locale}
            onValueChange={(v) => void chooseLanguage(v as "vi" | "en")}
            options={[
              { value: "vi", label: "Tiếng Việt" },
              { value: "en", label: "English" },
            ]}
          />
        )}
      </Field>
      {note ? <p role="status" className="text-sm text-warning">{note}</p> : null}
    </div>
  );
}
