"use client";

import { useState } from "react";

import { AudioPlayer } from "@/components/ui/media";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { InlineAlert } from "@/components/ui/states";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import { uploadAsset } from "../api";
import { messages } from "../messages";
import { AUDIO_ACCEPT, FILE_INPUT_CLASS, FieldFrom, fieldOf, type StepCommon } from "./shared";

export function StepMusic({ common, onOwnFile }: { common: StepCommon; onOwnFile: (id: string | null, media: { name: string; url: string; kind: string } | null) => void }) {
  const t = useT(messages);
  const { form, set, idPrefix } = common;
  const bgmType = String(form.bgm_type ?? "random");
  const [progress, setProgress] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // Options come from the catalogue (the same list the old page reads); nothing about providers is copied here.
  const typeField = fieldOf(common.catalogue, "bgm_type");
  const typeOptions = (typeField?.options ?? []).map((o) => ({ value: o.value === "" ? "none" : String(o.value), label: o.label }));
  const presetField = fieldOf(common.catalogue, "preset_song");
  const presetSong = String(form.preset_song ?? "");
  const presetUrl = presetSong ? `/api/v1/studio/songs/${encodeURIComponent(presetSong)}` : "";

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setProblem(null);
    setProgress(0);
    try {
      const result = await uploadAsset("bgm", file, new AbortController().signal, (p) => setProgress(p.fraction));
      set({ bgm_file: result.id, bgm_type: "custom" });
      onOwnFile(result.id, { name: result.original_name, url: result.media?.url ?? "", kind: result.media?.kind ?? "file" });
    } catch (error) {
      setProblem(asApiError(error).message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <label htmlFor={`${idPrefix}-bgm_type`} className="text-sm font-medium">{t("musicLabel")}</label>
        <Select
          id={`${idPrefix}-bgm_type`}
          value={bgmType === "" ? "none" : bgmType}
          onValueChange={(v) => set({ bgm_type: v === "none" ? "" : v })}
          options={
            typeOptions.length > 0
              ? typeOptions
              : [
                  { value: "random", label: t("musicRandom") },
                  { value: "custom", label: t("musicOwn") },
                  { value: "none", label: t("musicNone") },
                ]
          }
        />
      </div>

      {bgmType === "custom" ? (
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-2 text-sm">
            <span className="font-medium text-secondary-foreground">{t("musicUpload")}</span>
            <input type="file" accept={AUDIO_ACCEPT} className={FILE_INPUT_CLASS} onChange={(e) => void pick(e.target.files?.[0])} />
          </label>
          {progress !== null ? <progress className="h-1.5 w-full" value={progress} max={1} aria-label={t("musicUploading")} /> : null}
          {form.bgm_file ? <p className="text-sm text-muted-foreground">{t("musicHasFile")}</p> : null}
          {problem ? <InlineAlert tone="danger" title={t("musicFailedTitle")}>{problem}</InlineAlert> : null}
        </div>
      ) : null}

      {bgmType === "preset" && presetField ? (
        <div className="flex flex-col gap-3">
          <Field id={`${idPrefix}-preset_song`} label={presetField.label} hint={presetField.help || undefined}>
            {({ id, describedBy }) => (
              <Select
                id={id}
                aria-describedby={describedBy}
                value={presetSong}
                options={(presetField.options ?? []).map((o) => ({ value: String(o.value), label: o.label }))}
                onValueChange={(v) => set({ preset_song: v })}
              />
            )}
          </Field>
          {presetUrl ? (
            <AudioPlayer media={{ url: presetUrl, download: presetUrl, kind: "audio", name: presetSong, mime: "audio/mpeg" }} variant="row" group="create-sources-music" />
          ) : null}
        </div>
      ) : null}

      {bgmType === "sonilo" ? (
        <Field id={`${idPrefix}-sonilo_bgm_prompt`} label={t("musicSoniloLabel")} hint={t("musicPaidHint")}>
          {({ id, describedBy }) => (
            <Textarea id={id} aria-describedby={describedBy} rows={3} value={String(form.sonilo_bgm_prompt ?? "")} onChange={(e) => set({ sonilo_bgm_prompt: e.target.value })} />
          )}
        </Field>
      ) : null}

      {bgmType === "useapi" ? <FieldFrom common={common} param="useapi_music_model" /> : null}
      {bgmType === "useapi" || bgmType === "elevenlabs" ? (
        <Field id={`${idPrefix}-video_music_prompt`} label={t("musicPromptLabel")} hint={t("musicPaidHint")}>
          {({ id, describedBy }) => (
            <Textarea id={id} aria-describedby={describedBy} rows={3} value={String(form.video_music_prompt ?? "")} onChange={(e) => set({ video_music_prompt: e.target.value })} />
          )}
        </Field>
      ) : null}

      <FieldFrom common={common} param="bgm_volume" />
    </div>
  );
}
