"use client";

import { ArrowDown, ArrowUp, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { InlineAlert } from "@/components/ui/states";
import { Field } from "@/components/ui/field";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import type { UploadProgress } from "@/lib/upload";
import { uploadAsset, type UploadResult } from "../api";
import { messages } from "../messages";
import { CatalogueField } from "../fields";
import { sourcesByGroup, type FileMeta, type SourceOut } from "../state";
import { LoomLoomPanel } from "../loomloom";
import { Advanced, FILE_INPUT_CLASS, FieldFrom, type StepCommon } from "./shared";

const GROUP_KEY = {
  stock_video: "groupStock",
  ai_video: "groupAiVideo",
  ai_image: "groupAiImage",
  local: "groupLocal",
} as const;
const ASPECT_KEY = { "9:16": "aspect916", "16:9": "aspect169", "1:1": "aspect11" } as const;


/** Thumbnails of the uploaded files: a real frame of the file, drawn by the browser. */
function Thumb({ meta }: { meta: FileMeta | undefined }) {
  if (!meta || !meta.url) return <span aria-hidden className="size-12 shrink-0 rounded-md bg-elevated" />;
  if (meta.kind === "image") {
    // eslint-disable-next-line @next/next/no-img-element -- a relative API URL of the user's own upload
    return <img src={meta.url} alt="" className="size-12 shrink-0 rounded-md border border-border object-cover" />;
  }
  return <video src={meta.url} muted preload="metadata" aria-hidden className="size-12 shrink-0 rounded-md border border-border object-cover" />;
}

export function StepImage({ common, sources }: { common: StepCommon; sources: SourceOut[] }) {
  const t = useT(messages);
  const { form, set, idPrefix } = common;
  const current = sources.find((s) => s.id === form.video_source);
  const groups = sourcesByGroup(sources).map((g) => ({ ...g, label: t(GROUP_KEY[g.group as keyof typeof GROUP_KEY]) }));
  const [uploading, setUploading] = useState<Array<{ name: string; progress: number }>>([]);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const materials = (Array.isArray(form.video_materials) ? form.video_materials : []) as string[];
  const meta = common.files;
  const notReady = sources.filter((s) => !s.ready && s.group !== "local");
  const isLocal = current?.group === "local";

  const pick = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadProblem(null);
    const added: UploadResult[] = [];
    for (const file of Array.from(files)) {
      const controller = new AbortController();
      setUploading((list) => [...list, { name: file.name, progress: 0 }]);
      try {
        const result = await uploadAsset("material", file, controller.signal, (p: UploadProgress) =>
          setUploading((list) => list.map((u) => (u.name === file.name ? { ...u, progress: p.fraction } : u))),
        );
        added.push(result);
      } catch (error) {
        setUploadProblem(asApiError(error).message);
      } finally {
        setUploading((list) => list.filter((u) => u.name !== file.name));
      }
    }
    if (added.length) {
      meta.set((current) => {
        const next = { ...current };
        for (const r of added) next[r.id] = { name: r.original_name, url: r.media?.url ?? "", kind: (r.media?.kind ?? "file") as FileMeta["kind"] };
        return next;
      });
      set({ video_materials: [...materials, ...added.map((r) => r.id)] });
    }
  };

  const move = (index: number, to: number) => {
    if (to < 0 || to >= materials.length) return;
    const next = [...materials];
    [next[index], next[to]] = [next[to], next[index]];
    set({ video_materials: next });
  };
  const remove = (id: string) => {
    const next = materials.filter((m) => m !== id);
    set({ video_materials: next.length > 0 ? next : null });
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id={`${idPrefix}-video_source`} label={t("sourceLabel")}>
        {({ id, describedBy }) => (
          <Select
            id={id}
            aria-describedby={describedBy}
            value={String(form.video_source ?? "pexels")}
            groups={groups.map((g) => ({
              label: g.label,
              options: g.items.map((s) => ({ value: s.id, label: s.ready ? s.label : `${s.label}${t("sourceNotSetUp")}` })),
            }))}
            onValueChange={(v) => set({ video_source: v })}
          />
        )}
      </Field>

      {current && !current.ready && current.missing ? (
        <InlineAlert tone="warning" title={t("sourceNotReady", { label: current.label })}>
          {current.missing}{" "}
          {current.settings_link ? <a className="text-accent underline underline-offset-4" href={current.settings_link}>{t("sourceOpenSettings")}</a> : null}
        </InlineAlert>
      ) : null}

      {isLocal ? (
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-2 text-sm">
            <span className="font-medium text-secondary-foreground">{t("materialsLabel")}</span>
            <input type="file" multiple accept="video/*,image/*" className={FILE_INPUT_CLASS} onChange={(e) => void pick(e.target.files)} />
          </label>
          {uploading.map((u) => (
            <div key={u.name} className="flex items-center gap-3 text-sm">
              <span className="min-w-0 flex-1 truncate">{t("materialsUploading", { name: u.name })}</span>
              <progress className="h-1.5 w-32" value={u.progress} max={1} aria-label={t("materialsUploading", { name: u.name })} />
            </div>
          ))}
      {form.video_source === "loomloom" ? <LoomLoomPanel form={form} set={set} idPrefix={idPrefix} /> : null}
          {materials.length > 0 ? (
            <ol className="flex flex-col divide-y divide-border rounded-lg border border-border">
              {materials.map((id, index) => {
                const item = meta.value[id];
                const name = item?.name || t("materialsFile", { number: index + 1 });
                return (
                  <li key={id} className="flex items-center gap-3 px-3 py-2">
                    <Thumb meta={item} />
                    <span className="min-w-0 flex-1 truncate text-sm">{name}</span>
                    <Button variant="ghost" size="icon" aria-label={t("materialsMoveUp", { name })} disabled={index === 0} onClick={() => move(index, index - 1)}>
                      <ArrowUp aria-hidden className="size-4" />
                    </Button>
                    <Button variant="ghost" size="icon" aria-label={t("materialsMoveDown", { name })} disabled={index === materials.length - 1} onClick={() => move(index, index + 1)}>
                      <ArrowDown aria-hidden className="size-4" />
                    </Button>
                    <Button variant="ghost" size="icon" aria-label={t("materialsRemoveOne", { name })} onClick={() => remove(id)}>
                      <X aria-hidden className="size-4" />
                    </Button>
                  </li>
                );
              })}
            </ol>
          ) : null}
          {materials.length > 0 ? (
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-muted-foreground">{t("materialsCount", { count: materials.length })}</p>
              <Button variant="ghost" size="sm" onClick={() => set({ video_materials: null })}>{t("materialsRemoveAll")}</Button>
            </div>
          ) : null}
          {uploadProblem ? <InlineAlert tone="danger" title={t("uploadFailed")}>{uploadProblem}</InlineAlert> : null}
        </div>
      ) : null}

      <div className="grid gap-5 sm:grid-cols-2">
        <FieldFrom common={common} param="video_aspect" />
        <FieldFrom common={common} param="video_concat_mode" />
      </div>
      {current?.kind === "ai_image" ? (
        <div className="grid gap-5 sm:grid-cols-2">
          <FieldFrom common={common} param="video_fit_mode" />
          <FieldFrom common={common} param="image_motion" />
        </div>
      ) : null}
      {(current?.fields ?? []).map((f) => (
        <CatalogueField key={f.param} field={f} value={form[f.param]} onChange={(v) => set({ [f.param]: v })} idPrefix={idPrefix} />
      ))}

      <Advanced title={t("advanced")}>
        <div className="grid gap-5 sm:grid-cols-2">
          <FieldFrom common={common} param="video_transition_mode" />
          <FieldFrom common={common} param="video_clip_duration" />
          <FieldFrom common={common} param="video_clip_speed" />
          <FieldFrom common={common} param="video_count" />
          <FieldFrom common={common} param="n_threads" />
        </div>
        <p className="text-xs text-muted-foreground">{t("aspectsKept", { list: Object.values(ASPECT_KEY).map((key) => t(key)).join(" · ") })}</p>
        {notReady.length > 0 ? (
          <p className="text-xs text-muted-foreground">{t("notReadyKept", { list: notReady.map((s) => s.label).join(", ") })}</p>
        ) : null}
      </Advanced>
    </div>
  );
}
