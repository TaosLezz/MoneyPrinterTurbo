import * as React from "react";
import { cn } from "@/lib/utils/cn";

/** Data table. The header sticks and the table scrolls inside its own box, never the page. */
export function DataTable({ caption, className, children }: { caption: string; className?: string; children: React.ReactNode }) {
  return (
    <div className={cn("max-h-[70dvh] overflow-auto rounded-lg border border-border", className)} tabIndex={0} role="region" aria-label={caption}>
      <table className="w-full min-w-max border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        {children}
      </table>
    </div>
  );
}

export function DataTableHead({ children }: { children: React.ReactNode }) {
  return <thead className="sticky top-0 z-10 bg-elevated text-left text-xs font-medium text-muted-foreground">{children}</thead>;
}

export function DataTableCell({ children, className, numeric, ...props }: React.ComponentProps<"td"> & { numeric?: boolean }) {
  return <td className={cn("border-t border-border px-3 py-2.5 align-middle text-secondary-foreground", numeric && "text-right font-mono tabular-nums", className)} {...props}>{children}</td>;
}

export function DataTableHeaderCell({ children, numeric, className }: { children?: React.ReactNode; numeric?: boolean; className?: string }) {
  return <th scope="col" className={cn("border-b border-border px-3 py-2 font-medium", numeric && "text-right", className)}>{children}</th>;
}

export function DataTableRow({ children, selected, ...props }: React.ComponentProps<"tr"> & { selected?: boolean }) {
  return <tr aria-selected={selected || undefined} className={cn("hover:bg-surface", selected && "bg-accent-soft")} {...props}>{children}</tr>;
}
