"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { useTheme } from "next-themes";

import { Button, Field, Input, SegmentedControl, Select } from "@/components/ui";
import { LOCALE_NAMES, LOCALES, useT, type Locale } from "@/i18n";
import { usePreferences } from "@/stores/preferences";

import { useFolderAction, useDesktopStorage, useSaveDesktopStorage, useSaveSettings, useSettingsValues } from "./api";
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

  // One save at a time, always on the newest revision: two quick changes must end with the second one in the file.
  const wanted = React.useRef<Locale | null>(null);
  const saving = React.useRef(false);

  const chooseLanguage = async (v: Locale) => {
    setLocale(v);
    setNote(null);
    wanted.current = v;
    if (saving.current || !values.data) return;
    saving.current = true;
    try {
      while (wanted.current) {
        const next = wanted.current;
        wanted.current = null;
        const revision = (await values.refetch()).data?.revision ?? values.data.revision;
        await save.mutateAsync({ draft: { ...EMPTY_DRAFT, values: { "ui.language": next } }, revision });
      }
    } catch (error) {
      wanted.current = null;
      setNote(mutationErrorText(error));
    } finally {
      saving.current = false;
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
        {({ invalid }) => (
          <Select id="setting-language" value={locale} invalid={invalid}
            onValueChange={(v) => void chooseLanguage(v as Locale)}
            options={LOCALES.map((l) => ({ value: l, label: LOCALE_NAMES[l] }))} />
        )}
      </Field>
      {note ? <p role="status" className="text-sm text-warning">{note}</p> : null}
      <DesktopStorage />
    </div>
  );
}

/** The last folder of a path, for people; the full path stays in the tooltip. Works with / and \\ (Windows). */
function FolderName({ path }: { path: string }) {
  const name = path.split(/[\\/]/).filter(Boolean).pop() ?? path;
  return <span className="min-w-0 truncate text-sm" title={path}>{name}</span>;
}

function CopyPath({ path }: { path: string }) {
  const t = useT(messages);
  const [copied, setCopied] = React.useState(false);
  return (
    <Button size="sm" variant="ghost" onClick={() => {
      void navigator.clipboard?.writeText(path).then(() => setCopied(true)).catch(() => setCopied(false));
    }}>
      {copied ? t("desktopStorageCopied") : t("desktopStorageCopy")}
    </Button>
  );
}

function DesktopStorage() {
  const t = useT(messages);
  const storage = useDesktopStorage();
  const save = useSaveDesktopStorage();
  const native = useFolderAction();
  const [path, setPath] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [editing, setEditing] = React.useState(false);
  if (storage.isPending) return null;
  if (storage.isError || !storage.data) return <p className="text-sm text-muted-foreground">{t("desktopStorageLoadFailed")}</p>;
  const info = storage.data;
  const shown = path ?? (info.configured || info.current);
  const changed = path !== null && path.trim() !== (info.configured || info.current);
  const act = async (action: "pick" | "open") => {
    setError(null);
    try {
      const result = await native.mutateAsync(action);
      if (action === "pick" && result.path) setPath(result.path);
    } catch (error) {
      setError(mutationErrorText(error));
    }
  };
  const openButton = info.can_open ? (
    <Button size="sm" variant="secondary" disabled={native.isPending} onClick={() => void act("open")}>{t("openFolder")}</Button>
  ) : null;
  const problem = error ? <span role="alert" className="text-sm text-danger">{error}</span> : null;
  if (!info.available) {
    return (
      <Field id="setting-desktop-storage" label={t("desktopStorageLabel")} hint={t("desktopStorageUnavailable")}>
        {() => <div className="flex min-w-0 flex-wrap items-center gap-2"><FolderName path={info.current} /><CopyPath path={info.current} />{openButton}{problem}</div>}
      </Field>
    );
  }
  const submit = async () => {
    setError(null);
    try {
      await save.mutateAsync(shown.trim());
      setPath(null);
      setEditing(false);
    } catch (error) {
      setError(mutationErrorText(error));
    }
  };
  const hint = info.busy ? t("desktopStorageBusy") : info.restart_needed ? t("desktopStorageRestart") : t("desktopStorageHint");
  if (!editing) {
    // Shows the folder name only; the full path is in the tooltip and a copy button. Changing it opens the input.
    return (
      <div className="flex flex-col gap-2">
        <Field id="setting-desktop-storage" label={t("desktopStorageLabel")} hint={hint}>
          {() => (
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <FolderName path={info.current} />
              <CopyPath path={info.current} />
              {openButton}
              {problem}
              <Button size="sm" variant="secondary" disabled={info.busy || native.isPending} onClick={() => { setPath(null); setError(null); setEditing(true); }}>{t("desktopStorageChange")}</Button>
            </div>
          )}
        </Field>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <Field id="setting-desktop-storage" label={t("desktopStorageLabel")}
        hint={hint}>
        {() => (
          <div className="flex flex-wrap items-center gap-2">
            <Input id="setting-desktop-storage" className="min-w-0 basis-full sm:flex-1" value={shown} disabled={info.busy || native.isPending || save.isPending}
              onChange={(e) => setPath(e.target.value)} />
            {info.can_pick && <Button variant="secondary" size="sm" disabled={info.busy || native.isPending || save.isPending} onClick={() => void act("pick")}>{t("pickFolder")}</Button>}
            {changed ? (
              <Button size="sm" onClick={() => void submit()} disabled={info.busy || native.isPending || save.isPending}>{t("desktopStorageSave")}</Button>
            ) : null}
            <Button size="sm" variant="ghost" disabled={native.isPending || save.isPending} onClick={() => { setPath(null); setError(null); setEditing(false); }}>{t("cancel")}</Button>
          </div>
        )}
      </Field>
      {error ? <p role="status" className="text-sm text-danger">{error}</p> : null}
    </div>
  );
}
