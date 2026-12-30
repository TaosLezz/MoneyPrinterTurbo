"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { InlineAlert } from "@/components/ui/states";
import { Select } from "@/components/ui/select";
import { useAllVoices } from "@/features/voices/api";
import { usePreferences } from "@/stores/preferences";
import { estimateNarration } from "../duration";
import { VoicePicker } from "@/features/voices/voice-picker";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import { uploadAsset, useVoxcpmTranscript } from "../api";
import { messages } from "../messages";
import { NarrationPreview, narrationInputs } from "../narration";
import { Advanced, AUDIO_ACCEPT, FILE_INPUT_CLASS, FieldFrom, GenericField, type StepCommon } from "./shared";

/** The own fields of the chosen voice's provider (VoxCPM reference, Kling emotion…), from the catalogue's tts list. */
function ProviderFields({ common, provider }: { common: StepCommon; provider: string }) {
  const t = useT(messages);
  const transcript = useVoxcpmTranscript();
  const entry = (common.catalogue?.tts ?? []).find((e) => e.id === provider);
  if (!entry) return null;
  const fields = (entry.fields ?? []).filter((f) => f.param !== "voice_rate");
  if (fields.length === 0 && (entry.ready || !entry.missing)) return null; // nothing to show: no empty block
  const reference = String((common.form.voxcpm_separate_prompt ? common.form.voxcpm_prompt_upload : common.form.voxcpm_reference_upload) ?? "");
  return (
    <div className="flex flex-col gap-5 border-t border-border pt-5">
      {!entry.ready && entry.missing ? (
        <p className="text-xs text-muted-foreground">
          {entry.missing}{" "}
          <Link className="text-accent underline underline-offset-4" href={entry.settings_link || "/settings/voice"}>{t("sourceOpenSettings")}</Link>
        </p>
      ) : null}
      {fields.map((f) => (
        <GenericField key={f.param} common={common} field={f} />
      ))}
      {common.form.voxcpm_high_fidelity && reference && fields.some((f) => f.param === "voxcpm_prompt_text") ? (
        <div className="flex flex-col gap-2">
          <div>
            <Button
              variant="ghost"
              size="sm"
              loading={transcript.isPending}
              disabled={transcript.isPending}
              onClick={() =>
                transcript.mutate(reference, {
                  onSuccess: (out) => {
                    common.set({ voxcpm_prompt_text: out.text });
                  },
                })
              }
            >
              {t("transcriptFetch")}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">{t("transcriptNote")}</p>
          {transcript.isError ? <p role="alert" className="text-xs text-danger">{mutationErrorText(transcript.error)}</p> : null}
        </div>
      ) : null}
    </div>
  );
}

/** Voice settings for a voice; a provider-qualified name ("provider:voice") opens its own section. */
function voiceSettingsHref(voice: string): string {
  const provider = voice.includes(":") ? voice.split(":")[0] : "";
  return provider ? `/settings/voice?provider=${encodeURIComponent(provider)}` : "/settings/voice";
}

