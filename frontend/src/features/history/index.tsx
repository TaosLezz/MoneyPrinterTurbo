"use client";

import Link from "next/link";
import { Suspense, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { Download, History as HistoryIcon, RotateCcw, Search } from "lucide-react";

import { Page } from "@/components/layout/page";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pagination } from "@/components/ui/pagination";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { Thumbnail } from "@/components/ui/media/Thumbnail";
import { EmptyState, ErrorState, InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useRetryJob } from "@/lib/api/jobs";
import { formatDuration } from "@/lib/format";
import { useT } from "@/i18n";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useShortcut } from "@/hooks/use-shortcut";
import type { Job } from "@/types/job";
import { useQueueJob, useQueueJobs } from "@/features/queue/api";
import { JobDetail, JobStateBadge } from "@/features/queue/JobDetail";
import { engineLabel } from "@/features/queue/logic";
import { messages } from "./messages";
import { filterHistory, groupByDay, historyJobs, pageOf, sortHistory, splitByKind, type HistoryResult } from "./logic";
import { usePreferences } from "@/stores/preferences";

const PAGE_SIZE = 30;

function dayTitle(key: string, t: (k: "today" | "yesterday" | "unknownDay") => string): string {
  if (key === "unknown") return t("unknownDay");
  const today = new Date();
  const todayKey = [today.getFullYear(), String(today.getMonth() + 1).padStart(2, "0"), String(today.getDate()).padStart(2, "0")].join("-");
  if (key === todayKey) return t("today");
  const yesterday = new Date(Date.now() - 86400000);
  const yesterdayKey = [yesterday.getFullYear(), String(yesterday.getMonth() + 1).padStart(2, "0"), String(yesterday.getDate()).padStart(2, "0")].join("-");
  if (key === yesterdayKey) return t("yesterday");
  const [y, m, d] = key.split("-").map(Number);
  return new Intl.DateTimeFormat("vi-VN", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date(y, m - 1, d));
}

function HistoryRow({ job, selected, onOpen, onRerun }: { job: Job; selected: boolean; onOpen: () => void; onRerun: () => void }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const poster = job.outputs[0];
  const canRerun = job.can_retry && job.state !== "done";
  const time = new Date((job.finished_at ?? job.created_at ?? 0) * 1000);
  return (
    <li data-job-id={job.id} aria-current={selected ? "true" : undefined} className={`flex items-center gap-4 py-3 ${selected ? "rounded-md bg-surface px-2" : ""}`}>
      {poster?.poster ? (
        <div className="w-28 shrink-0 sm:w-36">
          <Thumbnail src={poster.poster} kind={poster.kind ?? "video"} alt={job.title} aspect={16 / 9} />
        </div>
      ) : null}
      <div className="min-w-0 flex-1">
        <button type="button" onClick={onOpen} className="block max-w-full truncate text-left text-sm font-medium hover:underline focus-visible:underline">
          {job.title}
        </button>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {engineLabel(job.engine, locale)}
          {job.finished_at || job.created_at ? ` · ${new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" }).format(time)}` : ""}
          {job.elapsed !== null && job.elapsed !== undefined ? ` · ${t("duration", { time: formatDuration(job.elapsed) })}` : ""}
        </p>
        {job.problem && job.state === "failed" ? (
          <p className="mt-1 truncate text-xs text-danger">{t("failureNote", { message: job.problem.message })}</p>
        ) : null}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-2 sm:flex-row sm:items-center">
        {job.problem && job.state === "failed" ? null : <JobStateBadge job={job} />}
        <div className="flex gap-1">
          {poster ? (
            <a href={poster.download} download aria-label={`${t("download")}: ${job.title}`} className={`${buttonVariants({ variant: "ghost", size: "icon" })} max-sm:size-10`}>
              <Download className="size-4" aria-hidden />
            </a>
          ) : null}
          {canRerun ? (
            <Button size="sm" variant="ghost" onClick={onRerun} aria-label={`${t("rerun")}: ${job.title}`} className="max-sm:min-w-10">
              <RotateCcw className="size-4" aria-hidden />
              <span className="hidden sm:inline">{t("rerun")}</span>
            </Button>
          ) : null}
        </div>
      </div>
    </li>
  );
}

