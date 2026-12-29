"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { toast } from "sonner";
import { Clock, RotateCcw, XCircle } from "lucide-react";

import { Page } from "@/components/layout/page";
import { Button, buttonVariants } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState, ErrorState, InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { elapsedSeconds } from "@/components/ui/media/JobProgress";
import { Kbd } from "@/components/ui/kbd";
import { Progress } from "@/components/ui/progress";
import { useCancelJob, useRetryJob } from "@/lib/api/jobs";
import { formatDateTime, formatDuration } from "@/lib/format";
import { useT } from "@/i18n";
import { useConnection } from "@/stores/connection";
import { cn } from "@/lib/utils/cn";
import { useShortcut } from "@/hooks/use-shortcut";
import type { Job } from "@/types/job";
import { useQueueJob, useQueueJobs } from "./api";
import { JobDetail, JobStateBadge } from "./JobDetail";
import { engineLabel, jobActions, measuredPercent, parseLastVisit, splitQueue, waitingPlace } from "./logic";
import { messages } from "./messages";

const LAST_VISIT_KEY = "queue:lastVisit";

function RunningRow({ job, now, onOpen, onCancel, selected }: { job: Job; now: number; onOpen: () => void; onCancel: () => void; selected: boolean }) {
  const t = useT(messages);
  const percent = measuredPercent(job.progress);
  const elapsed = elapsedSeconds(job, now);
  const stage = job.stage || t("noStage");
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={selected ? "rounded-md bg-surface" : undefined}>
      <div className="flex flex-col gap-4 py-4 sm:flex-row sm:items-start sm:gap-6">
        <div className="min-w-0 flex-1">
          <button type="button" onClick={onOpen} className="text-left text-base font-medium text-foreground hover:underline focus-visible:underline">
            {job.title}
          </button>
          <p className="mt-0.5 text-sm text-muted-foreground">{engineLabel(job.engine)}</p>
          <p className="mt-2 text-sm">
            <span className="text-muted-foreground">{t("stageLabel")}: </span>
            {stage}
          </p>
          <div className="mt-3 max-w-2xl">
            <Progress value={percent} stage={undefined} label={percent === null ? t("percentUnknown") : `${percent}%`} />
          </div>
        </div>
        <div className="flex shrink-0 flex-row items-center gap-3 sm:flex-col sm:items-end">
          <p className="font-mono text-sm tabular-nums text-muted-foreground" aria-live="off">
            {elapsed === null ? "--:--" : t("elapsed", { time: formatDuration(elapsed) })}
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={onOpen}>{t("open")}</Button>
            {jobActions(job).cancel ? (
              <Button size="sm" variant="outline" onClick={onCancel}>
                <XCircle className="size-4" aria-hidden />
                {t("cancel")}
              </Button>
            ) : null}
          </div>
        </div>
      </div>
    </li>
  );
}

function WaitingRow({ job, place, onOpen, onCancel, selected }: { job: Job; place: number | null; onOpen: () => void; onCancel: () => void; selected: boolean }) {
  const t = useT(messages);
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={cnRow(selected)}>
      <div className="flex items-center gap-4 py-3">
        <span className="w-16 shrink-0 font-mono text-sm tabular-nums text-muted-foreground">{place ? `#${place}` : "--"}</span>
        <div className="min-w-0 flex-1">
          <button type="button" onClick={onOpen} className="truncate text-left text-sm font-medium hover:underline focus-visible:underline">{job.title}</button>
          <p className="text-xs text-muted-foreground">
            {engineLabel(job.engine)}
            {place ? ` · ${t("waitingPlace", { place })}` : ""}
            {job.created_at ? ` · ${formatDateTime(job.created_at * 1000)}` : ""}
          </p>
        </div>
        {jobActions(job).cancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>{t("cancel")}</Button>
        ) : null}
      </div>
    </li>
  );
}

function EndedRow({ job, onOpen, onRetry, selected }: { job: Job; onOpen: () => void; onRetry: () => void; selected: boolean }) {
  const t = useT(messages);
  const actions = jobActions(job);
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={cnRow(selected)}>
      <div className="flex items-center gap-4 py-3">
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <button type="button" onClick={onOpen} className="min-w-0 truncate text-left text-sm font-medium hover:underline focus-visible:underline">{job.title}</button>
            <JobStateBadge job={job} />
          </div>
          <p className="text-xs text-muted-foreground">
            {engineLabel(job.engine)}
            {job.finished_at ? ` · ${formatDateTime(job.finished_at * 1000)}` : ""}
          </p>
          {job.problem && (job.state === "failed" || job.state === "interrupted") ? (
            <p className="mt-1 text-xs text-danger">{job.problem.message}</p>
          ) : null}
        </div>
        {actions.retry ? (
          <Button size="sm" variant="outline" onClick={onRetry}>
            <RotateCcw className="size-4" aria-hidden />
            {t("retryAction")}
          </Button>
        ) : null}
      </div>
    </li>
  );
}

function cnRow(selected: boolean) {
  return cn("rounded-md px-2", selected && "bg-surface");
}

function Section({ title, count, children }: { title: string; count: number; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col">
      <h2 className="flex items-baseline gap-2 border-b border-border pb-2 text-sm font-medium text-muted-foreground">
        {title}
        <span className="font-mono text-xs tabular-nums">{count}</span>
      </h2>
      {children}
    </section>
  );
}

