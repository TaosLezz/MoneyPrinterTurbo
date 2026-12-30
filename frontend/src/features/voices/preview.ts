"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import type { MediaRef } from "@/components/ui/media";
import { usePreview, useVoiceJob, type VoiceOut } from "./api";
import { isConsentError, useConsentGate } from "./consent";
import { useT } from "@/i18n";
import { messages } from "./messages";

export type PreviewState = "idle" | "making" | "ready" | "failed";

/**
 * One preview at a time, shared by the Voices page and the VoicePicker. A voice that already has
 * a preview file plays at once. Cloud voices go through the consent gate first. The server keeps
 * the job, so a reload picks the result up again.
 */
export function useVoicePreview(sentence: string) {
  const t = useT(messages);
  const mutate = usePreview();
  const gate = useConsentGate();
  const [playingId, setPlayingId] = React.useState<string | null>(null);
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [directMedia, setDirectMedia] = React.useState<MediaRef | null>(null);
  const [directError, setDirectError] = React.useState<string | undefined>(undefined);
  const job = useVoiceJob(jobId);

  const jobDone = job.data?.state === "done" ? job.data.results?.[0] : undefined;
  const jobBad = job.data && ["failed", "cancelled", "interrupted"].includes(job.data.state) ? job.data.error || t("previewJobFailed") : undefined;
  const media = directMedia ?? jobDone?.media ?? null;
  const error = directError ?? jobBad ?? (job.data?.state === "done" && !jobDone?.media ? jobDone?.error || t("previewJobFailed") : undefined);
  const state: PreviewState = media ? "ready" : error ? "failed" : playingId ? "making" : "idle";

  const reset = React.useCallback(() => {
    setPlayingId(null);
    setJobId(null);
    setDirectMedia(null);
    setDirectError(undefined);
  }, []);

  // Plain functions: they are recreated each render, which keeps the consent retry pointing at current state.
  function start(v: VoiceOut, consent: boolean) {
    setPlayingId(v.id);
    setJobId(null);
    setDirectMedia(null);
    setDirectError(undefined);
    mutate.mutate(
      { voice_id: v.id, text: sentence, consent },
      {
        onSuccess: (out) => {
          if (out.state === "ready" && out.media) setDirectMedia(out.media);
          else if (out.job_id) setJobId(out.job_id);
        },
        onError: (err) => {
          if (isConsentError(err)) {
            // The server wants consent this session did not give: ask, then retry once.
            setPlayingId(null);
            gate.ask([v], sentence, t("actionListen"), (c) => start(v, c));
            return;
          }
          setDirectError(mutationErrorText(err));
        },
      },
    );
  }

  function play(v: VoiceOut) {
    if (playingId === v.id) {
      reset();
      return;
    }
    if (v.state !== "ready") {
      setPlayingId(v.id);
      setJobId(null);
      setDirectMedia(null);
      setDirectError(v.reason || t("notUsable"));
      return;
    }
    if (v.preview) {
      setPlayingId(v.id);
      setJobId(null);
      setDirectError(undefined);
      setDirectMedia(v.preview);
      return;
    }
    // Nothing is marked as playing until the person has agreed (cloud voices) or the call starts.
    gate.guard([v], sentence, t("actionListen"), (consent) => start(v, consent), reset);
  }

  return { playingId, state, media, error, play, stop: reset, gate };
}
