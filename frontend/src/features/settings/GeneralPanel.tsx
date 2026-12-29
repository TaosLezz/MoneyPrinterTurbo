"use client";
import * as React from "react";
import { useTheme } from "next-themes";

import { Button, Field, Input, SegmentedControl } from "@/components/ui";
import { useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";

import { useDesktopStorage, useSaveDesktopStorage, useSaveSettings, useSettingsValues } from "./api";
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
              { value: "vi", label: t("languageNameVi") },
              { value: "en", label: t("languageNameEn") },
            ]}
          />
        )}
      </Field>
      {note ? <p role="status" className="text-sm text-warning">{note}</p> : null}
      <DesktopStorage />
    </div>
  );
}

/** Folder of the desktop app. Read only in the browser; the save refuses while a video runs. */
function DesktopStorage() {
  const t = useT(messages);
  const storage = useDesktopStorage();
  const save = useSaveDesktopStorage();
  const [path, setPath] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  if (storage.isPending) return null;
  if (storage.isError || !storage.data) return <p className="text-sm text-muted-foreground">{t("desktopStorageLoadFailed")}</p>;
  const info = storage.data;
  const shown = path ?? (info.configured || info.current);
  const changed = path !== null && path.trim() !== (info.configured || info.current);
  if (!info.available) {
    return (
      <Field id="setting-desktop-storage" label={t("desktopStorageLabel")} hint={t("desktopStorageUnavailable")}>
        {() => <Input id="setting-desktop-storage" mono value={info.current} readOnly disabled />}
      </Field>
    );
  }
  const submit = async () => {
    setError(null);
    try {
      await save.mutateAsync(shown.trim());
      setPath(null);
    } catch {
      setError(t("desktopStorageSaveFailed"));
    }
  };
  return (
    <div className="flex flex-col gap-2">
      <Field id="setting-desktop-storage" label={t("desktopStorageLabel")}
        hint={info.busy ? t("desktopStorageBusy") : info.restart_needed ? t("desktopStorageRestart") : t("desktopStorageHint")}>
        {() => (
          <div className="flex flex-wrap items-center gap-2">
            <Input id="setting-desktop-storage" mono className="min-w-0 flex-1" value={shown} disabled={info.busy}
              onChange={(e) => setPath(e.target.value)} />
            {changed ? (
              <Button size="sm" onClick={() => void submit()} disabled={info.busy || save.isPending}>{t("desktopStorageSave")}</Button>
            ) : null}
          </div>
        )}
      </Field>
      {error ? <p role="status" className="text-sm text-danger">{error}</p> : null}
    </div>
  );
}
