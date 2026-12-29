"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Download, Swords } from "lucide-react";

import { Button, EmptyState, ErrorState, InlineAlert, SegmentedControl } from "@/components/ui";
import { JobProgress, VideoPlayer } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useCancelJob, useJob } from "@/lib/api/jobs";
import { useT } from "@/i18n";
import { localOf, useDuelHistory, useDuelOptions, useDuelRender, useDuelRun } from "./api";
import { errorText, hintOf, newKey } from "./logic";
import { HistoryList, percentOf, useStateText, useWhen } from "./parts";
import { messages } from "./messages";

type Palette = "sunset" | "moon";
type Draft = { palette: Palette };

const DRAFT_KEY = "anime.duel.draft";
const DRAFT_VERSION = 1;
const ACTIVE = ["queued", "running"];

function isDraft(value: unknown): value is Draft {
  return !!value && typeof value === "object" && ((value as Draft).palette === "sunset" || (value as Draft).palette === "moon");
}

/** The sword duel on the lake: a fixed 2D film with a real frame progress, a player and a download. */
export function DuelMode() {
  const t = useT(messages);
  const stateText = useStateText();
  const when = useWhen();
  const options = useDuelOptions();
  const history = useDuelHistory();
  const draft = useLocalDraft<Draft>({ key: DRAFT_KEY, version: DRAFT_VERSION, initial: { palette: "sunset" }, validate: isDraft });
  const [runId, setRunId] = React.useState<string | null>(null);
  const [viewLocal, setViewLocal] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const queryClient = useQueryClient();
  const render = useDuelRender();
  const job = useJob(runId);
  const cancel = useCancelJob();
  const runLocal = runId ? localOf(runId) : viewLocal;
  const finishedNow = job.data?.state === "done";
  const run = useDuelRun(runLocal, Boolean(viewLocal) || finishedNow);

  const running = job.data && ACTIVE.includes(job.data.state) ? job.data : null;
  const failed = job.data && ["failed", "interrupted", "cancelled"].includes(job.data.state) ? job.data : null;
  const finished = job.data?.state === "done" ? job.data : null;
  React.useEffect(() => {
    if (finished) void queryClient.invalidateQueries({ queryKey: ["anime", "duel", "history"] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished?.id]);

  const ready = options.data;
  const blocked = ready && !ready.can_render ? ready : null;
  const shown = finished || viewLocal ? run.data : undefined;
  const video = shown?.video ?? null;

  function onRender() {
    if (!ready?.can_render || running) return;
    setError(null);
    render.mutate(
      { palette: draft.value.palette, idempotency_key: newKey("duel-run") },
      { onSuccess: (j) => { setRunId(j.id); setViewLocal(null); }, onError: (e) => setError(errorText(e, t("genericError"))) },
    );
  }

  const percent = percentOf(running?.progress);
  const lightLabel = draft.value.palette === "moon" ? t("duMoon") : t("duSunset");

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)] xl:gap-12">
      <section aria-label={t("duTitle")} className="flex min-w-0 flex-col gap-6">
        <p className="text-sm leading-6 text-muted-foreground">{t("duSpec")}</p>
        <SegmentedControl
          label={t("duLight")}
          value={draft.value.palette}
          onValueChange={(v) => draft.set(() => ({ palette: v as Palette }))}
          options={[{ value: "sunset", label: t("duSunset") }, { value: "moon", label: t("duMoon") }]}
          fullWidth
        />
        {blocked ? (
          <InlineAlert tone="warning" title={blocked.blocked_reason}>
            {blocked.readiness.find((c) => !c.ok)?.action || t("duMissingFfmpeg")}
          </InlineAlert>
        ) : null}
        <div className="flex flex-col gap-2">
          <Button size="lg" variant="primary" onClick={onRender} disabled={!ready?.can_render || Boolean(running) || render.isPending} loading={render.isPending} icon={<Swords className="size-4" aria-hidden />}>
            {t("duRender")}
          </Button>
          {error ? <InlineAlert tone="danger" title={error}>{hintOf(render.error)}</InlineAlert> : null}
        </div>
      </section>

      <section aria-label={t("duPlayer")} className="flex min-w-0 flex-col gap-6">
        <h2 className="text-base font-medium text-foreground">{t("duPlayer")}</h2>
        {running ? (
          <div className="flex flex-col gap-4">
            <JobProgress job={running} />
            <p className="text-sm tabular-nums text-muted-foreground" aria-live="polite">
              {percent !== null ? t("duProgress", { percent }) : running.stage}
            </p>
            <div>
              <Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(running.id)}>{t("stop")}</Button>
            </div>
          </div>
        ) : null}
        {failed ? (
          <ErrorState title={failed.state === "cancelled" ? t("duCancelled") : t("duFailed")} cause={failed.problem?.message} hint={failed.problem?.hint || t("duFailedHint")} onRetry={onRender} />
        ) : null}
        {video ? (
          <div className="flex flex-col gap-5">
            <VideoPlayer media={video} label={t("duPlayer")} className="max-w-2xl" />
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" icon={<Download className="size-4" aria-hidden />} onClick={() => window.open(video.download, "_blank")}>
                {t("duDownload")}
              </Button>
              <span className="text-xs text-muted-foreground">{shown?.palette_label ?? lightLabel}</span>
            </div>
          </div>
        ) : null}
        {!running && !failed && !video ? (
          <EmptyState icon={<Swords className="size-5" aria-hidden />} title={t("duEmptyTitle")} description={t("duEmptyDesc")} />
        ) : null}

        <HistoryList
          heading={t("duHistory")}
          emptyText={t("duHistoryEmpty")}
          loading={history.isLoading}
          items={history.data?.map((item) => ({
            key: item.job.id,
            title: t("duHistoryItem", { light: item.palette_label }),
            when: when(item.job.created_at),
            state: stateText(item.job.state),
          }))}
          onOpen={(key) => { setViewLocal(localOf(key)); setRunId(null); }}
        />
      </section>
    </div>
  );
}
