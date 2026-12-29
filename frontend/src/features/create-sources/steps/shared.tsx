"use client";

import type { ReactNode } from "react";

import { CatalogueField } from "../fields";
import type { LocalDraft } from "@/hooks/use-local-draft";
import type { CatalogueOut, FieldOut, FileMetaMap, Params } from "../state";

export type ConsentView = {
  flag: string;
  label: string;
  cost: string;
  signature: string;
  provider: string;
  part: string;
  estimate?: { text: string } | null;
};

/** What every step gets from the page: the form, its setter, the catalogue and the consents of the last check. */
export type StepCommon = {
  form: Params;
  set: (patch: Partial<Params>) => void;
  catalogue: CatalogueOut | undefined;
  /** Field id prefix, so a missing entry can jump to its field. */
  idPrefix: string;
  /** Consents the last check gave for the inputs on screen (empty until the check answers). */
  consents?: ConsentView[];
  /** Thumbnails and names of the uploads the form holds (by id). Kept with the draft. */
  files: LocalDraft<FileMetaMap>;
};

export const FILE_INPUT_CLASS = "text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-elevated file:px-3 file:py-1.5";
export const AUDIO_ACCEPT = ".mp3,.wav,.m4a,.aac,.flac,.ogg,audio/*";

/** Two to four choices people usually need; everything else sits in a group that opens on demand. */
export function Advanced({ children, title }: { children: ReactNode; title: string }) {
  return (
    <details className="group rounded-lg border border-border/70 px-4 py-3">
      <summary className="cursor-pointer select-none text-sm font-medium text-secondary-foreground marker:text-muted-foreground">{title}</summary>
      <div className="mt-4 flex flex-col gap-5">{children}</div>
    </details>
  );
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
  return (
    <div id={`${common.idPrefix}-${param}`}>
      <CatalogueField field={field} value={common.form[param]} onChange={(value) => common.set({ [param]: value })} fonts={fonts} idPrefix={common.idPrefix} />
    </div>
  );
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
