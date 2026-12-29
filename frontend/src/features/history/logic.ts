import { matchesQuery } from "@/components/ui/search-text";
import { engineLabel, isFinishedJob, isVideoEngine } from "@/features/queue/logic";
import type { Job } from "@/types/job";
import type { Locale } from "@/i18n";

export type HistoryResult = "all" | "done" | "failed" | "cancelled";

export type HistoryFilter = {
  engine: string | null;
  result: HistoryResult;
  search: string;
};

/** "Kết quả" groups: done is a result, failed and interrupted are failures, cancelled is its own. */
export function resultOf(job: Pick<Job, "state">): Exclude<HistoryResult, "all"> | null {
  if (job.state === "done") return "done";
  if (job.state === "failed" || job.state === "interrupted") return "failed";
  if (job.state === "cancelled") return "cancelled";
  return null;
}

/** Only ended runs belong in history. Active work stays in the queue. */
export function historyJobs(jobs: Job[]): Job[] {
  return jobs.filter(isFinishedJob);
}

/** Newest end first. A job without an end time uses its creation time. */
export function sortHistory(jobs: Job[]): Job[] {
  return jobs.slice().sort((a, b) => (b.finished_at ?? b.created_at ?? 0) - (a.finished_at ?? a.created_at ?? 0));
}

export function filterHistory(jobs: Job[], filter: HistoryFilter, locale: Locale = "vi"): Job[] {
  return jobs.filter((job) => {
    if (filter.engine && job.engine !== filter.engine) return false;
    if (filter.result !== "all" && resultOf(job) !== filter.result) return false;
    if (filter.search.trim()) {
      const haystack = `${job.title} ${engineLabel(job.engine, locale)} ${job.problem?.message ?? ""}`;
      if (!matchesQuery(haystack, filter.search)) return false;
    }
    return true;
  });
}

/** Local calendar day as YYYY-MM-DD, so that a run at 00:30 belongs to that day for the person. */
export function dayKey(seconds: number, zone?: { timeZone?: string }): string {
  const date = new Date(seconds * 1000);
  const parts = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", ...zone }).format(date);
  return parts;
}

export type DayGroup = { key: string; jobs: Job[] };

/** Groups already sorted jobs by the local day they ended. Keeps the order. */
export function groupByDay(jobs: Job[], zone?: { timeZone?: string }): DayGroup[] {
  const groups: DayGroup[] = [];
  for (const job of jobs) {
    const when = job.finished_at ?? job.created_at;
    const key = when === null || when === undefined ? "unknown" : dayKey(when, zone);
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.jobs.push(job);
    else groups.push({ key, jobs: [job] });
  }
  return groups;
}

export function pageOf<T>(items: T[], page: number, size: number): { items: T[]; pageCount: number; page: number } {
  const pageCount = Math.max(1, Math.ceil(items.length / size));
  const safe = Math.min(Math.max(1, page), pageCount);
  return { items: items.slice((safe - 1) * size, safe * size), pageCount, page: safe };
}

/** Video runs and tool runs (voice previews, trend scans, analysis) are shown under separate headings. */
export function splitByKind(jobs: Job[]): { videos: Job[]; other: Job[] } {
  return { videos: jobs.filter((job) => isVideoEngine(job.engine)), other: jobs.filter((job) => !isVideoEngine(job.engine)) };
}
