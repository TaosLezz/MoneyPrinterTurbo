import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils/cn";

export const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-xs border px-1.5 py-0.5 text-xs font-medium leading-4 whitespace-nowrap",
  {
    variants: {
      tone: {
        neutral: "border-border bg-surface text-secondary-foreground",
        accent: "border-accent/30 bg-accent-soft text-accent",
        success: "border-success/30 bg-success-soft text-success",
        warning: "border-warning/30 bg-warning-soft text-warning",
        danger: "border-danger/30 bg-danger-soft text-danger",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export type BadgeProps = React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>;

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export type StatusBadgeState = "queued" | "running" | "done" | "failed" | "cancelled";

const STATE_LABEL: Record<StatusBadgeState, { label: string; tone: NonNullable<BadgeProps["tone"]> }> = {
  queued: { label: "Đang chờ", tone: "neutral" },
  running: { label: "Đang chạy", tone: "accent" },
  done: { label: "Xong", tone: "success" },
  failed: { label: "Lỗi", tone: "danger" },
  cancelled: { label: "Đã hủy", tone: "warning" },
};

/** Job state badge with a text label, never colour alone. */
export function StatusBadge({ state, label, className }: { state: StatusBadgeState; label?: string; className?: string }) {
  const s = STATE_LABEL[state];
  return (
    <Badge tone={s.tone} className={className}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden />
      {label ?? s.label}
    </Badge>
  );
}
