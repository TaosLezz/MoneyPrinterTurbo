"use client";

import * as React from "react";
import { AlertTriangle, Info, CheckCircle2, XCircle, Inbox } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { Button } from "./button";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";
import { localizeText } from "@/lib/messages";
import { usePreferences } from "@/stores/preferences";

export function EmptyState({ icon, title, description, action, className }: { icon?: React.ReactNode; title: string; description?: string; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center gap-3 rounded-lg border border-dashed border-border-strong px-6 py-10 text-center", className)}>
      <span className="flex size-10 items-center justify-center rounded-md bg-elevated text-muted-foreground">{icon ?? <Inbox className="size-5" aria-hidden />}</span>
      <div className="flex max-w-sm flex-col gap-1">
        <h3 className="text-base font-medium text-foreground">{title}</h3>
        {description ? <p className="text-sm leading-6 text-balance text-muted-foreground">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}

/** Error with cause, what to do, and retry. Never a raw stack trace or English error text. */
export function ErrorState({ title, cause, hint, retryLabel, onRetry, className }: { title: string; cause?: string; hint?: string; retryLabel?: string; onRetry?: () => void; className?: string }) {
  const t = useT(uiMessages);
  const locale = usePreferences((state) => state.locale);
  return (
    <div role="alert" className={cn("flex flex-col gap-3 rounded-lg border border-border border-l-2 border-l-danger bg-surface p-4", className)}>
      <div className="flex items-start gap-3">
        <XCircle className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
        <div className="flex min-w-0 flex-col gap-1">
          <h3 className="text-base font-medium text-danger">{title}</h3>
          {cause ? <p className="text-sm leading-6 text-secondary-foreground">{localizeText(cause, locale)}</p> : null}
          {hint ? <p className="text-sm leading-6 text-muted-foreground">{localizeText(hint, locale)}</p> : null}
        </div>
      </div>
      {onRetry ? (
        <div>
          <Button size="sm" variant="secondary" onClick={onRetry}>{retryLabel ?? t("retry")}</Button>
        </div>
      ) : null}
    </div>
  );
}

const ALERT = {
  info: { icon: Info, cls: "border-border border-l-accent text-accent" },
  success: { icon: CheckCircle2, cls: "border-border border-l-success text-success" },
  warning: { icon: AlertTriangle, cls: "border-border border-l-warning text-warning" },
  danger: { icon: XCircle, cls: "border-border border-l-danger text-danger" },
} as const;

export function InlineAlert({ tone = "info", title, children, className }: { tone?: keyof typeof ALERT; title?: string; children?: React.ReactNode; className?: string }) {
  const { icon: Icon, cls } = ALERT[tone];
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("flex items-start gap-3 rounded-md border border-l-2 bg-surface px-3 py-2.5", cls, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="flex min-w-0 flex-col gap-0.5 text-sm leading-6 text-foreground">
        {title ? <p className="font-medium">{title}</p> : null}
        {children}
      </div>
    </div>
  );
}
