import * as React from "react";
import { cn } from "@/lib/utils/cn";

/** A surface for grouping content. Do not nest panels inside panels. */
export function Panel({ className, ref, ...props }: React.ComponentProps<"section"> & { ref?: React.Ref<HTMLElement> }) {
  return <section ref={ref} className={cn("flex min-w-0 flex-col rounded-lg border border-border bg-surface", className)} {...props} />;
}

export function PanelHeader({ title, description, actions, className }: { title: string; description?: string; actions?: React.ReactNode; className?: string }) {
  return (
    <header className={cn("flex items-start justify-between gap-3 border-b border-border px-4 py-3", className)}>
      <div className="flex min-w-0 flex-col gap-0.5">
        <h2 className="text-base leading-6 font-semibold text-foreground">{title}</h2>
        {description ? <p className="text-sm leading-5 text-muted-foreground">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-2xl leading-10 font-semibold tracking-tight text-foreground">{title}</h1>
        {description ? <p className="max-w-prose text-sm leading-6 text-muted-foreground">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
