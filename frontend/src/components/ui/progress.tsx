import { cn } from "@/lib/utils/cn";

/**
 * Ruler-style progress: thin track with ticks and a playhead marking the position.
 * `value` null = indeterminate (stage name shown, no fake percentage).
 */
export function Progress({ value, stage, label, className }: { value: number | null; stage?: string; label: string; className?: string }) {
  const pct = value === null ? null : Math.min(100, Math.max(0, value));
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-foreground">{label}</span>
        <span className="font-mono tabular-nums text-muted-foreground">{pct === null ? "..." : `${Math.round(pct)}%`}</span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct ?? undefined}
        aria-valuetext={stage}
        className="relative h-3 overflow-hidden rounded-xs bg-surface"
      >
        <div aria-hidden className="absolute inset-0 bg-[repeating-linear-gradient(90deg,var(--border-strong)_0_1px,transparent_1px_10%)] opacity-60" />
        {pct === null ? (
          <div aria-hidden className="absolute inset-y-0 w-1/3 animate-pulse bg-accent-soft motion-reduce:animate-none" />
        ) : (
          <>
            <div className="absolute inset-y-0 left-0 bg-accent-soft transition-[width] duration-250 ease-(--ease-standard)" style={{ width: `${pct}%` }} />
            <div aria-hidden className="absolute inset-y-0 w-0.5 bg-accent transition-[left] duration-250 ease-(--ease-standard)" style={{ left: `calc(${pct}% - 1px)` }} />
          </>
        )}
      </div>
      {stage && stage !== label ? <span className="text-xs text-muted-foreground">{stage}</span> : null}
    </div>
  );
}
