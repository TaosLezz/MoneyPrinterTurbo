"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Params } from "./state";
import { useEffect, useState } from "react";

import { AudioPlayer } from "@/components/ui/media";
import type { MediaRef } from "@/components/ui/media";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { InlineAlert } from "@/components/ui/states";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useT } from "@/i18n";
import { messages } from "./messages";

export type NarrationOut = components["schemas"]["NarrationOut"];
export type NarrationIn = components["schemas"]["NarrationIn"];

const ACTIVE = new Set(["queued", "running"]);

/** Starts a short narration (sample) as a background job. The server joins a double click into the same job. */
export function useStartNarration() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: NarrationIn) =>
      unwrap(api.POST("/api/v1/studio/classic/narration", { body })) as Promise<NarrationOut>,
  });
}

/** Polls the job while it runs; stops on its own when it is done, failed or cancelled. */
export function useNarrationJob(jobId: string | null) {
  return useQuery({
    enabled: jobId !== null,
    queryKey: ["create-sources", "narration", jobId ?? ""],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/classic/narration/{job_id}", { params: { path: { job_id: jobId ?? "" } }, signal })) as Promise<NarrationOut>,
    refetchInterval: (query) => (query.state.data && ACTIVE.has(query.state.data.state) ? 1500 : false),
    retry: false,
  });
}

export function useCancelNarration() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) =>
      unwrap(api.POST("/api/v1/studio/classic/narration/{job_id}/cancel", { params: { path: { job_id: jobId } } })) as Promise<NarrationOut>,
    onSuccess: (out) => queryClient.setQueryData(["create-sources", "narration", out.id], out),
  });
}

export type NarrationInputs = { text: string; voice: string; rate: number; volume: number };

/** The inputs a preview was made for. Any change makes the preview stale. */
export function narrationKey(input: NarrationInputs): string {
  return JSON.stringify([input.text, input.voice, input.rate, input.volume]);
}

export function narrationInputs(form: Params): NarrationInputs {
  return {
    text: String(form.video_script || form.video_subject || ""),
    voice: String(form.voice_name ?? ""),
    rate: Number(form.voice_rate ?? 1),
    volume: Number(form.voice_volume ?? 1),
  };
}

