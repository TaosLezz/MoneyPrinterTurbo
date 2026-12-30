"use client";

import { RunTimes } from "@/features/queue/RunTimes";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Copy, Download, ExternalLink, RotateCcw, Trash2, XCircle } from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { StatusBadge } from "@/components/ui/badge";
import { EmptyState, ErrorState, InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { Progress } from "@/components/ui/progress";
import { StageList } from "@/components/ui/media/StageList";
import { useCancelJob, useDeleteJob, useRetryJob } from "@/lib/api/jobs";
import { formatDateTime, formatFileSize } from "@/lib/format";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import type { Job, MediaRef } from "@/types/job";
import { isActiveJob } from "@/types/job";
import { useSettingsValues } from "@/features/settings/api";
import { useJobLog } from "./api";
import { engineSubtitle, isVideoEngine, filterLogText, jobActions, measuredPercent, restoreHref } from "./logic";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

const BADGE: Record<Job["state"], { state: "queued" | "running" | "done" | "failed" | "cancelled"; key: string }> = {
  queued: { state: "queued", key: "stateQueued" },
  running: { state: "running", key: "stateRunning" },
  done: { state: "done", key: "stateDone" },
  failed: { state: "failed", key: "stateFailed" },
  cancelled: { state: "cancelled", key: "stateCancelled" },
  interrupted: { state: "cancelled", key: "stateInterrupted" },
};

/** A finished job shows no badge unless `showDone` asks for it: "Xong" on every row is noise. */
export function JobStateBadge({ job, showDone = false }: { job: Job; showDone?: boolean }) {
  const t = useT(messages);
  if (job.state === "done" && !showDone) return null;
  const info = BADGE[job.state];
  return <StatusBadge state={info.state} label={t(info.key as "stateDone")} />;
}

export function JobProgressBlock({ job, className }: { job: Job; className?: string }) {
  const t = useT(messages);
  const percent = measuredPercent(job.progress);
  const stage = job.stage || (isActiveJob(job) ? t("noStage") : "");
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <Progress value={percent} stage={stage || undefined} label={percent === null ? t("percentUnknown") : stage || t("stageLabel")} />
    </div>
  );
}

