/** Mirrors app/studio/contracts.py. Replace with the generated schema type once gen:api includes it. */
export type MediaKind = "video" | "audio" | "image" | "text" | "file";

export interface MediaRef {
  url: string;
  download: string;
  kind: MediaKind;
  name: string;
  mime: string;
  size?: number | null;
  poster?: string | null;
  duration?: number | null;
  width?: number | null;
  height?: number | null;
}

export type StageState = "pending" | "running" | "done" | "failed" | "skipped";
export type JobState = "queued" | "running" | "done" | "failed" | "cancelled" | "interrupted";

export interface JobStage {
  key: string;
  label: string;
  state: StageState;
  progress?: number | null;
  seconds?: number | null;
}

export interface Problem {
  code: string;
  message: string;
  hint?: string;
}

export interface Job {
  id: string;
  engine: string;
  title: string;
  state: JobState;
  stage: string;
  stages: JobStage[];
  progress?: number | null;
  created_at?: number | null;
  started_at?: number | null;
  finished_at?: number | null;
  elapsed?: number | null;
  problem?: Problem | null;
  facts?: Record<string, string>;
  outputs?: MediaRef[];
  can_cancel?: boolean;
}

export interface Marker {
  start: number;
  end?: number;
  label: string;
  tone?: "neutral" | "accent" | "success" | "warning" | "danger";
}
