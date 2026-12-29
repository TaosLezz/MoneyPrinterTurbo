"use client";
import { Field, SegmentedControl } from "@/components/ui";
import { useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";
import { useTheme } from "next-themes";

import { messages } from "./messages";

/** Appearance and language: kept in this browser. The server does not store them. */
export function GeneralPanel() {
  const t = useT(messages);
  const { theme, setTheme } = useTheme();
  const locale = usePreferences((s) => s.locale);
  const setLocale = usePreferences((s) => s.setLocale);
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
      <Field id="setting-language" label={t("languageLabel")}>
        {() => (
          <SegmentedControl
            label={t("languageLabel")}
            value={locale}
            onValueChange={(v) => setLocale(v as "vi" | "en")}
            options={[
              { value: "vi", label: "Tiếng Việt" },
              { value: "en", label: "English" },
            ]}
          />
        )}
      </Field>
    </div>
  );
}