function HistoryScreen() {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const selectedId = params.get("job");
  const jobs = useQueueJobs();
  const [search, setSearch] = useState("");
  const debounced = useDebouncedValue(search, 250);
  const [engine, setEngine] = useState<string>("");
  const [result, setResult] = useState<HistoryResult>("all");
  const [page, setPage] = useState(1);
  const retry = useRetryJob();
  const selectedJob = useQueueJob(selectedId, jobs.data);

  const history = useMemo(() => sortHistory(historyJobs(jobs.data ?? [])), [jobs.data]);
  const engines = useMemo(() => [...new Set(history.map((job) => job.engine))].sort(), [history]);
  const filtered = useMemo(
    () => filterHistory(history, { engine: engine || null, result, search: debounced }, locale),
    [history, engine, result, debounced, locale],
  );
  const current = pageOf(filtered, page, PAGE_SIZE);
  const kinds = useMemo(() => splitByKind(current.items), [current.items]);
  // Runs without a date go last, after the days.
  const groups = useMemo(() => groupByDay(kinds.videos).sort((x, y) => Number(x.key === "unknown") - Number(y.key === "unknown")), [kinds.videos]);
  const otherGroups = useMemo(() => groupByDay(kinds.other), [kinds.other]);

  function open(id: string) {
    router.replace(`${pathname}?job=${encodeURIComponent(id)}`, { scroll: false });
  }
  function close() {
    router.replace(pathname, { scroll: false });
  }
  // J and K move through the runs in the order they are listed; Enter opens the first one.
  function move(step: 1 | -1) {
    if (filtered.length === 0) return;
    const index = filtered.findIndex((job) => job.id === selectedId);
    const next = index === -1 ? (step === 1 ? 0 : filtered.length - 1) : (index + step + filtered.length) % filtered.length;
    open(filtered[next].id);
  }
  useShortcut("j", () => move(1));
  useShortcut("k", () => move(-1));
  useShortcut("enter", () => {
    if (!selectedId && filtered[0]) open(filtered[0].id);
  });
  function clearFilters() {
    setSearch("");
    setEngine("");
    setResult("all");
    setPage(1);
  }

  if (jobs.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label={t("loading")}>
        <Skeleton className="h-10 w-full" />
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-16 w-full" />
        ))}
      </div>
    );
  }
  if (jobs.isError && !jobs.data) {
    return <ErrorState title={t("loadError")} cause={t("loadCause")} hint={t("loadHint")} retryLabel={t("retry")} onRetry={() => jobs.refetch()} />;
  }

  return (
    <div className="flex flex-col gap-6">
      {jobs.isError ? <InlineAlert tone="warning">{t("offline")}</InlineAlert> : null}


      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
          <label className="relative flex min-w-0 flex-1 items-center sm:max-w-sm">
            <span className="sr-only">{t("search")}</span>
            <Search className="pointer-events-none absolute left-3 size-4 text-muted-foreground" aria-hidden />
            <Input
              type="search"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              placeholder={t("searchPlaceholder")}
              className="pl-9"
            />
          </label>
          <div className="flex items-center gap-2">
            <span className="sr-only" id="history-engine-label">{t("engine")}</span>
            <Select
              aria-labelledby="history-engine-label"
              value={engine || "all"}
              onValueChange={(value) => {
                setEngine(value === "all" ? "" : value);
                setPage(1);
              }}
              options={[{ value: "all", label: t("allEngines") }, ...engines.map((value) => ({ value, label: engineLabel(value, locale) }))]}
              className="w-48"
            />
          </div>
        </div>
        <SegmentedControl
          label={t("result")}
          value={result}
          onValueChange={(value) => {
            setResult(value as HistoryResult);
            setPage(1);
          }}
          options={[
            { value: "all", label: t("resultAll") },
            { value: "done", label: t("resultDone") },
            { value: "failed", label: t("resultFailed") },
            { value: "cancelled", label: t("resultCancelled") },
          ]}
        />
      </div>

      {history.length === 0 ? (
        <EmptyState icon={<HistoryIcon className="size-5" aria-hidden />} title={t("emptyTitle")} description={t("emptyDescription")} action={<Link href="/" className={buttonVariants({ size: "sm" })}>{t("createAction")}</Link>} />
      ) : filtered.length === 0 ? (
        <EmptyState title={t("emptyFilterTitle")} description={t("emptyFilterDescription")} action={<Button variant="outline" size="sm" onClick={clearFilters}>{t("clearFilters")}</Button>} />
      ) : (
        <>
          <p className="text-xs text-muted-foreground" aria-live="polite">
            {t("count", { count: filtered.length })}
          </p>
          <div className="flex flex-col gap-6">
            {groups.map((group) => (
              <section key={group.key} aria-label={dayTitle(group.key, t)} className="flex flex-col">
                <h2 className="border-b border-border pb-2 text-sm font-medium text-muted-foreground">{dayTitle(group.key, t)}</h2>
                <ul className="divide-y divide-border">
                  {group.jobs.map((job) => (
                    <HistoryRow
                      key={job.id}
                      job={job}
                      selected={job.id === selectedId}
                      onOpen={() => open(job.id)}
                      onRerun={() =>
                        retry.mutate(job.id, {
                          onSuccess: () => toast.success(t("rerunDone")),
                          onError: () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }),
                        })
                      }
                    />
                  ))}
                </ul>
              </section>
            ))}
            {otherGroups.length > 0 ? (
              <div className="flex flex-col gap-6 border-t border-border pt-6">
                <p className="text-xs text-muted-foreground">{t("otherWorkNote")}</p>
                <h2 className="text-sm font-medium">{t("otherWork")}</h2>
                {otherGroups.map((group) => (
                  <section key={`other-${group.key}`} aria-label={dayTitle(group.key, t)} className="flex flex-col">
                    <h3 className="border-b border-border pb-2 text-sm font-medium text-muted-foreground">{dayTitle(group.key, t)}</h3>
                    <ul className="divide-y divide-border">
                      {group.jobs.map((job) => (
                        <HistoryRow key={job.id} job={job} selected={job.id === selectedId} onOpen={() => open(job.id)} onRerun={() => retry.mutate(job.id, { onSuccess: () => toast.success(t("rerunDone")), onError: () => toast.error(t("actionFailed"), { description: `${t("actionCause")} ${t("actionHint")}` }) })} />
                      ))}
                    </ul>
                  </section>
                ))}
              </div>
            ) : null}
          </div>
          {current.pageCount > 1 ? (
            <Pagination
              page={current.page}
              pageCount={current.pageCount}
              onPageChange={setPage}
              labels={{
                previous: t("previous"),
                next: t("next"),
                summary: (p, total) => t("pageSummary", { page: p, total }),
                navLabel: t("navLabel"),
              }}
            />
          ) : null}
        </>
      )}

      {selectedId ? <JobDetail job={selectedJob.job} missing={selectedJob.isMissing} onClose={close} /> : null}
      <p className="text-xs text-muted-foreground">{t("tip")}</p>
    </div>
  );
}

export function HistoryPage() {
  const t = useT(messages);
  return (
    <Page width="wide" intro={t("intro")}>
      <Suspense fallback={<Skeleton className="h-10 w-full" />}>
        <HistoryScreen />
      </Suspense>
    </Page>
  );
}
