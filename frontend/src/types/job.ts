/**
 * Mirrors app/studio/contracts.py (`Job`, `JobStage`, `MediaRef`, `Problem`).
 * Keep in sync with the backend; when the OpenAPI schema includes these, prefer `components["schemas"]`.
 */
export type MediaKind = "video" | "audio" | "image" | "text" | "file";
export type JobState = "queued" | "running" | "done" | "failed" | "cancelled" | "interrupted";
export type StageState = "pending" | "running" | "done" | "failed" | "skipped";

export type MediaRef = {
  url: string;
  download: string;
  kind: MediaKind;
  name: string;
  mime: string;
  size: number | null;
  poster: string | null;
  duration: number | null;
  width: number | null;
  height: number | null;
};

export type Problem = { code: string; message: string; hint: string };

export type JobStage = {
  key: string;
  label: string;
  state: StageState;
  progress: number | null;
  seconds: number | null;
};

export type Job = {
  id: string;
  engine: string;
  title: string;
  state: JobState;
  stage: string;
  stages: JobStage[];
  progress: number | null;
  created_at: number | null;
  started_at: number | null;
  finished_at: number | null;
  elapsed: number | null;
  problem: Problem | null;
  facts: Record<string, string>;
  outputs: MediaRef[];
  project_id: string | null;
  parent_id: string | null;
  can_cancel: boolean;
  can_retry: boolean;
  can_delete: boolean;
  has_log: boolean;
  /** Automatic publishing after the render. Absent in older responses. */
  publishing?: {
    state: "pending" | "processing" | "complete" | "failed";
    error?: string | null;
    results: { video_index?: number | null; status: "processing" | "success" | "failed"; error?: string | null; request_id?: string | null }[];
  } | null;
  /** Ids the outside service gave for this work. */
  remote_ids?: { label: string; value: string }[] | null;
};

export const ACTIVE_JOB_STATES: readonly JobState[] = ["queued", "running"];
export const isActiveJob = (job: Pick<Job, "state">) => ACTIVE_JOB_STATES.includes(job.state);
