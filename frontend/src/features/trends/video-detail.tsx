"use client";
import { mutationErrorText } from "@/features/mutation-error";
import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { AudioPlayer, Badge, Button, Checkbox, Field, InlineAlert, Label, NumberField, Select, Skeleton, Textarea, ErrorState } from "@/components/ui";
import { useT } from "@/i18n";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { cn } from "@/lib/utils/cn";
import { messages } from "./messages";
import { JobLine } from "./job-line";
import {
  nextStep, offsetOutOfRange, reachesSaveRule, segmentsOverlap, formatDateVi, formatViews, LIMITS, type NextStep,
} from "./logic";
import {
  useRevealTakes, FINAL_JOB_STATES, useStartEnroll, useStartEvaluate, useStartSeparate, useTrendDetail, useTrendJob, useUseVoice,
  type ReadyOut, type TakeOut,
} from "./api";

type Draft = {
  start: number; duration: number; other: number; length: number;
  prompt: string; text: string; genre: string;
};
const EMPTY_DRAFT: Draft = { start: 0, duration: 5, other: 6, length: 5, prompt: "", text: "", genre: "Tổng hợp" };

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return ["start", "duration", "other", "length"].every((k) => typeof v[k] === "number")
    && typeof v.prompt === "string" && typeof v.text === "string" && typeof v.genre === "string";
}

