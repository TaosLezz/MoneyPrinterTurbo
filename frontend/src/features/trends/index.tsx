"use client";
import { mutationErrorText } from "@/features/mutation-error";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button, EmptyState, ErrorState, Skeleton, Spinner, Switch, InlineAlert } from "@/components/ui";
import { Page } from "@/components/layout/page";
import { formatDateTime } from "@/lib/format";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { JobLine } from "./job-line";
import { VideoList } from "./video-list";
import { VideoDetail } from "./video-detail";
import {
  FINAL_JOB_STATES, useSetWeekly, useStartScan, useTrendJob, useTrendReadiness, useTrendSettings, useTrendVideos,
} from "./api";

export function TrendsPage() {
  const t = useT(messages);
  const qc = useQueryClient();
  const settings = useTrendSettings();
  const setWeekly = useSetWeekly();
  const videos = useTrendVideos("");
  const readiness = useTrendReadiness();
  const scan = useStartScan();
  const [selected, setSelected] = useState<string | null>(null);
  const [scanJobId, setScanJobId] = useState<string | null>(null);
  const scanJob = useTrendJob(scanJobId);

  const scanFinal = Boolean(scanJob.data && FINAL_JOB_STATES.includes(scanJob.data.state));
  useEffect(() => {
    if (scanFinal) {
      void qc.invalidateQueries({ queryKey: ["trends", "videos"] });
    }
  }, [scanFinal, qc]);

  const list = videos.data?.items ?? [];
  // Keep the choice if it still exists; otherwise the first video is shown.
  const current = list.find((v) => v.id === selected)?.id ?? list[0]?.id ?? null;
  const scanning = Boolean(scanJobId && !scanFinal) || scan.isPending;
  const startScan = () => scan.mutate(undefined, { onSuccess: (job) => setScanJobId(job.job_id) });

  return (
    <Page
      width="wide"
      intro={t("intro")}
      actions={
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-secondary-foreground">
            <Switch
              checked={settings.data?.weekly ?? false}
              disabled={!settings.data || setWeekly.isPending}
              onCheckedChange={(v) => setWeekly.mutate(v)}
              aria-label={t("weekly")}
            />
            <span>{t("weekly")}</span>
          </label>
          {/* One main action: with an empty list the empty state carries the only scan button. */}
          {videos.data && list.length === 0 ? null : (
            <Button variant="primary" loading={scanning} disabled={scanning} onClick={startScan}>
              {scanning ? t("scanning") : t("scan")}
            </Button>
          )}
        </div>
      }
    >
      <div className="flex flex-col gap-2">
        <p className="text-xs text-muted-foreground">
          {settings.data?.weekly === false ? t("weeklyOff") : t("weeklyOn")} {t("scanHint")}
        </p>
        <JobLine job={scanJob.data} />
        {scan.isError ? <InlineAlert tone="danger">{mutationErrorText(scan.error)}</InlineAlert> : null}
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <section aria-labelledby="trend-list-title" className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h2 id="trend-list-title" className="text-sm font-medium text-foreground">{t("listTitle")}</h2>
            {videos.data ? (
              <span className="text-xs text-muted-foreground">
                {t("listCount", { count: videos.data.total })}
                {videos.data.updated_at ? ` · ${t("listUpdated", { time: formatDateTime(new Date(videos.data.updated_at)) })}` : ""}
              </span>
            ) : null}
          </div>
          {videos.isPending ? (
            <div className="flex flex-col gap-2" aria-busy="true" aria-label={t("listLoading")}>
              <Skeleton className="h-16 w-full" /><Skeleton className="h-16 w-full" /><Skeleton className="h-16 w-full" />
            </div>
          ) : videos.isError ? (
            <ErrorState title={t("listError")} hint={t("listErrorHint")} retryLabel={t("retry")} onRetry={() => void videos.refetch()} />
          ) : list.length === 0 ? (
            <EmptyState title={t("listEmpty")} description={t("listEmptyHint")}
              action={<Button variant="primary" loading={scanning} disabled={scanning} onClick={startScan}>{t("scan")}</Button>} />
          ) : (
            <VideoList videos={list} selected={current} onSelect={setSelected} />
          )}
        </section>

        <section aria-label={t("nextTitle")} className="min-w-0">
          {current ? (
            <VideoDetail key={current} videoId={current} ready={readiness.data} />
          ) : videos.isPending ? (
            <Spinner label={t("listLoading")} />
          ) : (
            <p className="text-sm text-muted-foreground">{t("noSelection")}</p>
          )}
        </section>
      </div>
    </Page>
  );
}
