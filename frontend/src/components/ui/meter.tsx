"use client";

import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

/** Usage meter for disk, memory or VRAM. Shows the number, not only the bar. */
export function Meter({ label, value, max, unit = "GB", tone, className }: { label: string; value: number; max: number; unit?: string; tone?: "neutral" | "warning" | "danger"; className?: string }) {
  const t = useT(uiMessages);
  const pct = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  const auto = tone ?? (pct >= 90 ? "danger" : pct >= 75 ? "warning" : "neutral");
  const bar = { neutral: "bg-accent", warning: "bg-warning", danger: "bg-danger" }[auto];
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-secondary-foreground">{label}</span>
        <span className="font-mono text-xs tabular-nums text-muted-foreground">{value} / {max} {unit}</span>
      </div>
      <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value} aria-valuetext={t("meterValue", { value, max, unit })} className="relative h-2 overflow-hidden rounded-full bg-surface">
        <div className={cn("absolute inset-y-0 left-0 rounded-full transition-[width] duration-250", bar)} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
