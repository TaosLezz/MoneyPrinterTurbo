"use client";

import { X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { InlineAlert } from "@/components/ui/states";
import { VoicePicker } from "@/features/voices/voice-picker";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import { uploadAsset } from "../api";
import { messages } from "../messages";
import { NarrationPreview } from "../narration";
import { Advanced, AUDIO_ACCEPT, FILE_INPUT_CLASS, FieldFrom, type StepCommon } from "./shared";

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
  const hasOwn = mode === "upload" || Boolean(form.custom_audio_file);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setUploadProblem(null);
    setUploadName(file.name);
    setProgress(0);
    const controller = new AbortController();
    try {
      const result = await uploadAsset("voiceover", file, controller.signal, (p) => setProgress(p.fraction));
      set({ custom_audio_file: result.id });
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
        onValueChange={(v) => set({ voice_mode: v })}
        fullWidth
        options={[
          { value: "tts", label: t("voiceModeTts") },
          { value: "upload", label: t("voiceModeUpload") },
          { value: "none", label: t("voiceModeNone") },
        ]}
      />

      {mode === "none" ? <p className="text-sm text-muted-foreground">{t("voiceModeNoneHelp")}</p> : null}

      {mode === "tts" ? (
        <Field id={`${idPrefix}-voice_name`} label={t("voiceLabel")}>
          {() => (
            <VoicePicker
              id={`${idPrefix}-voice`}
              label={t("voiceLabel")}
              value={String(form.voice_name ?? "") || null}
              onChange={(voiceId) => set({ voice_name: voiceId })}
              placeholder={t("voicePlaceholder")}
            />
          )}
        </Field>
      ) : null}

      {mode === "tts" ? <FieldFrom common={common} param="voice_volume" /> : null}

      {mode === "tts" ? (
        <NarrationPreview
          idPrefix={`${idPrefix}-voice`}
          inputs={{
            text: String(form.video_script || form.video_subject || ""),
            voice: String(form.voice_name ?? ""),
            rate: Number(form.voice_rate ?? 1),
            volume: Number(form.voice_volume ?? 1),
          }}
          paidConsent={common.consents?.find((c) => c.flag === "useapi_voice") ?? null}
          consentTicked={form.useapi_voice === true}
          onConsentChange={(on) => set({ useapi_voice: on })}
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
                set({ custom_audio_file: null });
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
