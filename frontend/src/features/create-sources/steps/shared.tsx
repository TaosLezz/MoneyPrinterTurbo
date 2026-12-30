"use client";

import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/accordion";

import type { ReactNode } from "react";

import { useState } from "react";

import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import { uploadAsset } from "../api";
import { CatalogueField } from "../fields";
import { messages } from "../messages";
import type { LocalDraft } from "@/hooks/use-local-draft";
import { isVisible, type CatalogueOut, type FieldOut, type FileMetaMap, type Params } from "../state";

/** What every step gets from the page: the form, its setter, the catalogue and uploads. */
export type StepCommon = {
  form: Params;
  saving: boolean;
  voiceMemory: Map<string, string>;
  setVoiceMemory: (voices: Map<string, string>) => void;
  narrationSeconds?: number;
  onDuration: (result: { key: string; seconds: number }) => void;
  set: (patch: Partial<Params>) => void;
  catalogue: CatalogueOut | undefined;
  /** Field id prefix, so a missing entry can jump to its field. */
  idPrefix: string;
  /** Thumbnails and names of the uploads the form holds (by id). Kept with the draft. */
  files: LocalDraft<FileMetaMap>;
  /** Saves a setting a field writes (the key is the field's `writes` path). immediate = choices and switches. */
  settingValues: Record<string, string | number | boolean | null>;
  persist: (path: string, value: string | number | boolean | null, immediate: boolean) => void;
  /** The last save error of a setting, shown at its field ("pending" means the server kept it for later). */
  persistError: (path: string) => string | undefined;
};

/** A catalogue field, shown only when its rule holds. A field that writes a setting says so and saves it on change. */
export function GenericField({ common, field, fonts }: { common: StepCommon; field: FieldOut; fonts?: Array<{ value: string; label: string }> }) {
  const t = useT(messages);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const [uploading, setUploading] = useState<string | null>(null);
  if (!isVisible(field.visible_when, common.form)) return null;
  if (field.type === "file") {
    const has = typeof common.form[field.param] === "string" && common.form[field.param] !== "";
    const pick = async (file: File | undefined) => {
      if (!file) return;
      setUploadProblem(null);
      setUploading(file.name);
      try {
        const result = await uploadAsset("voice_reference", file, new AbortController().signal, () => undefined);
        common.set({ [field.param]: result.id });
      } catch (error) {
        setUploadProblem(asApiError(error).message);
      } finally {
        setUploading(null);
      }
    };
    return (
      <div className="flex min-w-0 flex-col gap-1.5">
        <label className="flex flex-col gap-2 text-sm">
          <span className="font-medium text-secondary-foreground">{field.label}</span>
          {field.help ? <span className="text-xs text-muted-foreground">{field.help}</span> : null}
          <input key={String(common.form[field.param])} id={`${common.idPrefix}-${field.param}`} disabled={Boolean(uploading)} type="file" accept={AUDIO_ACCEPT} className={FILE_INPUT_CLASS} onChange={(e) => void pick(e.target.files?.[0])} />
        </label>
        {uploading ? <span className="text-xs text-muted-foreground">{t("voiceOwnUploading", { name: uploading })}</span> : null}
        {has && !uploading ? (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            {t("referenceKept")}
            <Button variant="ghost" size="sm" onClick={() => common.set(field.param === "voxcpm_reference_upload"
              ? { voxcpm_reference_upload: null, voxcpm_high_fidelity: false, voxcpm_separate_prompt: false, voxcpm_prompt_upload: null, voxcpm_prompt_text: "" }
              : { voxcpm_prompt_upload: null, voxcpm_prompt_text: "" }
            )}>{t("removeSample")}</Button>
          </div>
        ) : null}
        {uploadProblem ? <p role="alert" className="text-xs text-danger">{uploadProblem}</p> : null}
      </div>
    );
  }
  const writes = field.writes?.startsWith("app.") ? field.writes : "";
  const selected = (writes ? common.settingValues[writes] : common.form[field.param]) ?? (field.default as Params[string]);
  const error = writes ? common.persistError(writes) : undefined;
  const immediate = field.type === "choice" || field.type === "switch";
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <CatalogueField
        field={field}
        value={selected}
        onChange={(value) => {
          if (value === selected) return;
          if (writes && !Array.isArray(value)) common.persist(writes, value, immediate);
          else if (field.param === "voxcpm_high_fidelity" && !value) common.set({ voxcpm_high_fidelity: false, voxcpm_separate_prompt: false });
          else common.set({ [field.param]: value });
        }}
        fonts={fonts}
        idPrefix={common.idPrefix}
      />
      {writes ? <p className="text-xs text-muted-foreground">{t("settingsShared")}</p> : null}
      {error ? <p role="alert" className="text-xs text-danger">{error === "pending" ? t("settingPending") : t("settingFailed")}</p> : null}
    </div>
  );
}

export const FILE_INPUT_CLASS = "text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-elevated file:px-3 file:py-1.5";
export const AUDIO_ACCEPT = ".mp3,.wav,.m4a,.aac,.flac,.ogg,audio/*";

/** Two to four choices people usually need; everything else sits in the shared disclosure (chevron at the right). */
export function Advanced({ children, title }: { children: ReactNode; title: string }) {
  return <Disclosure title={title} className="rounded-lg border border-border/70 px-4 py-3">{children}</Disclosure>;
}

export function fieldOf(catalogue: CatalogueOut | undefined, param: string): FieldOut | undefined {
  for (const group of catalogue?.groups ?? []) {
    const hit = group.fields.find((f) => f.param === param);
    if (hit) return hit;
  }
  return undefined;
}

/** A catalogue field by its param; its wrapper carries the id the missing list jumps to (`#src-<param>`). */
export function FieldFrom({ common, param, fonts }: { common: StepCommon; param: string; fonts?: Array<{ value: string; label: string }> }) {
  const field = fieldOf(common.catalogue, param);
  if (!field) return null;
  return <GenericField common={common} field={field} fonts={fonts} />;
}

/** The language name in the language of the page, from the browser's own tables. */
export function languageName(code: string, emptyLabel: string): string {
  if (!code) return emptyLabel;
  try {
    return new Intl.DisplayNames(["vi"], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}
