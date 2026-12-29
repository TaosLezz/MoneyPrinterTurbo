import type { Job } from "@/types/job";
import { isActiveJob } from "@/types/job";

/** Plain names of the engines. Unknown engines are called "Việc khác", never by their internal id. */
const ENGINE_LABELS: Record<string, string> = {
  classic: "Video từ chủ đề",
  vietnamese: "Video tiếng Việt",
  creative: "Phim nhiều cảnh",
  "local-series": "Phim nhiều tập",
  anime: "Hoạt hình",
  "sample-analysis": "Phân tích video mẫu",
  "voice-preview": "Nghe thử giọng",
  "voice-clone": "Tạo giọng nói",
  trends: "Xu hướng",
};

export function engineLabel(engine: string): string {
  return ENGINE_LABELS[engine] ?? "Việc khác";
}

export const FINISHED_STATES = ["done", "failed", "cancelled", "interrupted"] as const;

export function isFinishedJob(job: Pick<Job, "state">): boolean {
  return (FINISHED_STATES as readonly string[]).includes(job.state);
}

/** Seconds since 1970 of the moment a job ended, or its creation when unknown. */
export function endedAt(job: Pick<Job, "finished_at" | "created_at">): number {
  return job.finished_at ?? job.created_at ?? 0;
}

export type QueueSections = {
  running: Job[];
  waiting: Job[];
  ended: Job[];
};

/**
 * Splits the list the way the queue shows it.
 * - running: state running, newest start first.
 * - waiting: queued, in the order they will start (oldest first).
 * - ended: finished since `lastVisit` (seconds). Without a visit, the last 24 hours.
 */
export function splitQueue(jobs: Job[], lastVisit: number | null, now: number): QueueSections {
  const since = lastVisit ?? now - 24 * 3600;
  const running = jobs
    .filter((job) => job.state === "running")
    .sort((a, b) => (b.started_at ?? b.created_at ?? 0) - (a.started_at ?? a.created_at ?? 0));
  const waiting = jobs
    .filter((job) => job.state === "queued")
    .sort((a, b) => (a.created_at ?? 0) - (b.created_at ?? 0));
  const ended = jobs
    .filter((job) => isFinishedJob(job) && endedAt(job) >= since)
    .sort((a, b) => endedAt(b) - endedAt(a));
  return { running, waiting, ended };
}

/** The 1-based place of a waiting job, or null when it is not waiting. */
export function waitingPlace(jobs: Job[], job: Job): number | null {
  const index = splitQueue(jobs, null, 0).waiting.findIndex((item) => item.id === job.id);
  return index === -1 ? null : index + 1;
}

/**
 * Text for the ruler: the engine's percentage when it measures one, otherwise null
 * (the screen then shows the stage name only). Never invents a number.
 */
export function measuredPercent(progress: number | null | undefined): number | null {
  if (progress === null || progress === undefined || !Number.isFinite(progress)) return null;
  return Math.round(Math.min(1, Math.max(0, progress)) * 100);
}

/** Which action the job allows, in the order a person needs them. */
export function jobActions(job: Job): { cancel: boolean; retry: boolean; remove: boolean } {
  return {
    cancel: Boolean(job.can_cancel) && isActiveJob(job),
    retry: Boolean(job.can_retry) && isFinishedJob(job) && job.state !== "done",
    remove: Boolean(job.can_delete) && isFinishedJob(job),
  };
}

/** The last seen moment is stored in seconds. Read it back defensively. */
export function parseLastVisit(raw: string | null): number | null {
  if (raw === null) return null;
  const value = Number(raw);
  return Number.isFinite(value) && value > 0 ? value : null;
}
