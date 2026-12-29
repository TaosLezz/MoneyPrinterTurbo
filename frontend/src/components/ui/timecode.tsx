import { cn } from "@/lib/utils/cn";

/** Formats seconds as m:ss or h:mm:ss, optional tenths. Always mono, tabular. */
export function formatTimecode(seconds: number, tenths = false): string {
  const s = Math.max(0, seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = Math.floor(s % 60);
  const t = Math.floor((s - Math.floor(s)) * 10);
  const core = h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  return tenths ? `${core}.${t}` : core;
}

export function TimecodeText({ seconds, tenths, className }: { seconds: number; tenths?: boolean; className?: string }) {
  return <time dateTime={`PT${Math.round(seconds)}S`} className={cn("font-mono text-sm tabular-nums text-secondary-foreground", className)}>{formatTimecode(seconds, tenths)}</time>;
}