function QueueScreen() {
  const t = useT(messages);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const selectedId = params.get("job");
  const jobs = useQueueJobs();
  const streamConnected = useConnection((state) => state.streamConnected);
  const [lastVisit] = useState<number | null>(() => (typeof window === "undefined" ? null : parseLastVisit(window.localStorage.getItem(LAST_VISIT_KEY))));
  const [now, setNow] = useState(() => Date.now() / 1000);
  // One clock for every elapsed time on the page; ticks once a second.
  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => window.clearInterval(tick);
  }, []);

  // Remember when the person last looked, so that "ended since last visit" is right next time.
  useEffect(() => {
    const write = () => window.localStorage.setItem(LAST_VISIT_KEY, String(Date.now() / 1000));
    window.addEventListener("pagehide", write);
    return () => {
      write();
      window.removeEventListener("pagehide", write);
    };
  }, []);

  const sections = useMemo(() => splitQueue(jobs.data ?? [], lastVisit, now), [jobs.data, lastVisit, now]);
  const visible = useMemo(() => [...sections.running, ...sections.waiting, ...sections.ended], [sections]);
  const selectedJob = useQueueJob(selectedId, jobs.data);

  const cancel = useCancelJob();
  const retry = useRetryJob();
  const [pendingCancel, setPendingCancel] = useState<Job | null>(null);

  function open(id: string) {
    router.replace(`${pathname}?job=${encodeURIComponent(id)}`, { scroll: false });
  }
  function close() {
    router.replace(pathname, { scroll: false });
  }
  function move(step: 1 | -1) {
    if (visible.length === 0) return;
    const index = visible.findIndex((job) => job.id === selectedId);
    const next = index === -1 ? (step === 1 ? 0 : visible.length - 1) : (index + step + visible.length) % visible.length;
    open(visible[next].id);
  }

  useShortcut("j", () => move(1));
  useShortcut("k", () => move(-1));
  useShortcut("enter", () => { if (!selectedId && visible[0]) open(visible[0].id); });

  if (jobs.isPending) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true" aria-label={t("loading")}>
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-16 w-full" />
      </div>
    );
  }

  if (jobs.isError && !jobs.data) {
    return <ErrorState title={t("loadError")} cause={t("loadCause")} hint={t("loadHint")} retryLabel={t("retry")} onRetry={() => jobs.refetch()} />;
  }

  const empty = visible.length === 0;

  return (
    <div className="flex flex-col gap-8">
      {jobs.isError ? <InlineAlert tone="warning">{t("offline")}</InlineAlert> : null}
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>{streamConnected ? t("live") : t("polling")}</span>
        <span className="hidden items-center gap-1 sm:inline-flex" title={t("shortcuts")}>
          <Kbd>J</Kbd>
          <Kbd>K</Kbd>
        </span>
      </p>

      {empty ? (
        <EmptyState
          icon={<Clock className="size-5" aria-hidden />}
          title={t("emptyTitle")}
          description={t("emptyDescription")}
          action={<Link href="/create" className={buttonVariants({ size: "sm" })}>{t("emptyAction")}</Link>}
        />
      ) : null}

      {sections.running.length > 0 ? (
        <Section title={t("running")} count={sections.running.length}>
          <ul className="divide-y divide-border">
            {sections.running.map((job) => (
              <RunningRow key={job.id} job={job} now={now} selected={job.id === selectedId} onOpen={() => open(job.id)} onCancel={() => setPendingCancel(job)} />
            ))}
          </ul>
        </Section>
      ) : null}

      {sections.waiting.length > 0 ? (
        <Section title={t("waiting")} count={sections.waiting.length}>
          <ul className="divide-y divide-border">
            {sections.waiting.map((job) => (
              <WaitingRow key={job.id} job={job} place={waitingPlace(jobs.data ?? [], job)} selected={job.id === selectedId} onOpen={() => open(job.id)} onCancel={() => setPendingCancel(job)} />
            ))}
          </ul>
        </Section>
      ) : null}

      {sections.ended.length > 0 ? (
        <Section title={lastVisit ? t("endedSince") : t("endedRecent")} count={sections.ended.length}>
          <ul className="divide-y divide-border">
            {sections.ended.map((job) => (
              <EndedRow
                key={job.id}
                job={job}
                selected={job.id === selectedId}
                onOpen={() => open(job.id)}
                onRetry={() =>
                  retry.mutate(job.id, {
                    onSuccess: () => toast.success(t("retryDone")),
                    onError: () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }),
                  })
                }
              />
            ))}
          </ul>
        </Section>
      ) : null}

      {selectedId ? (
        <JobDetail job={selectedJob.job} missing={selectedJob.isMissing} onClose={close} />
      ) : null}

      <ConfirmDialog
        open={pendingCancel !== null}
        onOpenChange={(open) => !open && setPendingCancel(null)}
        title={t("cancelTitle", { title: pendingCancel?.title ?? "" })}
        description={t("cancelDescription")}
        confirmLabel={t("cancelConfirm")}
        cancelLabel={t("keep")}
        danger
        loading={cancel.isPending}
        onConfirm={() => {
          if (!pendingCancel) return;
          cancel.mutate(pendingCancel.id, {
            onSuccess: () => setPendingCancel(null),
            onError: () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }),
          });
        }}
      />
    </div>
  );
}

export function QueuePage() {
  return (
    <Page width="wide" intro={null}>
      <Suspense fallback={<Skeleton className="h-28 w-full" />}>
        <QueueScreen />
      </Suspense>
    </Page>
  );
}