export function PublishingBlock({ job }: { job: Job }) {
  const t = useT(messages);
  const publishing = job.publishing;
  const ids = job.remote_ids ?? [];
  if (!publishing && ids.length === 0) return null;
  const stateKey = publishing ? (`publish${publishing.state[0].toUpperCase()}${publishing.state.slice(1)}` as const) : null;
  return (
    <section aria-labelledby={publishing ? "job-publish-title" : "job-remote-title"} className="flex flex-col gap-3">
      {publishing ? (
        <div className="flex flex-col gap-2">
          <h3 id="job-publish-title" className="text-sm font-medium">{t("publishTitle")}</h3>
          <p className="text-sm">{stateKey ? t(stateKey as "publishComplete") : null}</p>
          {publishing.error ? <p className="text-sm text-danger">{publishing.error}</p> : null}
          {publishing.state === "failed" ? <p className="text-sm text-muted-foreground">{t("publishHint")}</p> : null}
          {publishing.results.length > 0 ? (
            <ul className="flex flex-col divide-y divide-border text-sm">
              {publishing.results.map((result, i) => (
                <li key={`${result.video_index ?? i}`} className="flex flex-wrap items-center justify-between gap-3 py-1.5">
                  <span>{t("publishVideo", { n: result.video_index ?? i + 1 })}</span>
                  <span className="text-muted-foreground">
                    {result.status === "success" ? t("publishVideoSuccess") : result.status === "processing" ? t("publishVideoProcessing") : t("publishVideoFailed")}
                  </span>
                  {result.request_id ? <span className="basis-full text-xs text-muted-foreground">{t("requestId", { id: result.request_id })}</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {ids.length > 0 ? (
        <div className="flex flex-col gap-2">
          <h3 id="job-remote-title" className="text-sm font-medium">{t("remoteIdsTitle")}</h3>
          <ul className="flex flex-col gap-1 text-sm">
            {ids.map((id) => (
              <RemoteIdRow key={`${id.label}-${id.value}`} label={id.label} value={id.value} />
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function RemoteIdRow({ label, value }: { label: string; value: string }) {
  const t = useT(messages);
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      toast.error(t("actionFailed"));
    }
  }
  return (
    <li className="flex min-w-0 items-center justify-between gap-2">
      <span className="shrink-0 text-muted-foreground">{label}</span>
      <span className="flex min-w-0 items-center gap-1">
        <span className="min-w-0 truncate text-xs" title={value}>{value}</span>
        <Button size="sm" variant="ghost" onClick={copy} aria-label={`${copied ? t("copiedId") : t("copyId")}: ${label}`}>
          <Copy className="size-4" aria-hidden />
        </Button>
      </span>
    </li>
  );
}

export function JobLogPanel({ job }: { job: Job }) {
  const settings = useSettingsValues();
  if (!settings.data || settings.data.values["ui.hide_log"] === true) return null;
  return <VisibleLog job={job} />;
}

function VisibleLog({ job }: { job: Job }) {
  const t = useT(messages);
  const active = isActiveJob(job);
  const [follow, setFollow] = useState(true);
  const [onlyProblems, setOnlyProblems] = useState(false);
  const log = useJobLog(job.id, active, follow);
  const [copied, setCopied] = useState(false);
  const fullText = log.data?.text ?? "";
  const text = filterLogText(fullText, onlyProblems);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      toast.error(t("actionFailed"));
    }
  }

  return (
    <section aria-labelledby="job-log-title" className="flex min-h-0 min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="job-log-title" className="text-sm font-medium">{t("log")}</h3>
        <div className="flex max-w-full flex-wrap items-center gap-1">
          {active ? (
            <Button size="sm" variant="ghost" aria-pressed={follow} onClick={() => setFollow((v) => !v)}>
              {follow ? t("logFollow") : t("logPaused")}
            </Button>
          ) : null}
          <Button size="sm" variant="ghost" aria-pressed={onlyProblems} onClick={() => setOnlyProblems((v) => !v)}>
            {t("logOnlyProblems")}
          </Button>
          <Button size="sm" variant="ghost" onClick={copy} disabled={!text}>
            <Copy className="size-4" aria-hidden />
            {copied ? t("logCopied") : t("logCopy")}
          </Button>
        </div>
      </div>
      {log.isPending ? <Skeleton className="h-32 w-full" /> : null}
      {log.isError ? <InlineAlert tone="warning">{t("logEmpty")}</InlineAlert> : null}
      {log.data && !fullText ? <p className="text-sm text-muted-foreground">{t("logEmpty")}</p> : null}
      {log.data && fullText && !text ? <p className="text-sm text-muted-foreground">{t("logNoProblems")}</p> : null}
      {text ? (
        <>
          {log.data?.truncated ? <p className="text-xs text-muted-foreground">{t("logTruncated")}</p> : null}
          <pre
            tabIndex={0}
            aria-label={t("log")}
            aria-live={active && follow ? "off" : undefined}
            className="max-h-72 max-w-full overflow-auto rounded-md border border-border bg-background p-3 font-sans text-xs leading-5 break-all whitespace-pre-wrap text-muted-foreground"
          >
            {text}
          </pre>
        </>
      ) : null}
    </section>
  );
}

function FileRow({ file }: { file: MediaRef }) {
  const t = useT(messages);
  return (
    <li className="flex items-center justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="truncate text-sm">{file.name}</p>
        <p className="font-mono text-xs text-muted-foreground tabular-nums">{formatFileSize(file.size)}</p>
      </div>
      <a href={file.download} className={buttonVariants({ variant: "ghost", size: "sm" })} download>
        <Download className="size-4" aria-hidden />
        {t("download")}
      </a>
    </li>
  );
}

export function JobDetail({ job, missing, onClose }: { job: Job | undefined; missing: boolean; onClose: () => void }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const cancel = useCancelJob();
  const retry = useRetryJob();
  const router = useRouter();
  const projectId = job && (job.project_id ?? (isVideoEngine(job.engine) ? job.id : null));
  const restore = job && restoreHref(job);
  const remove = useDeleteJob();
  const [confirm, setConfirm] = useState<"cancel" | "delete" | null>(null);
  const actions = job ? jobActions(job) : { cancel: false, retry: false, remove: false };

  function run(action: () => Promise<unknown>, success?: string) {
    action().then(
      () => success && toast.success(success),
      () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }),
    );
  }

  return (
    <Sheet open onOpenChange={(open) => !open && onClose()}>
      <SheetContent title={job?.title ?? t("detailTitle")} description={job ? engineSubtitle(job, locale) : undefined} closeLabel={t("close")} className="w-full min-w-0 max-w-full overflow-hidden wrap-anywhere sm:w-[min(94vw,36rem)] [&_h2]:max-h-[25dvh] [&_h2]:overflow-y-auto data-[state=open]:animate-none sm:data-[state=open]:animate-none">
        {!job ? (
          missing ? (
            <EmptyState title={t("notFound")} description={t("notFoundHint")} action={<Link href="/queue" className={buttonVariants({ variant: "outline", size: "sm" })}>{t("backToQueue")}</Link>} />
          ) : (
            <div className="flex flex-col gap-3" aria-busy="true">
              <Skeleton className="h-6 w-1/2" />
              <Skeleton className="h-24 w-full" />
            </div>
          )
        ) : (
          <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto pr-1">
            <div className="flex flex-wrap items-center gap-3">
              <JobStateBadge job={job} showDone />
              {job.created_at ? <span className="text-xs text-muted-foreground">{t("createdAt")}: {formatDateTime(job.created_at * 1000)}</span> : null}
            </div>

            <RunTimes job={job} />
            {isActiveJob(job) ? <JobProgressBlock job={job} /> : null}

            {job.stages.length > 0 ? <StageList stages={job.stages} label={t("stages")} /> : null}

            {job.problem ? (
              <ErrorState
                title={t("cause")}
                cause={job.problem.message}
                hint={job.problem.hint ? `${t("advice")}: ${job.problem.hint}` : undefined}
              />
            ) : null}

            {Object.keys(job.facts).length > 0 ? (
              <section aria-labelledby="job-facts-title">
                <h3 id="job-facts-title" className="mb-2 text-sm font-medium">{t("facts")}</h3>
                <dl className="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm">
                  {Object.entries(job.facts).map(([key, value]) => (
                    <div key={key} className="contents">
                      <dt className="text-muted-foreground">{key}</dt>
                      <dd className="min-w-0 truncate">{value}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            ) : null}

            <div className="flex flex-wrap gap-2">
              {actions.cancel ? (
                <Button variant="outline" size="sm" onClick={() => setConfirm("cancel")}>
                  <XCircle className="size-4" aria-hidden />
                  {t("cancel")}
                </Button>
              ) : null}
              {actions.retry ? (
                <Button size="sm" onClick={() => run(() => retry.mutateAsync(job.id).then((next) => router.replace(`/queue?job=${encodeURIComponent(next.id)}`, { scroll: false })), t("retryDone"))} loading={retry.isPending}>
                  <RotateCcw className="size-4" aria-hidden />
                  {t("retryAction")}
                </Button>
              ) : null}
              {restore ? (
                <Link href={restore} className={buttonVariants({ variant: "outline", size: "sm" })}>
                  <RotateCcw className="size-4" aria-hidden />
                  {t("restoreAction")}
                </Link>
              ) : null}
              {projectId ? (
                <Link href={`/projects/${encodeURIComponent(projectId)}`} className={buttonVariants({ variant: "outline", size: "sm" })}>
                  <ExternalLink className="size-4" aria-hidden />
                  {t("project")}
                </Link>
              ) : null}
              {actions.remove ? (
                <Button variant="ghost" size="sm" onClick={() => setConfirm("delete")}>
                  <Trash2 className="size-4" aria-hidden />
                  {t("deleteAction")}
                </Button>
              ) : null}
            </div>
            {!projectId && !isActiveJob(job) ? <p className="text-xs text-muted-foreground">{t("noProject")}</p> : null}

            <section aria-labelledby="job-files-title">
              <h3 id="job-files-title" className="mb-1 text-sm font-medium">{t("files")}</h3>
              {job.outputs.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("noFiles")}</p>
              ) : (
                <ul className="divide-y divide-border">
                  {job.outputs.map((file) => (
                    <FileRow key={file.url} file={file} />
                  ))}
                </ul>
              )}
            </section>

            <PublishingBlock job={job} />
            {job.has_log || isActiveJob(job) || job.state === "failed" ? <JobLogPanel job={job} /> : null}
          </div>
        )}
      </SheetContent>

      {job ? (
        <>
          <ConfirmDialog
            open={confirm === "cancel"}
            onOpenChange={(open) => !open && setConfirm(null)}
            title={t("cancelTitle", { title: job.title })}
            description={t("cancelDescription")}
            confirmLabel={t("cancelConfirm")}
            cancelLabel={t("keep")}
            danger
            loading={cancel.isPending}
            onConfirm={() => run(() => cancel.mutateAsync(job.id).then(() => setConfirm(null)))}
          />
          <ConfirmDialog
            open={confirm === "delete"}
            onOpenChange={(open) => !open && setConfirm(null)}
            title={t("deleteTitle", { title: job.title })}
            description={t("deleteDescription")}
            confirmLabel={t("deleteConfirm")}
            danger
            loading={remove.isPending}
            onConfirm={() =>
              run(() => remove.mutateAsync(job.id).then(() => { setConfirm(null); onClose(); }), t("deleted"))
            }
          />
        </>
      ) : null}
    </Sheet>
  );
}
