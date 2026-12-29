"use client";

import Link from "next/link";
import { Popover } from "radix-ui";

import { Button } from "@/components/ui/button";
import { useActiveJobs } from "@/hooks/use-jobs-summary";
import { formatPercent } from "@/lib/format";
import type { Job } from "@/types/job";
import { cn } from "@/lib/utils/cn";

/** Top bar: how many jobs run, and a popover with the list. Nothing is invented: counts come from the server. */
export function JobsIndicator() {
  const { data: jobs = [], isError } = useActiveJobs();
  const running = jobs.filter((job) => job.state === "running").length;
  const label = isError
    ? "Không đọc được hàng đợi"
    : jobs.length === 0
      ? "Không có việc đang chạy"
      : `${jobs.length} việc đang chạy hoặc chờ`;

  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="sm" aria-label={label} className="gap-2">
          <span
            aria-hidden
            className={cn(
              "size-2 rounded-full",
              isError ? "bg-warning" : running > 0 ? "animate-pulse bg-success" : jobs.length > 0 ? "bg-accent" : "bg-border",
            )}
          />
          <span className="hidden font-mono text-xs tabular-nums sm:inline">{jobs.length}</span>
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} className="z-50 w-80 rounded-lg border border-border bg-elevated p-2 shadow-popover outline-none">
          <p className="px-2 pb-2 pt-1 text-sm font-medium">Đang chạy</p>
          {jobs.length === 0 ? (
            <p className="px-2 pb-2 text-sm text-muted-foreground">Không có việc nào đang chạy.</p>
          ) : (
            <ul className="max-h-72 space-y-1 overflow-y-auto">
              {jobs.slice(0, 8).map((job) => (
                <JobRow key={job.id} job={job} />
              ))}
            </ul>
          )}
          <Link href="/queue" className="mt-1 block rounded-md px-2 py-1.5 text-sm text-accent hover:bg-background/60">
            Mở hàng đợi
          </Link>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function JobRow({ job }: { job: Job }) {
  return (
    <li className="rounded-md px-2 py-1.5 hover:bg-background/60">
      <p className="truncate text-sm">{job.title}</p>
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <span className="truncate">{job.stage || (job.state === "queued" ? "Đang chờ" : "Đang xử lý")}</span>
        {job.progress !== null ? <span className="ml-auto font-mono tabular-nums">{formatPercent(job.progress)}</span> : null}
      </p>
    </li>
  );
}
