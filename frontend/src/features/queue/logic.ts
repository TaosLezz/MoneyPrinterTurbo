import type { Job } from "@/types/job";
import { isActiveJob } from "@/types/job";
import { translate, type Locale } from "@/i18n";
import { messages } from "./messages";

/** Plain names of the engines. Unknown engines are called "Việc khác", never by their internal id. */
const ENGINE_LABELS: Record<string, keyof typeof messages.vi> = {
  classic: "engineClassic",
  vietnamese: "engineVietnamese",
  creative: "engineCreative",
  "local-series": "engineSeries",
  anime: "engineAnime",
  "sample-analysis": "engineAnalysis",
  "voice-preview": "enginePreview",
  "voice-clone": "engineClone",
  trends: "engineTrends",
};

export function engineLabel(engine: string, locale: Locale = "vi"): string {
  return translate(messages, locale)(ENGINE_LABELS[engine] ?? "engineOther");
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

/** Engines that the Studio knows by name, in the order the menus show them. */
export const KNOWN_ENGINES = Object.keys(ENGINE_LABELS);

/** Engines whose runs are videos (projects). Mirrors `makes_video` in app/studio; the backend decides. */
export const VIDEO_ENGINES: readonly string[] = ["creative", "classic", "vietnamese", "local-series", "anime", "sitcom", "product-ad"];

export function isVideoEngine(engine: string): boolean {
  return VIDEO_ENGINES.includes(engine);
}

/**
 * Where "Dùng lại cấu hình" goes: the Create screen with the saved settings of a classic run.
 * Only classic runs keep settings that can be restored; other engines return null (no button).
 */
export function restoreHref(job: Pick<Job, "id" | "engine">): string | null {
  const prefix = "classic:";
  if (job.engine !== "classic" || !job.id.startsWith(prefix)) return null;
  const taskId = job.id.slice(prefix.length);
  if (!taskId) return null;
  return `/create/sources?restore=${encodeURIComponent(taskId)}`;
}

/** Log lines that name a problem. Used by the "only errors" filter. */
const PROBLEM_LINE = /error|traceback|exception|failed|warn|lỗi|thất bại|cảnh báo/i;

export function filterLogText(text: string, onlyProblems: boolean): string {
  if (!onlyProblems) return text;
  return text.split("\n").filter((line) => PROBLEM_LINE.test(line)).join("\n");
}

/** Elapsed time in plain words for people: "45 giây", "3 phút", "1 giờ 2 phút". */
export function elapsedWords(seconds: number | null | undefined, locale: Locale = "vi"): string | null {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) return null;
  const t = translate(messages, locale);
  const total = Math.floor(seconds);
  if (total < 60) return t("seconds", { count: total });
  const minutes = Math.floor(total / 60);
  if (minutes < 60) return t("minutes", { count: minutes });
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? t("hoursMinutes", { hours, minutes: rest }) : t("hours", { count: hours });
}

/** Batch children sit right under their batch (parent_id) in the same list; other jobs keep their order. */
export function groupChildrenUnderParents<T extends Pick<Job, "id" | "parent_id">>(jobs: T[]): T[] {
  const ids = new Set(jobs.map((job) => job.id));
  const children = new Map<string, T[]>();
  const roots: T[] = [];
  for (const job of jobs) {
    if (job.parent_id && ids.has(job.parent_id)) {
      children.set(job.parent_id, [...(children.get(job.parent_id) ?? []), job]);
    } else {
      roots.push(job);
    }
  }
  return roots.flatMap((root) => [root, ...(children.get(root.id) ?? [])]);
}
