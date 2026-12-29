/** Pure rules of the film page. No React here: tested in logic.test.ts. */

/** The film's folder name from a job id ("creative:<folder>"). */
export function filmNameOf(jobId: string): string {
  return jobId.startsWith("creative:") ? jobId.slice("creative:".length) : jobId;
}

/** Position of a time on a ruler from 0 to total, as a percentage 0–100. Null when unknown. */
export function rulerPercent(seconds: number, total: number | null | undefined): number | null {
  if (!total || total <= 0 || !Number.isFinite(seconds)) return null;
  return Math.min(100, Math.max(0, (seconds / total) * 100));
}

/** Time as m:ss.s for the ruler labels and the timeline (Geist Mono, tabular figures). */
export function clock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "--:--";
  const whole = Math.floor(seconds);
  const tenth = Math.floor((seconds - whole) * 10);
  const minutes = Math.floor(whole / 60);
  const secs = String(whole % 60).padStart(2, "0");
  return `${minutes}:${secs}.${tenth}`;
}

/** Score as "12 / 15": points the engine gave, out of the rubric's maximum. */
export function scoreText(points: number, max: number): string {
  const shown = Number.isInteger(points) ? String(points) : points.toFixed(1);
  return `${shown} / ${max}`;
}

const SEVERITY_ORDER: Record<string, number> = { major: 0, blocker: 0, minor: 1, info: 2 };

/** Major first, then by time: the list reads the way the film plays. */
export function sortFindings<T extends { severity: string; start: number }>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 3) - (SEVERITY_ORDER[b.severity] ?? 3) || a.start - b.start);
}

/** Music moods the engine writes, in plain Vietnamese. Unknown moods say "Nhạc nền". */
const MOODS: Record<string, string> = {
  curious: "Tò mò",
  calm: "Nhẹ nhàng",
  tense: "Căng thẳng",
  sad: "Buồn",
  wonder: "Kỳ diệu",
  hopeful: "Hy vọng",
  dramatic: "Kịch tính",
};

export function moodLabel(mood: string): string {
  return mood ? MOODS[mood] ?? "Nhạc nền" : "";
}

/** Whether a film can be built again from its storyboard (the scene editor's file). */
export function canRebuild(boardToken: string | null | undefined): boolean {
  return Boolean(boardToken);
}