export function NarrationPreview({
  onDuration,
  inputs,
  settingsHref,
  idPrefix,
}: {
  onDuration: (result: { key: string; seconds: number }) => void;
  inputs: NarrationInputs;
  settingsHref?: string;
  idPrefix: string;
}) {
  const t = useT(messages);
  const start = useStartNarration();
  const cancel = useCancelNarration();
  const [run, setRun] = useState<{ jobId: string | null; key: string; out: NarrationOut | null } | null>(null);
  const job = useNarrationJob(run?.jobId ?? null);
  // The polled job answers for the run it was started for; before the first poll the start answer is shown.
  const current = job.data && run && job.data.id === run.jobId ? job.data : (run?.out ?? null);
  const key = narrationKey(inputs);
  const stale = run !== null && run.key !== key;
  const busy = current !== null && ACTIVE.has(current.state);
  const [problem, setProblem] = useState<string | null>(null);
  const [asked, setAsked] = useState(false);

  const empty = inputs.text.trim() === "";
  const body = { text: inputs.text, sample: true, voice_name: inputs.voice, voice_rate: inputs.rate, voice_volume: inputs.volume };
  // A preview has its own price signature. It never authorizes a full video.
  const consent = useQuery({
    queryKey: ["create-sources", "preview-consent", key],
    enabled: !empty && Boolean(inputs.voice),
    queryFn: ({ signal }) => unwrap(api.POST("/api/v1/studio/classic/narration/consents", { body: { ...body, consents: [] }, signal })),
    retry: false,
  });
  const paidConsent = consent.data?.[0];
  const [accepted, setAccepted] = useState<string | null>(null);
  const consentTicked = Boolean(paidConsent?.signature && accepted === paidConsent.signature);
  const needsConsent = !consent.isSuccess || (paidConsent && !consentTicked);
  const media: MediaRef | null =
    current?.state === "done" && current.media_url && !stale
      ? { url: current.media_url, download: current.media_url, kind: "audio", name: t("narrationSample"), mime: "audio/mpeg", duration: current.duration ?? null }
      : null;

  const seconds = media?.duration;
  useEffect(() => {
    if (seconds && seconds > 0 && seconds <= 3600) onDuration({ key, seconds });
  }, [seconds, key, onDuration]);

  const listen = () => {
    setProblem(null);
    setAsked(true);
    setAccepted(null);
    start.mutate(
      { ...body, consents: consentTicked && paidConsent ? [{ id: paidConsent.flag, signature: paidConsent.signature }] : [] },
      {
        onSuccess: (out) => setRun({ jobId: out.id || null, key, out }),
        onError: (error) => setProblem(mutationErrorText(error)),
      },
    );
  };

  return (
    <section aria-labelledby={`${idPrefix}-narration`} className="flex flex-col gap-3 border-t border-border pt-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-col">
          <h3 id={`${idPrefix}-narration`} className="text-sm font-medium text-secondary-foreground">{t("narrationTitle")}</h3>
          <p className="text-xs text-muted-foreground">{t("narrationHelp")}</p>
        </div>
        {busy ? (
          <Button variant="ghost" size="sm" loading={cancel.isPending} onClick={() => current && cancel.mutate(current.id)}>{t("narrationCancel")}</Button>
        ) : (
          <Button variant="secondary" size="sm" loading={start.isPending} disabled={empty || needsConsent || start.isPending} onClick={listen}>
            {t("narrationStart")}
          </Button>
        )}
      </div>

      {consent.isError ? (
        <InlineAlert tone="warning" title={t("checkFailed")}>
          <Button variant="ghost" size="sm" onClick={() => void consent.refetch()}>{t("retry")}</Button>
        </InlineAlert>
      ) : null}
      {paidConsent ? (
        <label className="flex items-start gap-2 text-sm">
          <Checkbox className="mt-0.5" checked={consentTicked} onCheckedChange={(on) => setAccepted(on ? paidConsent.signature : null)} aria-label={t("narrationConsent")} />
          <span>
            <span className="block">{t("narrationConsent")}</span>
            <span className="block text-xs text-muted-foreground">{paidConsent.cost || t("narrationConsentHelp")}</span>
          </span>
        </label>
      ) : null}

      {empty ? <p className="text-xs text-muted-foreground">{t("narrationEmpty")}</p> : null}
      {busy ? (
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {current?.state === "queued" ? t("narrationQueued") : t("narrationRunning")}
        </p>
      ) : null}
      {stale && current?.state === "done" ? (
        <InlineAlert tone="info" title={t("narrationStale")} />
      ) : null}
      {current?.state === "cancelled" && !stale ? <p className="text-sm text-muted-foreground">{t("narrationCancelled")}</p> : null}
      {(current?.state === "failed" || current?.state === "interrupted") && !stale ? (
        <InlineAlert tone="danger" title={t("narrationFailed")}>{current.error}{current.hint ? <span className="block">{current.hint}</span> : null}
          {settingsHref ? <a className="mt-1 inline-block text-accent underline underline-offset-4" href={settingsHref}>{t("narrationSettings")}</a> : null}
        </InlineAlert>
      ) : null}
      {problem ? <InlineAlert tone="danger" title={t("narrationFailed")}>{problem}</InlineAlert> : null}
      {seconds ? <p className="text-xs text-muted-foreground">{t("narrationDuration", { seconds })}</p> : null}
      {media ? <AudioPlayer key={media.url} media={media} variant="row" group="create-sources-narration" autoPlay={asked} onEnded={() => setAsked(false)} /> : null}
    </section>
  );
}
