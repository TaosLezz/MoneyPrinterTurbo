import { aspectLabel } from "@/components/ui/media/time";
import type { Job, MediaRef } from "@/types/job";
import { formatFileSize } from "@/lib/format";
import { isActiveJob } from "@/types/job";

export type ProjectSort = "newest" | "oldest";
export type ProjectStateFilter = "all" | "running" | "done" | "failed";

/** The main file of a project: its first video, else its first file. */
export function primaryOutput(job: Pick<Job, "outputs">): MediaRef | null {
  return job.outputs.find((file) => file.kind === "video") ?? job.outputs[0] ?? null;
}

/** Only a project that is not finished shows its state. Ready projects show none. */
export function projectStateTone(job: Pick<Job, "state">): "running" | "queued" | "failed" | "cancelled" | null {
  if (job.state === "done") return null;
  if (job.state === "running") return "running";
  if (job.state === "queued") return "queued";
  if (job.state === "cancelled") return "cancelled";
  return "failed";
}

/** Ratio like "9:16" from the main file, or null when the size is not known. */
export function projectRatio(job: Pick<Job, "outputs">): string | null {
  const file = primaryOutput(job);
  return aspectLabel(file?.width ?? null, file?.height ?? null);
}

export function projectDuration(job: Pick<Job, "outputs">): number | null {
  return primaryOutput(job)?.duration ?? null;
}

export function stateFilterParam(filter: ProjectStateFilter): string | undefined {
  if (filter === "all") return undefined;
  if (filter === "running") return "running";
  if (filter === "failed") return "failed";
  return "done";
}

/** What deleting a project removes, named file by file, for the confirmation. */
export function deleteSummary(files: MediaRef[]): { count: number; bytes: number; lines: string[] } {
  const bytes = files.reduce((sum, file) => sum + (file.size ?? 0), 0);
  return {
    count: files.length,
    bytes,
    lines: files.map((file) => (file.size === null || file.size === undefined ? file.name : `${file.name} (${formatFileSize(file.size)})`)),
  };
}

export function canOpenProject(job: Pick<Job, "state">): boolean {
  return !isActiveJob(job) || job.state === "running";
}

export function clampVersion(index: number, count: number): number {
  if (count <= 0) return 0;
  return Math.min(Math.max(0, index), count - 1);
}
