"use client";

import Link from "next/link";
import { AlertTriangle, Loader2 } from "lucide-react";

import type { PlanOut } from "./api";
import { cn } from "@/lib/utils/cn";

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
  if (topicEmpty) return <p className="text-sm text-muted-foreground">Nhập chủ đề để xem sẽ dựng thế nào.</p>;
  if (error) return <p role="status" className="text-sm text-warning">{error}</p>;
  if (!plan) return <p className="text-sm text-muted-foreground" aria-live="polite">Đang kiểm tra…</p>;
  return (
    <div className="space-y-2" aria-live="polite">
      <p className={cn("flex items-center gap-2 text-sm", pending && "opacity-70")}>
        {pending ? <Loader2 aria-hidden className="size-3.5 animate-spin text-muted-foreground" /> : null}
        <span>{plan.reason}</span>
      </p>
      {plan.adjustments.map((line) => (
        <p key={line} className="text-xs text-muted-foreground">{line}</p>
      ))}
      {plan.warnings.map((line) => (
        <p key={line} className="text-xs text-warning">{line}</p>
      ))}
      {plan.problems.map((problem) => (
        <p key={problem.message} className="flex flex-wrap items-center gap-x-2 text-sm text-warning" role="alert">
          <AlertTriangle aria-hidden className="size-3.5 shrink-0" />
          <span>{problem.message}</span>
          <Link href={problem.settings ?? "/settings"} className="text-accent underline-offset-4 hover:underline">
            Mở cài đặt để sửa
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
            Đồng ý gửi chủ đề tới {plan.consent.provider} để viết kịch bản. {plan.consent.what_is_sent}
          </span>
        </label>
      ) : null}
    </div>
  );
}
