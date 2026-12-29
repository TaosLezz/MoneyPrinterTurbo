"use client";

import { useEffect, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CircleSlash, Download, RotateCcw, Square } from "lucide-react";
import { toast } from "sonner";

import { Badge, Button, ErrorState, InlineAlert, Panel, PanelHeader, Progress, Skeleton } from "@/components/ui";
import { useT } from "@/i18n";
import { useCancelJob, useJob, useRetryJob } from "@/lib/api/jobs";
import { useLocalReport, type RunReport } from "./api";
import { messages } from "./messages";
import { formatTimecode } from "@/components/ui/timecode";

/**
 * Progress, result and the full quality report of one Studio Việt run. Exported for the
 * project page: it only needs the run id. Polls while the run is running.
 * With `onRestarted` it also offers stop and run again; the project page has its own buttons for that.
 */
export function LocalReport({ runId, onRestarted }: { runId: string; onRestarted?: (runId: string) => void }) {
  const t = useT(messages);
  const query = useLocalReport(runId);
  const report = query.data;

  if (query.isError) {
    return (
      <ErrorState
        title={t("runUnknown")}
        cause={query.error instanceof Error ? query.error.message : undefined}
        onRetry={() => void query.refetch()}
      />
    );
  }
  if (!report) return <Skeleton className="h-64 w-full" aria-label={t("runRunning")} />;

  return (
    <div className="flex flex-col gap-4" aria-live="polite">
      <StateCard report={report} actions={onRestarted ? <RunActions runId={runId} state={report.state} onRestarted={onRestarted} /> : null} />
      {report.state === "done" && report.video ? (
        <Panel className="overflow-hidden p-0">
          <video
            controls
            preload="metadata"
            src={report.video.url}
            className="mx-auto block max-h-[70vh] w-auto max-w-full bg-black"
            aria-label={report.topic || t("title")}
          />
          <div className="flex items-center justify-between gap-3 border-t border-border p-3">
            <span className="truncate text-sm text-secondary-foreground">{report.video.name}</span>
            <a href={report.video.download} download={report.video.name}>
              <Button variant="secondary" size="sm" icon={<Download aria-hidden className="size-4" />}>
                {t("download")}
              </Button>
            </a>
          </div>
        </Panel>
      ) : null}
      {report.warnings.length > 0 ? (
        <InlineAlert tone="warning" title={t("warnings")}>
          <ul className="list-disc pl-5">
            {report.warnings.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </InlineAlert>
      ) : null}
      {report.timings ? <TimingsPanel report={report} /> : null}
      {report.comparison ? <ComparisonPanel report={report} /> : report.state === "done" ? (
        <InlineAlert tone="info">{t("noReport")}</InlineAlert>
      ) : null}
      {report.hermes_brief ? (
        <Panel>
          <PanelHeader title={t("hermesTitle")} />
          <p className="whitespace-pre-line text-sm text-secondary-foreground">{report.hermes_brief}</p>
        </Panel>
      ) : null}
    </div>
  );
}

const JOB_PREFIX = "vietnamese:";

/** Stop or run again, exactly when the queue says this run can do it. */
function RunActions({ runId, state, onRestarted }: { runId: string; state: RunReport["state"]; onRestarted: (runId: string) => void }) {
  const t = useT(messages);
  const active = state === "running" || state === "queued";
  const { data: job, refetch } = useJob(`${JOB_PREFIX}${runId}`);
  const cancel = useCancelJob();
  const retry = useRetryJob();
  // The report ended before the job did in this view: ask once more, so that the right button shows.
  useEffect(() => {
    void refetch();
  }, [state, refetch]);
  if (!job) return null;
  const failed = (error: unknown) => toast.error(t("actionFailed"), { description: error instanceof Error ? error.message : undefined });
  if (active && job.can_cancel) {
    return (
      <Button variant="secondary" size="sm" loading={cancel.isPending} icon={<Square aria-hidden className="size-4" />}
        onClick={() => cancel.mutate(job.id, { onError: failed })}>
        {t("stop")}
      </Button>
    );
  }
  if (!active && job.can_retry) {
    return (
      <Button variant="secondary" size="sm" loading={retry.isPending} icon={<RotateCcw aria-hidden className="size-4" />}
        onClick={() => retry.mutate(job.id, { onError: failed, onSuccess: (next) => onRestarted(next.id.slice(JOB_PREFIX.length)) })}>
        {t("runAgain")}
      </Button>
    );
  }
  return !active && job.problem?.hint ? <p className="text-sm text-muted-foreground">{job.problem.hint}</p> : null;
}

function StateCard({ report, actions }: { report: RunReport; actions: ReactNode }) {
  const t = useT(messages);
  if (report.state === "running" || report.state === "queued") {
    const label = report.stage_label || t("stageRunning");
    return (
      <Panel>
        <Progress value={report.progress ?? null} stage={report.stage_label || undefined} label={label} />
        <p className="mt-2 text-sm text-muted-foreground">
          {report.topic}
          {report.elapsed != null ? ` · ${t("elapsed", { time: formatTimecode(report.elapsed) })}` : ""}
        </p>
        {actions ? <div className="mt-3">{actions}</div> : null}
      </Panel>
    );
  }
  if (report.state === "done") {
    return (
      <InlineAlert tone="success" title={t("runDone")}>
        {report.topic ? <span>{report.topic}</span> : null}
      </InlineAlert>
    );
  }
  if (report.state === "cancelled") {
    return (
      <Panel>
        <div className="flex items-start gap-3">
          <CircleSlash aria-hidden className="mt-0.5 size-5 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <h3 className="font-medium text-foreground">{t("runCancelled")}</h3>
            {report.topic ? <p className="text-sm text-secondary-foreground">{report.topic}</p> : null}
            {actions ? <div className="mt-3">{actions}</div> : null}
          </div>
        </div>
      </Panel>
    );
  }
  if (report.state === "failed" || report.state === "interrupted") {
    return (
      <Panel>
        <div className="flex items-start gap-3">
          <AlertTriangle aria-hidden className="mt-0.5 size-5 text-danger" />
          <div className="min-w-0 flex-1">
            <h3 className="font-medium text-foreground">{t(report.state === "failed" ? "runFailed" : "runInterrupted")}</h3>
            <p className="text-sm text-secondary-foreground">{t(report.state === "failed" ? "runFailedHint" : "runInterruptedHint")}</p>
            {report.error_tail ? (
              <details className="mt-3">
                <summary className="cursor-pointer text-sm text-accent">{t("errorDetails")}</summary>
                <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-elevated p-3 text-xs text-secondary-foreground">
                  {report.error_tail}
                </pre>
              </details>
            ) : null}
            {actions ? <div className="mt-3">{actions}</div> : null}
          </div>
        </div>
      </Panel>
    );
  }
  return <InlineAlert tone="info" title={t("runUnknown")} />;
}

function TimingsPanel({ report }: { report: RunReport }) {
  const t = useT(messages);
  const timings = report.timings;
  if (!timings) return null;
  return (
    <Panel>
      <PanelHeader title={t("timings", { seconds: timings.total.toFixed(2) })} />
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-muted-foreground">
            <th className="py-1 font-medium">{t("timingsStage")}</th>
            <th className="py-1 text-right font-medium">{t("timingsSeconds")}</th>
          </tr>
        </thead>
        <tbody>
          {timings.rows.map((row) => (
            <tr key={row.key} className="border-t border-border">
              <td className="py-1.5 text-secondary-foreground">{row.label}</td>
              <td className="py-1.5 text-right font-mono tabular-nums">{row.seconds.toFixed(3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function ComparisonPanel({ report }: { report: RunReport }) {
  const t = useT(messages);
  const cmp = report.comparison;
  if (!cmp) return null;
  const unit = cmp.unit === "phrase" ? t("unitPhrase") : t("unitSentence");
  return (
    <Panel>
      <PanelHeader
        title={t("comparison", { exact: cmp.exact, total: cmp.total, unit }) + (cmp.mixed ? t("comparisonMp4") : "")}
        description={cmp.mixed ? t("mixedNote") : t("voiceNote")}
      />
      {cmp.logic_edits ? (
        <details className="mb-4">
          <summary className="cursor-pointer text-sm text-accent">{t("logicTitle", { count: cmp.logic_edits.length })}</summary>
          {cmp.logic_edits.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">{t("logicNone")}</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-2 text-sm">
              {cmp.logic_edits.map((edit, index) => (
                <li key={`${edit.id ?? index}`}>
                  <span className="text-muted-foreground">{edit.reason}</span>
                  <div>
                    {edit.before} → {edit.after ?? t("removedDuplicate")}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </details>
      ) : null}
      <ol className="flex flex-col divide-y divide-border">
        {cmp.rows.map((row) => (
          <li key={row.number} className="flex flex-col gap-1.5 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-foreground">
                {cmp.unit === "phrase" ? t("unitPhrase") : t("unitSentence")} {row.number}
              </span>
              {row.relisten ? (
                <Badge tone="warning">{t("statusRelisten")}</Badge>
              ) : (
                <Badge tone="success">
                  <CheckCircle2 aria-hidden className="size-3.5" /> {t("statusMatch")}
                </Badge>
              )}
              {row.similarity != null ? (
                <span className="font-mono text-xs tabular-nums text-muted-foreground">
                  {row.similarity.toFixed(3)}
                </span>
              ) : null}
              {row.rewritten ? <Badge tone="accent">{t("rewritten")}</Badge> : null}
              {row.retried && row.selected_take ? (
                <Badge tone="neutral">{t("retried", { take: row.selected_take, count: row.take_count ?? 2 })}</Badge>
              ) : null}
            </div>
            {row.original ? (
              <p className="text-sm text-secondary-foreground">
                {t("originalLine")} · {row.original}
              </p>
            ) : null}
            <p className="text-sm text-secondary-foreground">
              {row.original ? t("newLine") : t("originalLine")} · {row.expected}
            </p>
            <p className="text-sm text-muted-foreground">
              {row.model} · {row.heard}
            </p>
            {row.mix_heard ? <p className="text-sm text-muted-foreground">MP4 · {row.mix_heard}</p> : null}
            {row.differences.length > 0 ? (
              <p className="text-xs text-muted-foreground">
                {row.differences.map((d) => `${d.expected ?? "∅"} → ${d.heard ?? "∅"}`).join("  ·  ")}
              </p>
            ) : null}
            {row.join ? (
              <p className="text-xs text-muted-foreground">
                {t("join", {
                  semitones: (row.join.semitones ?? 0).toFixed(1),
                  db: (row.join.db ?? 0).toFixed(1),
                  rate: (row.join.rate ?? 0).toFixed(2),
                })}
              </p>
            ) : null}
            {row.join?.flags.length ? (
              <p className="flex items-center gap-1.5 text-xs text-warning">
                {t("warnings")} · {row.join.flags.join(", ")}
              </p>
            ) : null}
            {row.rhythm ? (
              <p className="text-xs text-muted-foreground">
                {t("rhythm", { score: row.rhythm.score.toFixed(0), rate: row.rhythm.rate.toFixed(2) })}
              </p>
            ) : null}
            {row.rhythm?.misplaced.map((pause, index) => (
              <p key={index} className="text-xs text-warning">
                {t("misplacedPause", { seconds: (pause.end - pause.start).toFixed(2), start: pause.start.toFixed(2) })}
              </p>
            ))}
            {row.errors.length > 0 ? <p className="text-xs text-danger">{row.errors.join(" · ")}</p> : null}
          </li>
        ))}
      </ol>
    </Panel>
  );
}
