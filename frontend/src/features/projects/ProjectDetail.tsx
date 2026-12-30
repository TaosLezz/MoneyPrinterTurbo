"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { Suspense, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { ArrowLeft, Download, FolderOpen, GitCompare, RotateCcw, Trash2, XCircle } from "lucide-react";

import { PageWorkspace } from "@/components/layout/page";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { CompareVideos, type CompareItem } from "@/components/ui/media/CompareVideos";
import { VideoPlayer, type VideoPlayerHandle, type VideoTrack } from "@/components/ui/media/VideoPlayer";
import { SceneStrip, type Scene as StripScene } from "@/components/ui/media/SceneStrip";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";
import { useCancelJob, useRetryJob } from "@/lib/api/jobs";
import { formatDateTime, formatDuration, formatFileSize } from "@/lib/format";
import { useT } from "@/i18n";
import { engineSubtitle, jobActions, restoreHref } from "@/features/queue/logic";
import { StageList } from "@/components/ui/media/StageList";
import { PublishingBlock, JobLogPanel, JobStateBadge, JobProgressBlock } from "@/features/queue/JobDetail";
import { useDeleteProject, useProject, useRenameProject, useRevealProject, type ProjectDetail as ProjectDetailData } from "./api";
import { enginePanelFor } from "./engine-panels";
import { sceneLabel } from "./scene-label";
import { clampVersion, deleteSummary, projectRatio } from "./logic";
import { classicFacts, messages } from "./messages";
import type { Job, MediaRef } from "@/types/job";
import { isActiveJob } from "@/types/job";
import { aspectLabel } from "@/components/ui/media/time";
import { usePreferences } from "@/stores/preferences";