export function StepVoice({ common, onOwnFile }: { common: StepCommon; onOwnFile: (id: string | null, media: { name: string; url: string; kind: string } | null) => void }) {
  const t = useT(messages);
  const { form, set, idPrefix } = common;
  const [uploadName, setUploadName] = useState<string | null>(null);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const mode = String(form.voice_mode ?? "tts");
  const voices = useAllVoices();
  const items = voices.data?.items ?? [];
  const selected = items.find((v) => v.id === form.voice_name);
  const [filter, setFilter] = useState("");
  const services = Array.from(new Set([
    ...(common.catalogue?.tts ?? []).map((entry) => entry.label),
    ...items.map((v) => v.provider),
  ]));
  const service = filter || selected?.provider || "*";
  const locale = usePreferences((state) => state.locale);
  const estimate = estimateNarration(String(form.video_script ?? ""), Number(form.voice_rate));
  const time = estimate?.map((n) => n.toLocaleString(locale)).join("–");
  const hasOwn = Boolean(form.custom_audio_file);
  // The provider of the chosen voice ("provider:voice") owns its extra fields.
  const provider = common.catalogue?.tts.find((entry) => entry.label === service)?.id
    ?? (String(form.voice_name ?? "").includes(":") ? String(form.voice_name).split(":")[0] : "");

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setUploadProblem(null);
    setUploadName(file.name);
    setProgress(0);
    const controller = new AbortController();
    try {
      const result = await uploadAsset("voiceover", file, controller.signal, (p) => setProgress(p.fraction));
      set({ custom_audio_file: result.id, voice_mode: "upload" });
      onOwnFile(result.id, { name: result.original_name, url: result.media?.url ?? "", kind: result.media?.kind ?? "file" });
    } catch (error) {
      setUploadProblem(asApiError(error).message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <SegmentedControl
        label={t("voiceModeLabel")}
        value={mode}
        size="sm"
        onValueChange={(v) => set({ voice_mode: v, custom_audio_file: v === "upload" ? form.custom_audio_file : null })}
        fullWidth
        options={[
          { value: "tts", label: t("voiceModeTts") },
          { value: "upload", label: t("voiceModeUpload") },
          { value: "none", label: t("voiceModeNone") },
        ]}
      />

      {mode === "none" ? <p className="text-sm text-muted-foreground">{t("voiceModeNoneHelp")}</p> : null}

      {mode === "tts" ? (
        <div className="flex flex-col gap-4">
          {services.length > 1 ? (
            <Field id={`${idPrefix}-voice-service`} label={t("voiceService")}>
              {({ id }) => (
                <Select id={id} value={service}
                  options={[{ value: "*", label: t("allVoices") }, ...services.map((value) => ({ value, label: value }))]}
                  onValueChange={(value) => {
                    const memory = new Map(common.voiceMemory);
                    if (selected) memory.set(selected.provider, selected.id);
                    common.setVoiceMemory(memory);
                    setFilter(value);
                    if (value !== "*") {
                      const last = items.find((v) => v.provider === value && v.id === memory.get(value));
                      set({ voice_name: last?.state === "ready" ? last.id : "" });
                    }
                  }} />
              )}
            </Field>
          ) : null}
          <Field id={`${idPrefix}-voice_name`} label={t("voiceLabel")}>
            {() => (
              <VoicePicker
                id={`${idPrefix}-voice_name`}
                label={t("voiceLabel")}
                value={String(form.voice_name ?? "") || null}
                scope={{ provider: service === "*" ? undefined : service }}
                onChange={(voiceId, voice) => {
                  setFilter(voice.provider);
                  set({ voice_name: voiceId });
                }}
                placeholder={t("voicePlaceholder")}
              />
            )}
          </Field>
          {time ? (
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {t("estimate")} <span className="tabular-nums">{t("estimateSeconds", { time })}</span>
            </p>
          ) : null}
        </div>
      ) : null}

      {mode !== "none" ? <FieldFrom common={common} param="voice_volume" /> : null}

      {mode === "tts" && provider ? <ProviderFields common={common} provider={provider} /> : null}

      {mode === "tts" ? (
        <NarrationPreview
          idPrefix={`${idPrefix}-voice`}
          inputs={narrationInputs(form)}
          onDuration={common.onDuration}
          settingsHref={voiceSettingsHref(String(form.voice_name ?? ""))}
        />
      ) : null}

      {mode !== "none" ? (
        <Advanced title={t("voiceOwnAdvanced")}>
          <label className="flex flex-col gap-2 text-sm">
            <span className="font-medium text-secondary-foreground">{t("voiceOwnLabel")}</span>
            <input type="file" accept={AUDIO_ACCEPT} className={FILE_INPUT_CLASS} onChange={(e) => void pick(e.target.files?.[0])} />
          </label>
          {progress !== null ? (
            <div className="flex items-center gap-3 text-sm">
              <span className="min-w-0 flex-1 truncate">{t("voiceOwnUploading", { name: uploadName ?? "" })}</span>
              <progress className="h-1.5 w-32" value={progress} max={1} aria-label={t("voiceOwnUploading", { name: uploadName ?? "" })} />
            </div>
          ) : null}
          {hasOwn ? (
            <div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  set({ custom_audio_file: null, voice_mode: "tts" });
                  onOwnFile(null, null);
                }}
              >
                <X aria-hidden className="size-4" />
                {t("voiceOwnRemove")}
              </Button>
            </div>
          ) : null}
          {uploadProblem ? <InlineAlert tone="danger" title={t("uploadFailed")}>{uploadProblem}</InlineAlert> : null}
          {mode === "tts" ? <FieldFrom common={common} param="voice_rate" /> : null}
        </Advanced>
      ) : null}
    </div>
  );
}