export function VideoDetail({ videoId, ready }: { videoId: string; ready: ReadyOut | undefined }) {
  const t = useT(messages);
  const qc = useQueryClient();
  const detail = useTrendDetail(videoId);
  const [rights, setRights] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string>("");
  const draft = useLocalDraft<Draft>({ key: "trends.evaluate", version: 1, initial: EMPTY_DRAFT, validate: isDraft });
  const job = useTrendJob(jobId ?? detail.data?.job?.job_id ?? null);
  const separate = useStartSeparate(videoId);
  const evaluate = useStartEvaluate(videoId);
  const enroll = useStartEnroll(videoId);
  const use = useUseVoice(videoId);
  const reveal = useRevealTakes(videoId);

  const finished = job.data && FINAL_JOB_STATES.includes(job.data.state);
  useEffect(() => {
    if (finished) {
      void qc.invalidateQueries({ queryKey: ["trends"] });
    }
  }, [finished, qc]);

  if (detail.isPending) {
    return <div className="flex flex-col gap-3" aria-busy="true" aria-label={t("listLoading")}><Skeleton className="h-8 w-2/3" /><Skeleton className="h-24 w-full" /><Skeleton className="h-40 w-full" /></div>;
  }
  if (detail.isError || !detail.data) {
    return <ErrorState title={t("detailError")} hint={t("detailErrorHint")} retryLabel={t("retry")} onRetry={() => void detail.refetch()} />;
  }

  const video = detail.data.video;
  const step = nextStep(video.state);
  const busy = Boolean(job.data && !finished) || separate.isPending || evaluate.isPending || enroll.isPending;
  const gpuOff = ready !== undefined && !ready.ok;
  const takes: TakeOut[] = detail.data.takes ?? [];
  const rangeError = (["start", "duration", "other", "length"] as const).some((k) => offsetOutOfRange(k, draft.value[k]));
  const overlap = !rangeError && segmentsOverlap(draft.value);

  const start = (fn: () => void) => { setActionError(""); fn(); };
  const onDone = (data: { job_id: string }) => setJobId(data.job_id);
  const onFail = (error: unknown) => setActionError(mutationErrorText(error));

  const stepTitle: Record<NextStep, string> = {
    separate: t("stepSeparate"), evaluate: t("stepEvaluate"), enroll: t("stepEnroll"), use: t("stepUse"),
  };
  const stepHint: Record<NextStep, string> = {
    separate: t("stepSeparateHint"), evaluate: t("stepEvaluateHint"), enroll: t("stepEnrollHint"), use: t("stepUseHint"),
  };
  const needsGpu = step === "separate" || step === "evaluate";
  const idx = ["separate", "evaluate", "enroll", "use"].indexOf(step);
  const flow = [
    { key: "pick", n: 1, title: t("stepPick"), state: "done" as const },
    { key: "separate", n: 2, title: t("stepSeparate"), state: idx > 0 ? "done" as const : idx === 0 ? "current" as const : "todo" as const },
    { key: "evaluate", n: 3, title: t("stepEvaluate"), state: idx > 1 ? "done" as const : idx === 1 ? "current" as const : "todo" as const },
    { key: "save", n: 4, title: t("stepSave"), state: idx >= 2 ? "current" as const : "todo" as const },
  ];
  const stepDisabled = busy || !rights || (needsGpu && gpuOff) || (step === "evaluate" && (rangeError || overlap));

  return (
    <article className="flex min-w-0 flex-col gap-8" aria-labelledby="trend-title">
      <header className="flex flex-col gap-2">
        <h2 id="trend-title" className="text-lg font-semibold text-foreground">{video.title}</h2>
        <p className="text-sm text-muted-foreground">
          {video.channel} · {t("views", { count: formatViews(video.view_count) })} · {formatDateVi(video.upload_date)}
        </p>
        <a
          href={`https://www.youtube.com/watch?v=${video.id}`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex w-fit items-center text-sm text-accent underline-offset-4 hover:underline min-h-10"
        >
          {t("watchOnYouTube")}
        </a>
      </header>

      <section aria-labelledby="trend-next" className="flex flex-col gap-3 border-t border-border pt-6">
        <h3 id="trend-next" className="text-sm font-medium text-foreground">{t("nextTitle")}</h3>
        {/* Four steps: finished steps collapse to one line, the current one shows its controls below. */}
        <ol aria-label={t("nextTitle")} className="flex flex-col gap-1.5">
          {flow.map((f) => (
            <li key={f.key} aria-current={f.state === "current" ? "step" : undefined} className={cn("flex items-center gap-2 text-sm", f.state === "current" ? "font-medium text-foreground" : f.state === "done" ? "text-secondary-foreground" : "text-muted-foreground")}>
              {f.state === "done" ? <Check className="size-4 text-success" aria-hidden /> : <span className="w-4 text-center font-mono text-xs tabular-nums" aria-hidden>{f.n}</span>}
              <span>{f.title}</span>
              {f.state === "done" ? <span className="text-xs text-muted-foreground">{t("stepFinished")}</span> : null}
            </li>
          ))}
        </ol>
        {step === "use" && detail.data.approved ? (
          <div className="flex flex-col gap-2 text-sm">
            <p className="text-foreground">{t("savedAs", { genre: detail.data.approved.genre })}</p>
            {detail.data.approved.similarity != null ? (
              <p className="text-secondary-foreground">
                {t("similarityLabel")}: {detail.data.approved.similarity.toFixed(4)} · {reachesSaveRule(detail.data.approved.similarity) ? t("reachesRule") : t("belowRule")}
              </p>
            ) : null}
          </div>
        ) : null}
        <p className="text-sm text-secondary-foreground">{stepHint[step]}</p>

        {step !== "use" ? (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-2">
              <Checkbox id="trend-rights" checked={rights} onCheckedChange={(v) => setRights(v === true)} aria-describedby="trend-rights-hint" />
              <div className="flex flex-col gap-0.5">
                <Label htmlFor="trend-rights">{t("rights")}</Label>
                <span id="trend-rights-hint" className="text-xs text-muted-foreground">{t("rightsHint")}</span>
              </div>
            </div>
            {needsGpu && gpuOff ? <InlineAlert tone="warning" title={ready?.reason ?? ""}>{ready?.action ?? ""}</InlineAlert> : null}
          </div>
        ) : null}

        {step === "separate" ? (
          <Button
            variant="primary"
            className="w-fit"
            disabled={stepDisabled}
            loading={separate.isPending}
            onClick={() => start(() => separate.mutate(rights, { onSuccess: onDone, onError: onFail }))}
          >
            {stepTitle.separate}
          </Button>
        ) : null}

        {step === "evaluate" ? (
          <form
            className="flex flex-col gap-5"
            onSubmit={(e) => {
              e.preventDefault();
              if (stepDisabled) return;
              const d = draft.value;
              start(() => evaluate.mutate({ rights, ...d }, { onSuccess: onDone, onError: onFail }));
            }}
          >
            <fieldset className="flex flex-col gap-3">
              <legend className="text-sm font-medium text-foreground">{t("offsetsTitle")}</legend>
              <p className="text-xs text-muted-foreground">{t("offsetsHelp")}</p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {([
                  ["start", t("offsetRefStart")], ["duration", t("offsetRefDuration")],
                  ["other", t("offsetOtherStart")], ["length", t("offsetOtherDuration")],
                ] as const).map(([field, label]) => (
                  <Field key={field} id={`trend-${field}`} label={label} error={offsetOutOfRange(field, draft.value[field]) ? `${LIMITS[field][0]} - ${LIMITS[field][1]}` : undefined}>
                    {({ id, describedBy, invalid }) => (
                      <NumberField
                        id={id}
                        aria-describedby={describedBy}
                        invalid={invalid}
                        value={draft.value[field]}
                        min={LIMITS[field][0]}
                        max={LIMITS[field][1]}
                        step={0.01}
                        precision={2}
                        unit="s"
                        onValueChange={(v) => draft.set((d) => ({ ...d, [field]: v ?? 0 }))}
                      />
                    )}
                  </Field>
                ))}
              </div>
              {overlap ? <p className="text-xs text-danger">{t("overlap")}</p> : null}
            </fieldset>
            <Field id="trend-prompt" label={t("promptLabel")} hint={t("promptHint")}>
              {({ id, describedBy }) => (
                <Textarea id={id} aria-describedby={describedBy} maxLength={400} rows={2} value={draft.value.prompt}
                  onChange={(e) => draft.set((d) => ({ ...d, prompt: e.target.value }))} />
              )}
            </Field>
            <Field id="trend-text" label={t("textLabel")} hint={t("textHint")}>
              {({ id, describedBy }) => (
                <Textarea id={id} aria-describedby={describedBy} maxLength={400} rows={2} value={draft.value.text}
                  onChange={(e) => draft.set((d) => ({ ...d, text: e.target.value }))} />
              )}
            </Field>
            <Button type="submit" variant="primary" className="w-fit" disabled={stepDisabled} loading={evaluate.isPending}>
              {stepTitle.evaluate}
            </Button>
          </form>
        ) : null}

        {step === "enroll" ? (
          <div className="flex flex-col gap-3">
            <Field id="trend-genre" label={t("genreLabel")} hint={t("genreHint")}>
              {({ id, describedBy, invalid }) => (
                <Select id={id} aria-describedby={describedBy} invalid={invalid} className="max-w-xs"
                  value={draft.value.genre} onValueChange={(v) => draft.set((d) => ({ ...d, genre: v }))}
                  options={detail.data.genres.map((g) => ({ value: g, label: g }))} />
              )}
            </Field>
            <Button variant="primary" className="w-fit" disabled={stepDisabled} loading={enroll.isPending}
              onClick={() => start(() => enroll.mutate({ rights, genre: draft.value.genre }, { onSuccess: onDone, onError: onFail }))}>
              {stepTitle.enroll}
            </Button>
          </div>
        ) : null}

        {step === "use" ? (
          <div className="flex flex-col gap-3">
            <Button variant="primary" className="w-fit" disabled={busy} loading={use.isPending} onClick={() => use.mutate(undefined, { onError: onFail })}>
              {stepTitle.use}
            </Button>
            {use.isSuccess ? <p role="status" className="text-sm text-secondary-foreground">{t("useDone")}</p> : null}
          </div>
        ) : null}

        <JobLine job={job.data} />
        {actionError ? <InlineAlert tone="danger">{actionError}</InlineAlert> : null}
      </section>

      {detail.data.isolated ? (
        <section aria-labelledby="trend-isolated" className="flex flex-col gap-2 border-t border-border pt-6">
          <h3 id="trend-isolated" className="text-sm font-medium text-foreground">{t("isolated")}</h3>
          <AudioPlayer media={detail.data.isolated} variant="full" />
        </section>
      ) : null}

      {detail.data.original ? (
        <section aria-labelledby="trend-original" className="flex flex-col gap-2">
          <h3 id="trend-original" className="text-sm font-medium text-foreground">{t("original")}</h3>
          <AudioPlayer media={detail.data.original} variant="row" />
          {detail.data.original_asr ? <p className="text-sm text-secondary-foreground">{t("heard")}: {detail.data.original_asr}</p> : null}
        </section>
      ) : null}

      {takes.length > 0 ? (
        <section aria-labelledby="trend-takes" className="flex flex-col gap-4 border-t border-border pt-6">
          <h3 id="trend-takes" className="text-sm font-medium text-foreground">{t("takesTitle")}</h3>
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">{t("compareText")}</summary>
            <p className="my-2">{t("textLabel")} · {detail.data.text}</p>
            {detail.data.original_asr && <p>{t("original")} · {detail.data.original_asr}</p>}
            {takes.map((take, index) => (
              <p key={index} className="mt-2">
                {t("takeLabel", { n: index + 1 })} · {take.errors > 0
                  ? <mark className="bg-transparent text-warning">{take.heard} ({t("weakLine")})</mark>
                  : take.heard}
              </p>
            ))}
          </details>
          {detail.data.can_reveal && (
            <Button variant="secondary" className="w-fit" loading={reveal.isPending}
              onClick={() => { setActionError(""); reveal.mutate(undefined, { onError: onFail }); }}>
              {t("folder")}
            </Button>
          )}
          <ol className="flex flex-col gap-4">
            {takes.map((take, index) => (
              <li key={`${index}-${take.similarity}`} className="flex flex-col gap-2">
                <div className="flex items-center gap-2 text-sm">
                  <span className="font-medium text-foreground">{t("takeLabel", { n: index + 1 })}</span>
                  {index === 0 ? <Badge>{t("bestTake")}</Badge> : null}
                </div>
                {take.media ? <AudioPlayer media={take.media} variant="row" /> : null}
                {take.errors > 0 && <p className="text-sm text-warning">{t("weakLine")}</p>}
                <details className="space-y-2">
                  <summary className="cursor-pointer text-sm">{t("report")} · {t("takeLabel", { n: index + 1 })}</summary>
                  <p className="text-xs text-muted-foreground">
                    {t("metricsLine", { rate: take.metrics.rate ?? "-", db: take.metrics.db ?? "-", pauses: take.metrics.pauses ?? "-", errors: take.errors })}
                  </p>
                  <p className="text-xs text-secondary-foreground">
                    {t("similarityLabel")}: {take.similarity.toFixed(4)} · {reachesSaveRule(take.similarity) ? t("reachesRule") : t("belowRule")}
                  </p>
                  <p className="text-sm text-secondary-foreground">{t("heard")}: {take.heard}</p>
                </details>
              </li>
            ))}
          </ol>
          <p className="text-xs text-muted-foreground">{t("similarityHelp")} {t("f5Licence")}</p>
        </section>
      ) : null}
    </article>
  );
}
