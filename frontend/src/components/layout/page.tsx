import type { ReactNode } from "react";

import { cn } from "@/lib/utils/cn";

const WIDTHS = {
  /** Forms and reading: one column. */
  form: "max-w-[760px]",
  /** Lists and details. */
  wide: "max-w-[1280px]",
  /** Everything the window has: libraries, tables, media grids. */
  full: "max-w-none",
} as const;

export type PageWidth = keyof typeof WIDTHS;

/**
 * The frame of every screen: same padding, same place for the introduction and the actions.
 * The page title is already the h1 in the top bar, so a screen does not repeat it.
 * Editors that need the whole window height use `PageWorkspace` instead.
 */
export function Page({
  width = "wide",
  intro,
  actions,
  className,
  children,
}: {
  width?: PageWidth;
  /** One sentence that helps, or nothing. */
  intro?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={cn("mx-auto flex w-full min-w-0 flex-1 flex-col gap-6 px-4 pb-16 pt-5 sm:px-6 md:pt-6 lg:px-8", WIDTHS[width], className)}>
      {intro || actions ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          {intro ? <p className="max-w-prose text-sm leading-6 text-muted-foreground">{intro}</p> : <span aria-hidden />}
          {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
        </div>
      ) : null}
      {children}
    </div>
  );
}

/**
 * Full-height working area under the top bar (3.5rem). On desktop the panes scroll on their own and the page does not;
 * on small screens it is a normal page.
 */
export function PageWorkspace({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("flex w-full min-w-0 flex-1 flex-col lg:h-[calc(100dvh-3.5rem)] lg:flex-none lg:overflow-hidden", className)}>{children}</div>;
}
