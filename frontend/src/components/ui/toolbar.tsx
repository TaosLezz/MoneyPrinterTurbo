import * as React from "react";
import { cn } from "@/lib/utils/cn";

/** Row of actions above a list or preview. Wraps on phones. */
export function Toolbar({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return <div role="toolbar" aria-label={label} className={cn("flex flex-wrap items-center gap-2", className)}>{children}</div>;
}

/** Filters row: search and selects, with the result count at the end. */
export function FilterBar({ children, count, countLabel, className }: { children: React.ReactNode; count?: number; countLabel?: string; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-center gap-2 border-b border-border pb-3", className)}>
      {children}
      {count !== undefined ? <span className="ml-auto font-mono text-xs tabular-nums text-muted-foreground">{countLabel ?? count}</span> : null}
    </div>
  );
}