function Versions({ videos, current, onSelect }: { videos: MediaRef[]; current: number; onSelect: (index: number) => void }) {
  const t = useT(messages);
  if (videos.length === 0) return null;
  return (
    <section aria-labelledby="versions-title" className="flex flex-col gap-2">
      <h2 id="versions-title" className="text-sm font-medium">{t("versions")}</h2>
      <ul className="flex flex-col gap-1">
        {videos.map((file, index) => (
          <li key={file.url}>
            <button
              type="button"
              aria-pressed={index === current}
              onClick={() => onSelect(index)}
              className={`flex w-full items-center justify-between gap-2 rounded-md px-2 py-2 text-left text-sm hover:bg-hover focus-visible:bg-surface ${index === current ? "bg-surface" : ""}`}
            >
              <span className="relative pl-3">
                {index === current ? <span aria-hidden className="absolute inset-y-1 left-0 w-0.5 rounded-full bg-accent" /> : null}
                {t("version", { n: index + 1 })}
              </span>
              <span className="font-mono text-xs text-muted-foreground tabular-nums">
                {[file.duration ? formatDuration(file.duration) : null, aspectLabel(file.width, file.height)].filter(Boolean).join(" · ")}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What a file of the run is, when its name follows the engine's own pattern. */
function fileLabel(name: string) {
  if (/^combined-\d+\./.test(name)) return "filePicture" as const;
  if (/^final-\d+\./.test(name)) return "fileFinal" as const;
  if (/\.(srt|vtt)$/i.test(name)) return "subtitles" as const;
  if (/^(audio|custom-audio)/.test(name)) return "fileVoice" as const;
  return null;
}

function PropertyList({ job, file }: { job: Job; file: MediaRef | null }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const engine = engineSubtitle(job, locale);
  const fact = useT(classicFacts);
  const labels = new Map((Object.keys(classicFacts.vi) as (keyof typeof classicFacts.vi)[])
    .map((key) => [classicFacts.vi[key], fact(key)]));
  const classic = job.engine === "classic";
  const rows: [string, ReactNode][] = engine ? [[t("engineLabel"), engine]] : [];
  if (job.state !== "done") rows.push([t("stateLabel"), <JobStateBadge key="state" job={job} showDone />]);
  if (job.created_at) rows.push([t("createdAt"), formatDateTime(job.created_at * 1000)]);
  if (job.finished_at) rows.push([t("finishedAt"), formatDateTime(job.finished_at * 1000)]);
  if (file?.duration) rows.push([t("duration"), <span key="d" className="font-mono tabular-nums">{formatDuration(file.duration)}</span>]);
  const ratio = projectRatio(job);
  if (ratio) rows.push([t("ratio"), <span key="r" className="font-mono tabular-nums">{ratio}</span>]);
  if (file?.width && file.height) rows.push([t("resolution"), <span key="x" className="font-mono tabular-nums">{file.width} × {file.height}</span>]);
  if (file?.size) rows.push([t("fileSize"), <span key="z" className="font-mono tabular-nums">{formatFileSize(file.size)}</span>]);
  return (
    <dl className="grid grid-cols-[7rem_minmax(0,1fr)] items-baseline gap-x-4 gap-y-2 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
      {Object.entries(job.facts).filter(([key]) => !(ratio && key === classicFacts.vi.aspect)).map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="text-muted-foreground">{classic ? labels.get(key) ?? key : key}</dt>
          <dd className="min-w-0 wrap-anywhere">
            {classic && [classicFacts.vi.subtitles, classicFacts.vi.narration].includes(key) ? labels.get(value) ?? value : value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Title that renames in place: click, type, Enter saves, Escape cancels. */
function RenameTitle({ id, title }: { id: string; title: string }) {
  const t = useT(messages);
  const rename = useRenameProject();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(title);
  const clean = draft.trim();

  function save() {
    if (!clean || clean === title) {
      setEditing(false);
      return;
    }
    rename.mutate({ id, title: clean }, {
      onSuccess: () => setEditing(false),
      onError: (error) => toast.error(t("renameFailed"), { description: mutationErrorText(error) }),
    });
  }

  if (!editing) {
    return (
      <button type="button" onClick={() => { setDraft(title); setEditing(true); }} aria-label={`${t("renameLabel")}: ${title}`}
        className="min-w-0 max-w-full truncate rounded-md text-left text-lg font-semibold hover:underline focus-visible:underline">
        {title}
      </button>
    );
  }
  return (
    <form className="flex min-w-0 flex-1 items-center gap-2" onSubmit={(event) => { event.preventDefault(); save(); }}
      onKeyDown={(event) => { if (event.key === "Escape") setEditing(false); }}>
      <input autoFocus aria-label={t("renameLabel")} value={draft} maxLength={200} onChange={(event) => setDraft(event.target.value)}
        className="h-10 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-lg font-semibold focus-visible:outline-2 focus-visible:outline-accent" />
      <Button type="submit" size="sm" loading={rename.isPending} disabled={!clean}>{t("renameSave")}</Button>
      <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>{t("renameCancel")}</Button>
    </form>
  );
}

function Scenes({ scenes, current, onSeek }: { scenes: NonNullable<ProjectDetailData["scenes"]>; current: number; onSeek: (seconds: number) => void }) {
  const t = useT(messages);
  return (
    <section aria-labelledby="scenes-title" className="flex flex-col gap-2">
      <h2 id="scenes-title" className="text-sm font-medium">{t("scenesTitle")}</h2>
      <ol className="flex flex-col gap-0.5 text-sm">
        {scenes.map((scene, i) => (
          <li key={scene.index}>
            <button type="button" onClick={() => onSeek(scene.start ?? 0)} aria-current={i === current ? "true" : undefined}
              className={`relative flex w-full items-baseline justify-between gap-2 rounded-sm px-2 py-1.5 text-left hover:bg-surface ${i === current ? "bg-surface" : ""}`}>
              {i === current ? <span aria-hidden className="absolute inset-y-1 left-0 w-0.5 rounded-full bg-accent" /> : null}
              <span className="min-w-0 truncate" title={sceneLabel(scene)}>{sceneLabel(scene)}</span>
              <span className="shrink-0 font-mono text-xs text-muted-foreground tabular-nums">{formatDuration(scene.start)}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

function ProjectScreen({ id }: { id: string }) {
  const t = useT(messages);
  const router = useRouter();
  const detail = useProject(id);
  const retry = useRetryJob();
  const cancel = useCancelJob();
  const reveal = useRevealProject();
  const remove = useDeleteProject();
  const [version, setVersion] = useState(0);
  const [comparing, setComparing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const playerRef = useRef<VideoPlayerHandle>(null);
  const [playhead, setPlayhead] = useState(0);

  if (detail.isPending) {
    return (
      <div className="flex flex-col gap-4 p-4" aria-busy="true" aria-label={t("loading")}>
        <Skeleton className="aspect-video w-full max-w-4xl" />
        <Skeleton className="h-6 w-1/3" />
      </div>
    );
  }

  if (detail.isError) {
    const gone = detail.error instanceof ApiError && detail.error.status === 404;
    return gone ? (
      <EmptyState title={t("notFound")} description={t("notFoundHint")} action={<Link href="/projects" className={buttonVariants({ variant: "outline", size: "sm" })}>{t("backToList")}</Link>} />
    ) : (
      <ErrorState title={t("loadError")} cause={t("loadCause")} hint={t("loadHint")} retryLabel={t("retry")} onRetry={() => detail.refetch()} />
    );
  }

  const { project: job, files, can_reveal: canReveal, scenes, script, sources, findings, voices } = detail.data;
  const stripScenes: StripScene[] = (scenes ?? []).map((scene) => ({ id: String(scene.index), label: sceneLabel(scene), duration: Math.max(0, (scene.end ?? 0) - (scene.start ?? 0)) }));
  const currentScene = (scenes ?? []).reduce((found, scene, i) => ((scene.start ?? 0) <= playhead ? i : found), -1);
  const videos = job.outputs.filter((file) => file.kind === "video");
  const index = clampVersion(version, videos.length);
  const current = videos[index] ?? null;
  const subtitles: VideoTrack[] = files
    .filter((file) => /\.vtt$/i.test(file.name))
    .map((file) => ({ src: file.url, label: t("subtitles"), srcLang: "und" }));
  const actions = jobActions(job);
  const panel = enginePanelFor(job.engine);
  const seekPlayer = (sec: number) => playerRef.current?.seek(sec);
  const summary = deleteSummary(files);
  const others = job.outputs.filter((file) => file.kind !== "video");

  function run(action: () => Promise<unknown>, success?: string) {
    action().then(
      () => success && toast.success(success),
      () => undefined, // The mutation cache reports the failure.
    );
  }

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col gap-4 px-4 pb-6 pt-4 sm:px-6 lg:px-6">
        <header className="flex flex-wrap items-center gap-3 max-lg:contents">
          <Link href="/projects" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground max-lg:order-1">
            <ArrowLeft className="size-4" aria-hidden />
            {t("back")}
          </Link>
          <div className="flex w-full min-w-0 max-lg:order-2 lg:w-auto lg:flex-1">
            <RenameTitle key={job.title} id={job.id} title={job.title} />
          </div>
          <div className="max-lg:order-3"><JobStateBadge job={job} /></div>
          <div className="flex flex-wrap items-center gap-2 max-lg:order-4">
            {canReveal ? (
              <Button variant="outline" size="sm" onClick={() => reveal.mutate(job.id, {
                onError: (error) => toast.error(t("revealFailed"), { description: mutationErrorText(error) }),
              })}>
                <FolderOpen className="size-4" aria-hidden />
                {t("reveal")}
              </Button>
            ) : null}
            {restoreHref(job) ? (
              <Link href={restoreHref(job) ?? "/"} className={buttonVariants({ variant: "outline", size: "sm" })}>
                <RotateCcw className="size-4" aria-hidden />
                {t("restoreAction")}
              </Link>
            ) : null}
            {current ? (
              <a href={current.download} download className={buttonVariants({ size: "sm" })}>
                <Download className="size-4" aria-hidden />
                {t("downloadVideo")}
              </a>
            ) : null}
            {actions.retry ? (
              <Button size="sm" variant={current ? "outline" : "primary"} loading={retry.isPending} onClick={() => run(() => retry.mutateAsync(job.id).then((next) => router.replace(`/projects/${encodeURIComponent(next.id)}`)), t("retryDone"))}>
                <RotateCcw className="size-4" aria-hidden />
                {t("retryAction")}
              </Button>
            ) : null}
            {actions.cancel ? (
              <Button variant="outline" size="sm" onClick={() => run(() => cancel.mutateAsync(job.id).then(() => detail.refetch()))}>
                <XCircle className="size-4" aria-hidden />
                {t("cancelAction")}
              </Button>
            ) : null}
            {actions.remove ? (
              <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(true)} aria-label={`${t("delete")}: ${job.title}`}>
                <Trash2 className="size-4" aria-hidden />
              </Button>
            ) : null}
          </div>
        </header>

        <div className={`max-lg:contents lg:grid lg:grid-cols-[12rem_minmax(0,1fr)_17rem] lg:gap-6 ${panel?.place === "wide" ? "" : "lg:min-h-0 lg:flex-1"}`}>
          <aside className="order-5 flex min-h-0 flex-col gap-6 lg:order-none lg:overflow-y-auto" aria-label={t("versions")}>
            <Versions videos={videos} current={index} onSelect={setVersion} />
            {scenes && scenes.length > 0 ? <Scenes scenes={scenes} current={currentScene} onSeek={(sec) => playerRef.current?.seek(sec)} /> : null}
            {panel && panel.place === "scenes" ? <panel.Component job={job} seek={seekPlayer} /> : null}
            {videos.length >= 2 ? (
              <Button variant="outline" size="sm" aria-pressed={comparing} onClick={() => setComparing((v) => !v)}>
                <GitCompare className="size-4" aria-hidden />
                {comparing ? t("compareClose") : t("compare")}
              </Button>
            ) : null}
          </aside>

          <section className="order-3 flex min-h-0 min-w-0 flex-col gap-4 lg:order-none lg:overflow-y-auto" aria-label={t("player")}>
            {isActiveJob(job) ? (
              <div className="flex flex-col gap-4">
                <JobProgressBlock job={job} />
              </div>
            ) : null}
            {job.engine === "vietnamese" && job.state !== "done" && job.stages.length > 0 ? <StageList stages={job.stages} label={t("stages")} /> : null}
            {current ? (
              comparing && videos.length >= 2 ? (
                <div className="flex flex-col gap-2">
                  <p className="text-xs text-muted-foreground">{t("compareHelp")}</p>
                  <CompareVideos
                    items={videos.map((file, i) => ({
                      id: file.url,
                      label: t("version", { n: i + 1 }),
                      media: file,
                      facts: <span className="font-mono text-xs tabular-nums">{formatDuration(file.duration)} · {formatFileSize(file.size)}</span>,
                    })) satisfies CompareItem[]}
                  />
                </div>
              ) : (
                <div className="flex flex-col gap-3">
                  <VideoPlayer
                    key={current.url}
                    ref={playerRef}
                    onTime={setPlayhead}
                    showDownload={false}
                    media={current}
                    poster={current.poster}
                    tracks={subtitles.length ? subtitles : undefined}
                    label={job.title}
                    className="w-full"
                  />
                  {stripScenes.length > 0 ? <SceneStrip scenes={stripScenes} currentTime={playhead} onSeek={(sec) => playerRef.current?.seek(sec)} /> : null}
                </div>
              )
            ) : (
              <EmptyState title={t("noOutput")} />
            )}
            <section aria-labelledby="files-title" className="flex flex-col gap-2 pt-2">
              <h2 id="files-title" className="text-sm font-medium">{t("files")}</h2>
              {files.length === 0 && others.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("noFiles")}</p>
              ) : (
                <ul className="divide-y divide-border">
                  {[...files, ...others.filter((file) => !files.some((f) => f.url === file.url))].map((file) => (
                    <li key={file.url} className="flex items-center justify-between gap-3 py-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm">{fileLabel(file.name) ? t(fileLabel(file.name)!) : file.name}</p>
                        <p className="font-mono text-xs text-muted-foreground tabular-nums">
                          {[fileLabel(file.name) ? file.name : null, formatFileSize(file.size), file.duration ? formatDuration(file.duration) : null, aspectLabel(file.width, file.height)].filter(Boolean).join(" · ")}
                        </p>
                      </div>
                      <a href={file.download} download className={buttonVariants({ variant: "ghost", size: "sm" })}>
                        <Download className="size-4" aria-hidden />
                        {t("download")}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
              <p className="flex flex-wrap gap-x-4 text-xs">
                <Link href={`/queue?job=${encodeURIComponent(job.id)}`} className="text-muted-foreground underline-offset-4 hover:underline">{t("queueLink")}</Link>
                <Link href={`/history?job=${encodeURIComponent(job.id)}`} className="text-muted-foreground underline-offset-4 hover:underline">{t("historyLink")}</Link>
              </p>
              {job.has_log ? (
                <details open={job.state === "failed"} className="flex flex-col gap-2">
                  <summary className="cursor-pointer text-sm text-muted-foreground hover:text-foreground">{t("techLog")}</summary>
                  <JobLogPanel job={job} />
                </details>
              ) : null}
            </section>
          </section>

          <aside className="order-6 flex min-h-0 flex-col gap-6 lg:order-none lg:overflow-y-auto" aria-label={t("properties")}>
            <section aria-labelledby="props-title" className="flex flex-col gap-3">
              <h2 id="props-title" className="text-sm font-medium">{t("properties")}</h2>
              <PropertyList job={job} file={current} />
            </section>
            <PublishingBlock job={job} />
            {job.problem ? (
              <ErrorState title={t("cause")} cause={job.problem.message} hint={job.problem.hint ? `${t("advice")}: ${job.problem.hint}` : undefined} />
            ) : null}
            {voices && voices.length > 0 ? (
              <section aria-label={t("voicesTitle")} className="flex flex-col gap-1 text-sm">
                <h2 className="text-sm font-medium">{t("voicesTitle")}</h2>
                <p>{voices.map((voice) => voice.name).join(", ")}</p>
              </section>
            ) : null}
            {script ? (
              <section aria-labelledby="script-title" className="flex flex-col gap-2">
                <h2 id="script-title" className="text-sm font-medium">{t("scriptTitle")}</h2>
                <p className="max-h-60 overflow-y-auto whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{script}</p>
              </section>
            ) : null}
            {sources && sources.length > 0 ? (
              <section aria-labelledby="sources-title" className="flex flex-col gap-2">
                <h2 id="sources-title" className="text-sm font-medium">{t("sourcesTitle")}</h2>
                <ul className="flex flex-col gap-1 text-sm">
                  {sources.map((source, i) => (
                    <li key={`${source.name}-${i}`} className="min-w-0">
                      <p className="truncate" title={source.name}>{source.name}</p>
                      {source.licence ? <p className="truncate text-xs text-muted-foreground">{source.licence}</p> : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            {findings && findings.length > 0 ? (
              <section aria-labelledby="findings-title" className="flex flex-col gap-2">
                <h2 id="findings-title" className="text-sm font-medium">{t("findingsTitle")}</h2>
                <ul className="flex flex-col gap-2 text-sm">
                  {findings.map((finding, i) => (
                    <li key={i} className={finding.level === "warning" ? "text-warning" : "text-muted-foreground"}>{finding.text}</li>
                  ))}
                </ul>
              </section>
            ) : null}
            {panel && panel.place === "properties" ? <panel.Component job={job} seek={seekPlayer} /> : null}
          </aside>
          {panel && panel.place === "wide" ? (
            <div className="order-7 min-w-0 lg:order-none lg:col-span-3">
              <panel.Component job={job} seek={seekPlayer} />
            </div>
          ) : null}
        </div>
      </div>

      <Dialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <DialogContent
          title={t("deleteTitle", { title: job.title })}
          description={t("deleteWarning")}
          footer={
            <>
              <Button variant="outline" onClick={() => setConfirmDelete(false)}>{t("cancel")}</Button>
              <Button
                variant="danger"
                loading={remove.isPending}
                onClick={() =>
                  remove.mutate(job.id, {
                    onSuccess: () => {
                      toast.success(t("deleted"));
                      router.push("/projects");
                    },
                    onError: (error) => toast.error(t("deleteFailed"), { description: mutationErrorText(error) }),
                  })
                }
              >
                {t("deleteConfirm")}
              </Button>
            </>
          }
        >
          {summary.count === 0 ? (
            <p className="text-sm text-muted-foreground">{t("deleteNoFiles")}</p>
          ) : (
            <div className="flex flex-col gap-2">
              <p className="text-sm">{t("deleteIntro")}</p>
              <ul className="max-h-60 divide-y divide-border overflow-y-auto rounded-md border border-border">
                {summary.lines.map((line) => (
                  <li key={line} className="truncate px-3 py-2 font-mono text-xs">{line}</li>
                ))}
              </ul>
              <p className="font-mono text-xs text-muted-foreground tabular-nums">{t("deleteTotal", { count: summary.count, size: formatFileSize(summary.bytes) })}</p>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </PageWorkspace>
  );
}

/** The route segment may still be percent-encoded ("creative%3A…"); decode it once. */
export function decodeProjectId(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export function ProjectDetailPage({ id }: { id: string }) {
  return (
    <Suspense fallback={<Skeleton className="h-40 w-full" />}>
      <ProjectScreen id={decodeProjectId(id)} />
    </Suspense>
  );
}
