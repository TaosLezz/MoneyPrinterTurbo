"use client";

import Link from "next/link";
import { AlertTriangle, Loader2 } from "lucide-react";

import type { PlanOut } from "./api";
import { cn } from "@/lib/utils/cn";
import { messages } from "./messages";
import { useT } from "@/i18n";

/**
 * One live line under the box: what will be built and why, the blocking problems
 * with their fix link, and the consent for paid writers (only when needed).
 */
export function PlanLine({
  plan,
  pending,
  error,
  consent,
  onConsent,
  topicEmpty,
}: {
  plan: PlanOut | undefined;
  pending: boolean;
  error: string | null;
  consent: boolean;
  onConsent: (value: boolean) => void;
  topicEmpty: boolean;
}) {
  const t = useT(messages);
  if (topicEmpty) return <p className="text-sm text-muted-foreground">{t("planEmpty")}</p>;
  if (error) return <p role="status" className="text-sm text-warning">{error}</p>;
  if (!plan) return <p className="text-sm text-muted-foreground" aria-live="polite">{t("planChecking")}</p>;
  return (
    <div className="space-y-2" aria-live="polite">
      <p className={cn("flex items-center gap-2 text-sm", pending && "opacity-70")}>
        {pending ? <Loader2 aria-hidden className="size-3.5 animate-spin text-muted-foreground" /> : null}
        <span>{plan.reason}</span>
      </p>
      {plan.voice_name ? (
        <p className="text-xs text-muted-foreground">{t("voiceLine", { name: plan.voice_name })}</p>
      ) : null}
      {plan.script_used ? (
        <p className="text-xs text-muted-foreground">{t("scriptUsed")}</p>
      ) : null}
      {plan.adjustments.length > 0 ? (
        <p className="text-xs text-muted-foreground">{[...new Set(plan.adjustments)].join(" ")}</p>
      ) : null}
      {plan.warnings.map((line) => (
        <p key={line} className="text-xs text-warning">{line}</p>
      ))}
      {plan.problems.map((problem) => (
        <p key={problem.message} className="flex flex-wrap items-center gap-x-2 text-sm text-warning" role="alert">
          <AlertTriangle aria-hidden className="size-3.5 shrink-0" />
          <span>{problem.message}</span>
          <Link href={problem.settings ?? "/settings"} className="text-accent underline-offset-4 hover:underline">
            {t("openSettings")}
          </Link>
        </p>
      ))}
      {plan.consent ? (
        <label className="flex items-start gap-2 text-xs text-muted-foreground">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-[var(--color-accent)]"
            checked={consent}
            onChange={(event) => onConsent(event.target.checked)}
          />
          <span>
            {t("consentLead", { provider: plan.consent.provider })} {plan.consent.what_is_sent}
          </span>
        </label>
      ) : null}
    </div>
  );
}
