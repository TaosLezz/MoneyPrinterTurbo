"use client";

import Link from "next/link";
import { useState } from "react";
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
import { useJobLog } from "./api";
import { engineLabel, filterLogText, jobActions, measuredPercent, restoreHref } from "./logic";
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

export function JobLogPanel({ job }: { job: Job }) {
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
    <section aria-labelledby="job-log-title" className="flex min-h-0 flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h3 id="job-log-title" className="text-sm font-medium">{t("log")}</h3>
        <div className="flex items-center gap-1">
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
            className="max-h-72 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-5 whitespace-pre-wrap text-muted-foreground"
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
      <SheetContent title={job?.title ?? t("detailTitle")} description={job ? engineLabel(job.engine, locale) : undefined} closeLabel={t("close")} className="sm:w-[min(94vw,36rem)]">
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
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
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
                <Button size="sm" onClick={() => run(() => retry.mutateAsync(job.id), t("retryDone"))} loading={retry.isPending}>
                  <RotateCcw className="size-4" aria-hidden />
                  {t("retryAction")}
                </Button>
              ) : null}
              {restoreHref(job) ? (
                <Link href={restoreHref(job) as string} className={buttonVariants({ variant: "outline", size: "sm" })}>
                  <RotateCcw className="size-4" aria-hidden />
                  {t("restoreAction")}
                </Link>
              ) : null}
              {job.project_id ? (
                <Link href={`/projects/${encodeURIComponent(job.project_id)}`} className={buttonVariants({ variant: "outline", size: "sm" })}>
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
            {!job.project_id && !isActiveJob(job) ? <p className="text-xs text-muted-foreground">{t("noProject")}</p> : null}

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

            {job.has_log || isActiveJob(job) ? <JobLogPanel job={job} /> : null}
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
