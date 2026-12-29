"use client";

import Link from "next/link";
import { ListTodo } from "lucide-react";
import { Popover } from "radix-ui";

import { Button } from "@/components/ui/button";
import { useActiveJobs } from "@/hooks/use-jobs-summary";
import { formatPercent } from "@/lib/format";
import type { Job } from "@/types/job";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import { shellMessages } from "./messages";

/** Top bar: how many jobs run, and a popover with the list. Nothing is invented: counts come from the server. */
export function JobsIndicator() {
  const t = useT(shellMessages);
  const { data: jobs = [], isError } = useActiveJobs();
  const running = jobs.filter((job) => job.state === "running").length;
  const label = isError
    ? t("jobsUnknown")
    : jobs.length === 0
      ? t("jobsNone")
      : t("waitingJobs", { count: jobs.length });

  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="sm" title={label} className="min-w-9 gap-1.5 px-2 max-sm:min-w-10">
          <span aria-hidden className="relative">
            <ListTodo className="size-4" />
            {isError || jobs.length > 0 ? (
              <span
                className={cn(
                  "absolute -right-1 -top-1 size-2 rounded-full ring-2 ring-background",
                  isError ? "bg-warning" : running > 0 ? "animate-pulse bg-success" : "bg-accent",
                )}
              />
            ) : null}
          </span>
          {jobs.length > 0 ? <span aria-hidden className="font-mono text-xs tabular-nums">{jobs.length}</span> : null}
          <span className="sr-only">{label}</span>
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} className="z-50 w-80 rounded-lg border border-border bg-elevated p-2 shadow-popover outline-none">
          <p className="px-2 pb-2 pt-1 text-sm font-medium">{t("jobsTitle")}</p>
          {jobs.length === 0 ? (
            <p className="px-2 pb-2 text-sm text-muted-foreground">{label}.</p>
          ) : (
            <ul className="max-h-72 space-y-1 overflow-y-auto">
              {jobs.slice(0, 8).map((job) => (
                <JobRow key={job.id} job={job} />
              ))}
            </ul>
          )}
          <Link href="/queue" className="mt-1 block rounded-md px-2 py-1.5 text-sm text-accent hover:bg-background/60">
            {t("openQueue")}
          </Link>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function JobRow({ job }: { job: Job }) {
  const t = useT(shellMessages);
  return (
    <li className="rounded-md px-2 py-1.5 hover:bg-background/60">
      <p className="truncate text-sm">{job.title}</p>
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <span className="truncate">{job.stage || t(job.state === "queued" ? "jobWaiting" : "jobWorking")}</span>
        {job.progress !== null ? <span className="ml-auto font-mono tabular-nums">{formatPercent(job.progress)}</span> : null}
      </p>
    </li>
  );
}
