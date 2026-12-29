"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Film, Upload } from "lucide-react";

import { Page, PageWorkspace } from "@/components/layout/page";
import { Button, buttonVariants, Disclosure, EmptyState, ErrorState, InlineAlert, Label, SegmentedControl, Select, Skeleton } from "@/components/ui";
import { FileDrop, JobProgress, Thumbnail, VideoPlayer, type MediaRef, type VideoPlayerHandle } from "@/components/ui/media";
import { useCancelJob, useJob } from "@/lib/api/jobs";
import { uploadFile, type UploadProgress } from "@/lib/upload";
import { useT } from "@/i18n";
import {
  exportHref,
  localOf,
  useAnalysisHistory,
  useAnalysisOptions,
  useAnalysisRun,
  useStartAnalysis,
  type AnalysisReport,
  type AnalysisRun,
  type Job,
} from "./api";
import { bytesText, clock, dbfs, errorText, fileProblem, hintOf, LIMIT_BYTES, newKey, seconds, whenText } from "./logic";
import { messages } from "./messages";

type Source = "library" | "upload";
type Uploaded = { id: string; media: MediaRef; name: string };
type T = ReturnType<typeof useT<keyof typeof messages.vi>>;

const FILE_RULES = { accept: [".mp4"], maxBytes: LIMIT_BYTES };
const ACTIVE = ["queued", "running"];

