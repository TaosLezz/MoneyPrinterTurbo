"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Film, Upload } from "lucide-react";

import { Page, PageWorkspace } from "@/components/layout/page";
import { Button, buttonVariants, Disclosure, EmptyState, ErrorState, InlineAlert, Label, SegmentedControl, Select, Skeleton } from "@/components/ui";
import { FileDrop, JobProgress, Thumbnail, VideoPlayer, type MediaRef, type VideoPlayerHandle } from "@/components/ui/media";
import { useCancelJob, useJob } from "@/lib/api/jobs";
import { uploadFile, type UploadProgress } from "@/lib/upload";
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
import { bytesText, clock, dbfs, errorText, fileProblem, hintOf, LIMIT_BYTES, newKey, seconds } from "./logic";

type Source = "library" | "upload";
type Uploaded = { id: string; media: MediaRef; name: string };

const FILE_RULES = { accept: [".mp4"], maxBytes: LIMIT_BYTES };
const ACTIVE = ["queued", "running"];

export function AnalysisPage() {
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
    if (source === "library" && !name) return setFormError("Chọn video cần phân tích.");
    if (source === "upload" && !uploaded) return setFormError("Chọn một video MP4 để tải lên.");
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
      <Page width="wide" intro="Chọn một video mẫu. Máy đọc cảnh, nhịp, âm thanh và các điểm cần xem lại. Không gọi API." className="pb-24">
        <div className="grid gap-8 lg:grid-cols-[minmax(0,400px)_minmax(0,1fr)] xl:gap-12">
          <section aria-labelledby="analysis-form" className="flex min-w-0 flex-col gap-6">
            <h2 id="analysis-form" className="sr-only">Chọn video</h2>
            <SegmentedControl
              label="Nguồn video"
              value={source}
              onValueChange={(v) => { setSource(v as Source); setFormError(null); }}
              options={[
                { value: "library", label: "Từ thư viện" },
                { value: "upload", label: "Tải video lên" },
              ]}
              fullWidth
            />

            {options.isError ? (
              <ErrorState title="Không đọc được cài đặt phân tích" cause={errorText(options.error)} onRetry={() => void options.refetch()} />
            ) : null}
            {source === "library" ? (
              options.isLoading ? <Skeleton className="h-10 w-full" /> : videos.length === 0 ? (
                <EmptyState
                  icon={<Film className="size-5" aria-hidden />}
                  title="Chưa có video trong thư viện"
                  description="Tải một video MP4 lên, hoặc dựng một phim trước rồi quay lại đây."
                  action={<Button variant="secondary" size="sm" onClick={() => setSource("upload")} icon={<Upload className="size-4" aria-hidden />}>Tải video lên</Button>}
                />
              ) : (
                <div className="flex flex-col gap-2">
                  <Label htmlFor="analysis-video">Video cần phân tích</Label>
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
                <Label>Video MP4</Label>
                <FileDrop
                  label="Chọn video MP4"
                  rules={FILE_RULES}
                  hint="MP4 H.264, tối đa 150 MB, 120 giây và 4K."
                  value={uploaded?.media ?? null}
                  upload={async (file, opts) => {
                    const problem = fileProblem(file);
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
              <Button size="lg" onClick={onAnalyse} disabled={!ready?.can_run || !canStart || busy} loading={start.isPending}>
                Phân tích video
              </Button>
              <p className="text-xs leading-5 text-muted-foreground">
                Xử lý trên máy với FFmpeg. Không gọi API. Ảnh trích từ video bạn tải lên; chỉ dùng video bạn có quyền sử dụng.
              </p>
              {start.error ? <InlineAlert tone="danger" title={errorText(start.error)}>{hintOf(start.error)}</InlineAlert> : null}
            </div>

            <Disclosure title="Giới hạn và cách đọc" description="Video từ 0,5 đến 120 giây, tối đa 4K.">
              <div className="flex flex-col gap-2 pt-2 text-sm leading-6 text-muted-foreground">
                <p>Chỉ nhận MP4 H.264, tối đa 150 MB, 120 giây và 4K.</p>
                <p>Cảnh được tách theo thay đổi của hình. Âm thanh chỉ đo mức âm và khoảng lặng; máy không nhận dạng lời nói.</p>
              </div>
            </Disclosure>
          </section>

          <section aria-labelledby="analysis-result" className="flex min-w-0 flex-col gap-8">
            <h2 id="analysis-result" className="text-sm font-medium text-muted-foreground">Báo cáo</h2>
            {running ? (
              <div className="flex flex-col gap-4">
                <JobProgress job={running} />
                <div><Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(running.id)}>Dừng</Button></div>
              </div>
            ) : null}
            {failed ? (
              <ErrorState title={failed.state === "cancelled" ? "Đã dừng phân tích" : "Chưa phân tích được video"} cause={failed.problem?.message} hint={failed.problem?.hint} onRetry={onAnalyse} />
            ) : null}
            {report && shownRun ? <Report report={report} run={shownRun} local={localOf(shownRun.job.id)} player={player} /> : null}
            {!running && !failed && !report ? (
              <EmptyState
                icon={<Film className="size-5" aria-hidden />}
                title="Báo cáo sẽ hiện ở đây"
                description="Gồm thời lượng, số cảnh, nhịp cắt, âm thanh, các điểm cần xem lại và tệp để tải về."
              />
            ) : null}

            <div className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">Đã phân tích</h3>
              {history.isLoading ? <Skeleton className="h-16 w-full" /> : null}
              {history.data && history.data.length === 0 ? <p className="text-sm text-muted-foreground">Chưa có lượt phân tích nào.</p> : null}
              {history.data && history.data.length > 0 ? (
                <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
                  {history.data.map((item) => (
                    <li key={item.job.id}>
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
                        onClick={() => { setViewLocal(localOf(item.job.id)); setRunId(null); }}
                      >
                        <span className="truncate">{item.source_label || item.job.title}</span>
                        <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{item.report ? clock(item.report.duration) : item.job.state === "done" ? "" : "Đang xử lý"}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </section>
        </div>
      </Page>
    </PageWorkspace>
  );
}

function Report({ report, run, local, player }: { report: AnalysisReport; run: AnalysisRun; local: string; player: React.RefObject<VideoPlayerHandle | null> }) {
  const shots = report.shots;
  const average = report.rhythm.average_seconds;
  const jump = (at: number) => player.current?.seek(at);
  return (
    <div className="flex flex-col gap-8">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
        <Metric label="Thời lượng" value={clock(report.duration)} />
        <Metric label="Số cảnh" value={String(report.rhythm.shot_count)} />
        <Metric label="Trung bình mỗi cảnh" value={seconds(average)} />
        <Metric label="Lần cắt mỗi phút" value={report.rhythm.shot_count > 1 ? report.rhythm.cuts_per_minute.toFixed(1).replace(".", ",") : "0"} />
      </dl>
      <p className="text-sm text-muted-foreground">
        {report.source_label} · {report.width} × {report.height} px
      </p>

      {run.source ? (
        <VideoPlayer ref={player} media={run.source} label="Video đã phân tích" className="max-w-2xl" />
      ) : null}
      {run.wave ? (
        <div className="flex flex-col gap-2">
          <Thumbnail src={run.wave.url} kind="image" alt="Sóng âm và các điểm chuyển cảnh" aspect={960 / 94} />
          <p className="text-xs text-muted-foreground">Vạch cam là điểm chuyển cảnh. Âm thanh: {audioLine(report)}.</p>
        </div>
      ) : null}

      <section aria-labelledby="findings" className="flex flex-col gap-3">
        <h3 id="findings" className="text-sm font-medium">Điểm cần xem lại</h3>
        {report.findings.length === 0 ? (
          <p className="text-sm text-muted-foreground">Không có cảnh nào cần xem lại.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {report.findings.map((f, i) => (
              <li key={`${f.shot_id}-${f.kind}-${i}`}>
                <button
                  type="button"
                  onClick={() => jump(f.at)}
                  className="flex w-full items-baseline gap-3 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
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
        <h3 id="shots" className="text-sm font-medium">Các cảnh</h3>
        <ol className="flex flex-col divide-y divide-border">
          {shots.map((shot) => {
            const strip = run.strips.find((s) => s.shot_id === shot.id);
            return (
              <li key={shot.id} className="grid grid-cols-[120px_minmax(0,1fr)] gap-4 py-3 sm:grid-cols-[180px_minmax(0,1fr)]">
                <button type="button" onClick={() => jump(shot.start)} className="group flex flex-col gap-1 text-left focus-visible:outline-2 focus-visible:outline-ring" aria-label={`Cảnh ${shot.id}, phát từ ${clock(shot.start)}`}>
                  {strip ? <Thumbnail src={strip.image.url} kind="image" alt="" aspect={3.2} /> : null}
                </button>
                <div className="flex min-w-0 flex-col gap-1 text-sm">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-medium">Cảnh {String(shot.id).padStart(2, "0")}</span>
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
        <h3 id="sound" className="text-sm font-medium">Âm thanh</h3>
        <p className="text-sm text-muted-foreground">{audioLine(report)}</p>
        {report.audio.pauses.length > 0 ? (
          <p className="text-sm tabular-nums text-muted-foreground">
            Khoảng lặng dưới −35 dBFS: {report.audio.pauses.map((p) => `${seconds(p.start)}–${seconds(p.end)}`).join(", ")}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="save" className="flex flex-col gap-3 border-t border-border pt-6">
        <h3 id="save" className="text-sm font-medium">Lưu báo cáo</h3>
        <div className="flex flex-wrap gap-2">
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "html")} download>Tải HTML</a>
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "pdf")} download>Tải PDF</a>
          <a className={buttonVariants({ variant: "secondary", size: "sm" })} href={exportHref(local, "json")} download>Tải JSON</a>
        </div>
        <p className="text-xs leading-5 text-muted-foreground">HTML và PDF chứa ảnh trích từ video. JSON chỉ chứa số liệu và mốc thời gian.</p>
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono text-lg tabular-nums">{value}</dd>
    </div>
  );
}

function audioLine(report: AnalysisReport): string {
  const audio = report.audio;
  if (!audio.present) return "Không có âm thanh";
  const tempo = audio.bpm_est ? `khoảng ${audio.bpm_est} BPM (ước tính)` : "nhịp chưa rõ";
  return `đỉnh ${dbfs(audio.peak_dbfs)} · RMS ${dbfs(audio.rms_dbfs)} · ${audio.pauses.length} khoảng lặng · ${tempo}`;
}
