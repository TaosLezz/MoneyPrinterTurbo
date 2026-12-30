"use client";

import { RunTimes } from "@/features/queue/RunTimes";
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
import { Progress } from "@/components/ui/progress";
import { useCancelJob, useRetryJob } from "@/lib/api/jobs";
import { formatDateTime } from "@/lib/format";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import { useShortcut } from "@/hooks/use-shortcut";
import type { Job } from "@/types/job";
import { useQueueJob, useQueueJobs } from "./api";
import { JobDetail, JobStateBadge } from "./JobDetail";
import { elapsedWords, engineSubtitle, jobActions, measuredPercent, splitQueue, waitingPlace } from "./logic";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

function RunningRow({ job, now, onOpen, onCancel, selected }: { job: Job; now: number; onOpen: () => void; onCancel: () => void; selected: boolean }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const percent = measuredPercent(job.progress);
  const elapsed = elapsedWords(elapsedSeconds(job, now), locale);
  const stage = job.stage || t("noStage");
  const file = job.outputs.find((item) => item.poster) ?? null;
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={cnRow(selected)}>
      <div className="flex items-start gap-4 py-4">
        <div className="w-28 shrink-0 overflow-hidden rounded-sm bg-surface sm:w-36">
          {file?.poster ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={file.poster} alt="" loading="lazy" className="aspect-video w-full object-cover" />
          ) : (
            <div className="flex aspect-video w-full items-center justify-center text-muted-foreground" aria-hidden>
              <Clock className="size-5" />
            </div>
          )}
        </div>
        <div className="min-w-0 flex-1">
          <button type="button" onClick={onOpen} className="block max-w-full truncate text-left text-base font-medium text-foreground hover:underline focus-visible:underline">
            {job.title}
          </button>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {[engineSubtitle(job, locale), stage, elapsed].filter(Boolean).join(" · ")}
          </p>
          <RunTimes job={job} />
          <div className="mt-3 max-w-xl">
            <Progress value={percent} stage={undefined} label={percent === null ? t("percentUnknown") : `${percent}%`} />
          </div>
        </div>
        {jobActions(job).cancel ? (
          <Button size="sm" variant="outline" onClick={onCancel} className="shrink-0">
            <XCircle className="size-4" aria-hidden />
            {t("cancel")}
          </Button>
        ) : null}
      </div>
    </li>
  );
}

function WaitingRow({ job, place, onOpen, onCancel, selected }: { job: Job; place: number | null; onOpen: () => void; onCancel: () => void; selected: boolean }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={cnRow(selected)}>
      <div className="flex items-center gap-4 py-3">
        <span className="w-16 shrink-0 font-mono text-sm tabular-nums text-muted-foreground">{place ? `#${place}` : "--"}</span>
        <div className="min-w-0 flex-1">
          <button type="button" onClick={onOpen} className="max-w-full truncate text-left text-sm font-medium hover:underline focus-visible:underline">{job.title}</button>
          <p className="text-xs text-muted-foreground">
            {[engineSubtitle(job, locale), place && t("waitingPlace", { place }),
              job.created_at && formatDateTime(job.created_at * 1000)].filter(Boolean).join(" · ")}
          </p>
          <RunTimes job={job} />
        </div>
        {jobActions(job).cancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>{t("cancel")}</Button>
        ) : null}
      </div>
    </li>
  );
}

function EndedRow({ job, batch, onOpen, onRetry, selected }: { job: Job; batch: string | null; onOpen: () => void; onRetry: () => void; selected: boolean }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const actions = jobActions(job);
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={`${cnRow(selected)} ${batch ? "pl-6" : ""}`}>
      <div className="flex items-center gap-4 py-3">
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <button type="button" onClick={onOpen} className="min-w-0 truncate text-left text-sm font-medium hover:underline focus-visible:underline">{job.title}</button>
            {job.problem && job.state === "failed" ? null : <JobStateBadge job={job} />}
          </div>
          <p className="text-xs text-muted-foreground">
            {[batch, engineSubtitle(job, locale), job.finished_at && formatDateTime(job.finished_at * 1000)]
              .filter(Boolean).join(" · ")}
          </p>
          <RunTimes job={job} />
          {job.problem && job.state === "failed" ? (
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
  // Only the selected row gets rounded corners; a plain row keeps straight dividers.
  return cn("px-2", selected && "rounded-md bg-surface");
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
  const [now, setNow] = useState(() => Date.now() / 1000);
  // One clock for every elapsed time on the page; ticks once a second.
  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => window.clearInterval(tick);
  }, []);

  const sections = useMemo(() => splitQueue(jobs.data ?? [], now), [jobs.data, now]);
  const batchTitle = (job: Job) => (job.parent_id ? (jobs.data ?? []).find((item) => item.id === job.parent_id)?.title ?? null : null);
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
      {empty ? (
        <EmptyState
          icon={<Clock className="size-5" aria-hidden />}
          title={t("emptyTitle")}
          description={t("emptyDescription")}
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Link href="/" className={buttonVariants({ size: "sm" })}>{t("emptyAction")}</Link>
              {sections.hasOlder ? (
                <Link href="/history" className={buttonVariants({ variant: "ghost", size: "sm" })}>{t("openHistory")}</Link>
              ) : null}
            </div>
          }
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
        <Section title={t("endedRecent")} count={sections.ended.length}>
          <ul className="divide-y divide-border">
            {sections.ended.map((job) => (
              <EndedRow
                key={job.id}
                job={job}
                batch={batchTitle(job)}
                selected={job.id === selectedId}
                onOpen={() => open(job.id)}
                onRetry={() =>
                  retry.mutate(job.id, {
                    onSuccess: (next) => {
                      toast.success(t("retryDone"));
                      open(next.id);
                    },
                    onError: () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }),
                  })
                }
              />
            ))}
          </ul>
          {sections.hasMoreRecent ? (
            <Link href="/history" className="inline-flex min-h-10 items-center self-start text-sm text-muted-foreground hover:underline">
              {t("allHistory")}
            </Link>
          ) : null}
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