export function AnalysisPage() {
  const t = useT(messages);
  const options = useAnalysisOptions();
  const history = useAnalysisHistory();
  const queryClient = useQueryClient();
  const [source, setSource] = React.useState<Source>("library");
  const [chosen, setChosen] = React.useState<string | null>(null);
  const [uploaded, setUploaded] = React.useState<Uploaded | null>(null);
  const [runId, setRunId] = React.useState<string | null>(null);
  const [viewLocal, setViewLocal] = React.useState<string | null>(null);
  const [formError, setFormError] = React.useState<string | null>(null);
  const player = React.useRef<VideoPlayerHandle | null>(null);

  const start = useStartAnalysis();
  const job = useJob(runId);
  const cancel = useCancelJob();
  const local = runId ? localOf(runId) : viewLocal;
  const finishedNow = job.data?.state === "done";
  const run = useAnalysisRun(local, Boolean(viewLocal) || finishedNow);
  const running = job.data && ACTIVE.includes(job.data.state) ? job.data : null;
  const failed = job.data && ["failed", "interrupted", "cancelled"].includes(job.data.state) ? job.data : null;

  const videos = options.data?.local_videos ?? [];
  // The first library video is the default until the person picks another one.
  const name = chosen ?? videos[0]?.name ?? null;
  // Until there is a report, the right side shows the film that will be read.
  const sample = source === "library" ? (videos.find((v) => v.name === name)?.video ?? null) : (uploaded?.media ?? null);

  React.useEffect(() => {
    if (finishedNow) void queryClient.invalidateQueries({ queryKey: ["analysis", "history"] });
  }, [finishedNow, queryClient]);

  const ready = options.data;
  const blocked = (ready?.readiness ?? []).filter((c) => !c.ok);
  const canStart = source === "library" ? Boolean(name) : Boolean(uploaded);
  const busy = start.isPending || Boolean(running);

  function onAnalyse() {
    setFormError(null);
    if (!ready?.can_run) return;
    if (source === "library" && !name) return setFormError(t("chooseVideo"));
    if (source === "upload" && !uploaded) return setFormError(t("chooseUpload"));
    start.mutate(
      source === "library"
        ? { kind: "local", name, upload_id: null, idempotency_key: newKey("analysis") }
        : { kind: "upload", name: null, upload_id: uploaded?.id ?? null, idempotency_key: newKey("analysis") },
      { onSuccess: (j: Job) => { setRunId(j.id); setViewLocal(null); } },
    );
  }

  const report: AnalysisReport | null = (finishedNow || viewLocal) && run.data?.report ? run.data.report : null;
  const shownRun: AnalysisRun | undefined = report ? run.data : undefined;

  return (
    <PageWorkspace>
      <Page width="wide" intro={t("intro")} className="pb-24">
        <div className="grid gap-8 lg:grid-cols-[minmax(0,400px)_minmax(0,1fr)] xl:gap-12">
          <section aria-label={t("sourceLabel")} className="flex min-w-0 flex-col gap-6">
            <SegmentedControl
              label={t("sourceLabel")}
              value={source}
              onValueChange={(v) => { setSource(v as Source); setFormError(null); }}
              options={[
                { value: "library", label: t("fromLibrary") },
                { value: "upload", label: t("fromUpload") },
              ]}
              fullWidth
            />

            {options.isError ? (
              <ErrorState title={t("optionsError")} cause={errorText(options.error, t("genericError"))} onRetry={() => void options.refetch()} />
            ) : null}
            {source === "library" ? (
              options.isLoading ? <Skeleton className="h-10 w-full" /> : videos.length === 0 ? (
                <EmptyState
                  icon={<Film className="size-5" aria-hidden />}
                  title={t("emptyTitle")}
                  description={t("emptyDesc")}
                  action={<Button variant="secondary" size="sm" onClick={() => setSource("upload")} icon={<Upload className="size-4" aria-hidden />}>{t("uploadAction")}</Button>}
                />
              ) : (
                <div className="flex flex-col gap-2">
                  <Label htmlFor="analysis-video">{t("videoLabel")}</Label>
                  <Select
                    id="analysis-video"
                    value={name ?? undefined}
                    onValueChange={setChosen}
                    options={videos.map((v) => ({ value: v.name, label: v.name, description: bytesText(v.size) }))}
                  />
                </div>
              )
            ) : (
              <div className="flex flex-col gap-2">
                <Label>{t("uploadLabel")}</Label>
                <FileDrop
                  label={t("chooseMp4")}
                  rules={FILE_RULES}
                  hint={t("uploadHint")}
                  value={uploaded?.media ?? null}
                  upload={async (file, opts) => {
                    const problem = fileProblem(file, t);
                    if (problem) throw new Error(problem);
                    const record = await uploadFile<{ id: string; media: MediaRef; original_name: string }>(
                      "/api/v1/studio/uploads/sample_video",
                      file,
                      { field: "file", signal: opts.signal, onProgress: (p: UploadProgress) => opts.onProgress({ fraction: p.fraction }) },
                    );
                    setUploaded({ id: record.id, media: record.media, name: record.original_name });
                    return record.media;
                  }}
                />
              </div>
            )}

            <div className="flex flex-col gap-3 pt-2">
              {blocked.length > 0 ? <InlineAlert tone="warning" title={ready?.blocked_reason}>{blocked[0]?.action}</InlineAlert> : null}
              {formError ? <InlineAlert tone="danger">{formError}</InlineAlert> : null}
              <Button variant="primary" size="lg" onClick={onAnalyse} disabled={!ready?.can_run || !canStart || busy} loading={start.isPending}>
                {t("analyse")}
              </Button>
              <p className="text-xs leading-5 text-muted-foreground">{t("footnote")}</p>
              {start.error ? <InlineAlert tone="danger" title={errorText(start.error, t("genericError"))}>{hintOf(start.error)}</InlineAlert> : null}
            </div>

            <Disclosure title={t("limitsTitle")} description={t("limitsDesc")}>
              <div className="flex flex-col gap-2 pt-2 text-sm leading-6 text-muted-foreground">
                <p>{t("limitsOne")}</p>
                <p>{t("limitsTwo")}</p>
              </div>
            </Disclosure>
          </section>

          <section aria-label={t("reportHeading")} className="flex min-w-0 flex-col gap-8">
            <h2 className="text-base font-medium text-foreground">{report || running || failed || !sample ? t("reportHeading") : t("sampleHeading")}</h2>
            {running ? (
              <div className="flex flex-col gap-4">
                <JobProgress job={running} />
                <div><Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(running.id)}>{t("stop")}</Button></div>
              </div>
            ) : null}
            {failed ? (
              <ErrorState title={failed.state === "cancelled" ? t("cancelled") : t("failed")} cause={failed.problem?.message} hint={failed.problem?.hint} onRetry={onAnalyse} />
            ) : null}
            {report && shownRun ? <Report t={t} report={report} run={shownRun} local={localOf(shownRun.job.id)} player={player} /> : null}
            {!running && !failed && !report && sample ? (
              <div className="flex flex-col gap-3">
                <VideoPlayer key={sample.url} media={sample} label={t("sampleHeading")} className="max-w-2xl" />
                <p className="max-w-2xl text-sm text-muted-foreground">{t("reportEmptyDesc")}</p>
              </div>
            ) : null}
            {!running && !failed && !report && !sample ? (
              <EmptyState icon={<Film className="size-5" aria-hidden />} title={t("reportEmptyTitle")} description={t("reportEmptyDesc")} />
            ) : null}

            <section aria-labelledby="analysis-history" className="flex flex-col gap-3 border-t border-border pt-6">
              <h2 id="analysis-history" className="text-base font-medium text-foreground">{t("historyHeading")}</h2>
              {history.isLoading ? <Skeleton className="h-16 w-full" /> : null}
              {history.data && history.data.length === 0 ? <p className="text-sm text-muted-foreground">{t("historyEmpty")}</p> : null}
              {history.data && history.data.length > 0 ? (
                <ul className="flex flex-col divide-y divide-border border-y border-border">
                  {history.data.map((item) => (
                    <li key={item.job.id}>
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-sm hover:bg-hover focus-visible:outline-2 focus-visible:outline-ring"
                        onClick={() => { setViewLocal(localOf(item.job.id)); setRunId(null); }}
                      >
                        <span className="min-w-0">
                          <span className="block truncate">{item.source_label || item.job.title}</span>
                          <span className="block text-xs tabular-nums text-muted-foreground">
                            {whenText(item.job.created_at)}
                            {item.report ? ` · ${clock(item.report.duration)}` : ""}
                          </span>
                        </span>
                        <span className="shrink-0 text-xs text-muted-foreground">{item.report ? "" : item.job.state === "done" ? "" : t("historyProcessing")}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </section>
          </section>
        </div>
      </Page>
    </PageWorkspace>
  );
}

function Report({ t, report, run, local, player }: { t: T; report: AnalysisReport; run: AnalysisRun; local: string; player: React.RefObject<VideoPlayerHandle | null> }) {
  const shots = report.shots;
  const average = report.rhythm.average_seconds;
  const jump = (at: number) => player.current?.seek(at);
  return (
    <div className="flex flex-col gap-8">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
        <Metric label={t("metricDuration")} value={clock(report.duration)} />
        <Metric label={t("metricShots")} value={String(report.rhythm.shot_count)} />
        <Metric label={t("metricAverage")} value={seconds(average)} />
        <Metric label={t("metricCuts")} value={report.rhythm.shot_count > 1 ? report.rhythm.cuts_per_minute.toFixed(1).replace(".", ",") : "0"} />
      </dl>
      <p className="text-sm text-muted-foreground">
        {report.source_label} · {report.width} × {report.height} px
      </p>

      {run.source ? (
        <VideoPlayer ref={player} media={run.source} label={t("videoLabel2")} className="max-w-2xl" />
      ) : null}
      {run.wave ? (
        <div className="flex flex-col gap-2">
          <Thumbnail src={run.wave.url} kind="image" alt={t("waveAlt")} aspect={960 / 94} />
          <p className="text-xs text-muted-foreground">{t("waveNote", { audio: audioLine(t, report) })}</p>
        </div>
      ) : null}

      <section aria-labelledby="findings" className="flex flex-col gap-3">
        <h3 id="findings" className="text-base font-medium text-foreground">{t("findings")}</h3>
        {report.findings.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("noFindings")}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {report.findings.map((f, i) => (
              <li key={`${f.shot_id}-${f.kind}-${i}`}>
                <button
                  type="button"
                  onClick={() => jump(f.at)}
                  className="flex w-full items-baseline gap-3 rounded-md px-2 py-1.5 text-left text-sm hover:bg-hover focus-visible:outline-2 focus-visible:outline-ring"
                >
                  <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{clock(f.at)}</span>
                  <span>{f.text}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="shots" className="flex flex-col gap-3">
        <h3 id="shots" className="text-base font-medium text-foreground">{t("shotsHeading")}</h3>
        <ol className="flex flex-col divide-y divide-border">
          {shots.map((shot) => {
            const strip = run.strips.find((s) => s.shot_id === shot.id);
            return (
              <li key={shot.id} className="grid grid-cols-[120px_minmax(0,1fr)] gap-4 py-3 sm:grid-cols-[180px_minmax(0,1fr)]">
                <button type="button" onClick={() => jump(shot.start)} className="group flex flex-col gap-1 text-left focus-visible:outline-2 focus-visible:outline-ring" aria-label={t("shotPlay", { n: shot.id, at: clock(shot.start) })}>
                  {strip ? <Thumbnail src={strip.image.url} kind="image" alt="" aspect={3.2} /> : null}
                </button>
                <div className="flex min-w-0 flex-col gap-1 text-sm">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-medium">{t("shotName", { n: String(shot.id).padStart(2, "0") })}</span>
                    <span className="font-mono text-xs tabular-nums text-muted-foreground">{clock(shot.start)} – {clock(shot.end)}</span>
                    <span className="text-xs tabular-nums text-muted-foreground">{seconds(shot.duration)}</span>
                  </div>
                  {shot.checks.length > 0 ? <p className="text-xs text-warning">{shot.checks.join(" · ")}</p> : null}
                  {shot.narration ? <p className="text-muted-foreground">{shot.narration}</p> : null}
                </div>
              </li>
            );
          })}
        </ol>
      </section>

      <section aria-labelledby="sound" className="flex flex-col gap-2">
        <h3 id="sound" className="text-base font-medium text-foreground">{t("soundHeading")}</h3>
        <p className="text-sm text-muted-foreground">{audioLine(t, report)}</p>
        {report.audio.pauses.length > 0 ? (
          <p className="text-sm tabular-nums text-muted-foreground">
            {t("silence", { list: report.audio.pauses.map((p) => `${seconds(p.start)}–${seconds(p.end)}`).join(", ") })}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="save" className="flex flex-col gap-3 border-t border-border pt-6">
        <h3 id="save" className="text-base font-medium text-foreground">{t("saveHeading")}</h3>
        <div className="flex flex-wrap gap-2">
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "html")} download>{t("saveHtml")}</a>
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "pdf")} download>{t("savePdf")}</a>
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "json")} download>{t("saveJson")}</a>
        </div>
        <p className="text-xs leading-5 text-muted-foreground">{t("saveNote")}</p>
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono text-lg tabular-nums text-foreground">{value}</dd>
    </div>
  );
}

function audioLine(t: T, report: AnalysisReport): string {
  const audio = report.audio;
  if (!audio.present) return t("noAudio");
  const tempo = audio.bpm_est ? t("tempoEstimated", { bpm: audio.bpm_est }) : t("tempoUnknown");
  return t("audioLine", { peak: dbfs(audio.peak_dbfs), rms: dbfs(audio.rms_dbfs), pauses: audio.pauses.length, tempo });
}
