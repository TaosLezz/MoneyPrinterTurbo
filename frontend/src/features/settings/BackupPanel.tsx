"use client";
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { Button, InlineAlert } from "@/components/ui";
import { useT } from "@/i18n";
import { api, unwrap } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

import { settingsKeys } from "./api";
import { messages } from "./messages";

type Row = { path: string; label: string; secret: boolean; changed: boolean; incoming?: unknown; now?: unknown };
type Preview = { rows: Row[]; ignored: string[] };

const PREVIEW_PATH = "/api/v1/studio/settings/backup/preview";
type PresetReport = { count: number; params: Record<string, unknown>; unknown: string[]; excluded: string[]; invalid: { field: string; reason: string }[] };
const PRESET_PATH = "/api/v1/studio/settings/backup/creation-params/preview";

/** Export and import of settings, with the same warning as before: a file with keys is a secret. */
export function BackupPanel() {
  const t = useT(messages);
  const qc = useQueryClient();
  const fileInput = React.useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = React.useState("");
  const [fileText, setFileText] = React.useState<string | null>(null);
  const [preview, setPreview] = React.useState<Preview | null>(null);
  const [chosen, setChosen] = React.useState<Set<string>>(new Set());
  const [error, setError] = React.useState<string | null>(null);
  const [done, setDone] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [keysOpen, setKeysOpen] = React.useState(false);
  const [keysConfirmed, setKeysConfirmed] = React.useState(false);
  const [presetCount, setPresetCount] = React.useState<number | null>(null);
  const [presetReport, setPresetReport] = React.useState<PresetReport | null>(null);
  const router = useRouter();

  // The preset goes to the create screen through sessionStorage (read once there). It holds no secrets and no local files.
  const openInCreate = () => {
    if (!presetReport) return;
    sessionStorage.setItem("mpt.preset-handover", JSON.stringify({ params: presetReport.params, invalid: presetReport.invalid, unknown: presetReport.unknown }));
    router.push("/create/sources");
  };

  const exportFile = async (withKeys: boolean) => {
    setError(null);
    try {
      const query = withKeys ? "format=keys&confirm=true" : "format=settings";
      const res = await fetch(`/api/v1/studio/settings/backup?${query}`, { credentials: "same-origin" });
      if (!res.ok) throw new Error(String(res.status));
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = withKeys ? "moneyprinterturbo-keys.json" : "moneyprinterturbo-settings.json";
      a.click();
      URL.revokeObjectURL(url);
      if (withKeys) {
        setKeysOpen(false);
        setKeysConfirmed(false);
      }
    } catch {
      setError(t("saveFailed"));
    }
  };

  const pick = async (file: File) => {
    setError(null);
    setDone(null);
    setPreview(null);
    setFileText(null);
    setChosen(new Set());
    setPresetCount(null);
    setPresetReport(null);
    setBusy(true);
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error("big");
      const text = await file.text();
      const res = await fetch(PREVIEW_PATH, { method: "POST", headers: { "Content-Type": "application/json" }, body: text });
      const body = (await res.json()) as Preview & { message?: string; hint?: string };
      if (!res.ok) {
        // Not a Studio file: maybe an old creation preset (generation settings, not configuration).
        const presetRes = await fetch(PRESET_PATH, { method: "POST", headers: { "Content-Type": "application/json" }, body: text });
        if (presetRes.ok) {
          const preset = (await presetRes.json()) as PresetReport;
          setPresetCount(preset.count);
          setPresetReport(preset);
          return;
        }
        throw new ApiError(res.status, "bad_file", body.message ?? t("importFileError"), body.hint ?? "");
      }
      setFileText(text);
      setPreview(body);
      setChosen(new Set(body.rows.filter((r) => r.changed).map((r) => r.path)));
    } catch (err) {
      setError(err instanceof ApiError ? `${err.message} ${err.hint ?? ""}`.trim() : t("importFileError"));
    } finally {
      setBusy(false);
    }
  };

  const apply = async () => {
    if (!fileText) return;
    setBusy(true);
    try {
      await unwrap(api.POST("/api/v1/studio/settings/backup/apply", { body: { file_text: fileText, paths: [...chosen] } }));
      await qc.invalidateQueries({ queryKey: settingsKeys.values });
      setDone(t("saved"));
      setPreview(null);
      setFileText(null);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.message} ${err.hint ?? ""}`.trim() : t("saveFailed"));
    } finally {
      setBusy(false);
    }
  };

  const toggle = (path: string) => setChosen((prev) => {
    const next = new Set(prev);
    if (next.has(path)) next.delete(path); else next.add(path);
    return next;
  });

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold">{t("backupTitle")}</h2>
        <Button className="self-start" variant="primary" onClick={() => exportFile(false)}>{t("exportNoKeys")}</Button>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button variant="ghost" aria-expanded={keysOpen} aria-describedby="export-warning"
            onClick={() => { setKeysOpen(!keysOpen); setKeysConfirmed(false); }}>{t("exportWithKeys")}</Button>
          <p id="export-warning" className="min-w-48 flex-1 text-xs text-muted-foreground">{t("exportKeysWarn")}</p>
        </div>
        {keysOpen ? (
          <div className="flex flex-col gap-3 rounded-md border border-border p-4">
            <p className="text-sm font-medium">{t("exportKeysTitle")}</p>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={keysConfirmed} onChange={(e) => setKeysConfirmed(e.target.checked)} />
              <span>{t("exportKeysConfirm")}</span>
            </label>
            <div>
              <Button variant="primary" disabled={!keysConfirmed} onClick={() => exportFile(true)}>{t("exportKeysGo")}</Button>
            </div>
          </div>
        ) : null}
      </section>

      <section className="flex flex-col gap-3 border-t border-border pt-6">
        <div className="flex flex-wrap items-center gap-3">
          <input ref={fileInput} hidden type="file" accept="application/json,.json" disabled={busy}
            aria-label={t("importPick")} onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              e.target.value = "";
              setFileName(file.name);
              void pick(file);
            }} />
          <Button variant="secondary" disabled={busy} aria-describedby="backup-file"
            onClick={() => fileInput.current?.click()}>{t("importPick")}</Button>
          <span id="backup-file" role="status" className="break-all text-sm text-muted-foreground">{fileName}</span>
        </div>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
        {presetCount !== null ? <InlineAlert tone="info">{t("presetFound", { count: presetCount })}</InlineAlert> : null}
        {presetReport ? <div><Button variant="secondary" size="sm" onClick={openInCreate}>{t("presetOpen")}</Button></div> : null}
        {presetReport && (presetReport.invalid.length > 0 || presetReport.unknown.length > 0 || presetReport.excluded.length > 0) ? (
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground">
            {presetReport.invalid.map((i) => <li key={i.field}>{`${i.field}: ${i.reason}`}</li>)}
            {presetReport.unknown.length > 0 ? <li>{t("presetUnknown", { names: presetReport.unknown.join(", ") })}</li> : null}
            {presetReport.excluded.length > 0 ? <li>{t("presetExcluded", { names: presetReport.excluded.join(", ") })}</li> : null}
          </ul>
        ) : null}
        {done ? <InlineAlert tone="success">{done}</InlineAlert> : null}
        {preview ? (
          <div className="flex flex-col gap-3">
            <h3 className="text-sm font-medium">{t("previewTitle")}</h3>
            {preview.rows.filter((r) => r.changed).length === 0 ? <p className="text-sm text-muted-foreground">{t("nothingChanged")}</p> : null}
            <ul className="flex flex-col divide-y divide-border">
              {preview.rows.map((r) => (
                <li key={r.path} className="flex items-start gap-3 py-2">
                  <input id={`import-${r.path}`} type="checkbox" className="mt-1" checked={chosen.has(r.path)} disabled={!r.changed}
                    onChange={() => toggle(r.path)} />
                  <label htmlFor={`import-${r.path}`} className="flex min-w-0 flex-col text-sm">
                    <span>{r.label}</span>
                    <span className="text-xs text-muted-foreground">
                      {r.changed ? (r.secret ? `${String(r.incoming)}` : String(r.incoming ?? "")) : t("sameValue")}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
            {preview.ignored.length > 0 ? <p className="text-xs text-muted-foreground">{t("ignoredNote", { count: preview.ignored.length })}</p> : null}
            <div>
              <Button variant="primary" loading={busy} disabled={chosen.size === 0} onClick={apply}>{t("applySelected")}</Button>
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
