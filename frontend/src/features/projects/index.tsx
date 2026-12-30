"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { FolderKanban, Search } from "lucide-react";

import { Page } from "@/components/layout/page";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useT } from "@/i18n";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { engineLabel, isVideoEngine } from "@/features/queue/logic";
import { useQueueJobs } from "@/features/queue/api";
import { formatFileSize } from "@/lib/format";
import type { Job } from "@/types/job";
import { useDeleteProject, useProject, useProjects, useRevealProject, type ProjectFilters } from "./api";
import { ProjectCard } from "./ProjectCard";
import { deleteSummary } from "./logic";
import type { ProjectSort, ProjectStateFilter } from "./logic";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

function DeleteDialog({ job, onClose }: { job: Job | null; onClose: () => void }) {
  const t = useT(messages);
  const detail = useProject(job?.id ?? null);
  const remove = useDeleteProject();
  const summary = deleteSummary(detail.data?.files ?? []);
  return (
    <Dialog open={job !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={t("deleteTitle", { title: job?.title ?? "" })}
        description={t("deleteWarning")}
        footer={
          <>
            <Button variant="outline" onClick={onClose}>{t("cancel")}</Button>
            <Button
              variant="danger"
              loading={remove.isPending}
              disabled={!detail.data}
              onClick={() => {
                if (!job) return;
                remove.mutate(job.id, {
                  onSuccess: () => {
                    toast.success(t("deleted"));
                    onClose();
                  },
                  onError: (error) => toast.error(t("deleteFailed"), { description: mutationErrorText(error) }),
                });
              }}
            >
              {t("deleteConfirm")}
            </Button>
          </>
        }
      >
        {detail.isPending ? (
          <p className="text-sm text-muted-foreground" aria-live="polite">{t("detailsLoading")}</p>
        ) : detail.isError ? (
          <InlineAlert tone="warning" title={t("detailsError")}>{t("detailsHint")}</InlineAlert>
        ) : summary.count === 0 ? (
          <p className="text-sm text-muted-foreground">{t("deleteNoFiles")}</p>
        ) : (
          <div className="flex flex-col gap-2">
            <p className="text-sm">{t("deleteIntro")}</p>
            <ul className="max-h-60 divide-y divide-border overflow-y-auto rounded-md border border-border text-sm">
              {summary.lines.map((line) => (
                <li key={line} className="truncate px-3 py-2 font-mono text-xs">{line}</li>
              ))}
            </ul>
            <p className="font-mono text-xs text-muted-foreground tabular-nums">
              {t("deleteTotal", { count: summary.count, size: formatFileSize(summary.bytes) })}
            </p>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function ProjectsScreen() {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const router = useRouter();
  const [search, setSearch] = useState("");
  const debounced = useDebouncedValue(search, 250);
  const [engine, setEngine] = useState("");
  const [state, setState] = useState<ProjectStateFilter>("all");
  const [sort, setSort] = useState<ProjectSort>("newest");
  const [deleting, setDeleting] = useState<Job | null>(null);
  const filters: ProjectFilters = useMemo(() => ({ search: debounced, engine: engine || null, state, sort }), [debounced, engine, state, sort]);
  const projects = useProjects(filters);
  const reveal = useRevealProject();

  // Finished and changed jobs change the project list: refresh it when the job list changes.
  const queue = useQueueJobs();
  // Engines come from the server's jobs: include unfinished projects without outputs.
  const videoEngines = useMemo(() => {
    const names = new Set((queue.data ?? []).filter((job) => isVideoEngine(job.engine)).map((job) => job.engine));
    return [...names].sort();
  }, [queue.data]);
  const signature = useMemo(() => (queue.data ?? []).map((job) => `${job.id}:${job.state}`).join("|"), [queue.data]);
  const lastSignature = useRef(signature);
  useEffect(() => {
    if (lastSignature.current !== signature) {
      lastSignature.current = signature;
      void projects.refetch();
    }
  }, [signature, projects]);

  const items = projects.data?.pages.flatMap((page) => page.projects) ?? [];
  const total = projects.data?.pages[0]?.total ?? 0;
  const filtersActive = engine !== "" || state !== "all" || debounced.trim() !== "";
  const [filtersOpen, setFiltersOpen] = useState(false);

  function clearFilters() {
    setSearch("");
    setEngine("");
    setState("all");
  }

  function openFolder(job: Job) {
    reveal.mutate(job.id, {
      onError: (error) => toast.error(t("revealFailed"), { description: mutationErrorText(error) }),
    });
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-2 lg:order-first">
          <label className="flex min-w-0 flex-1 sm:w-72 sm:flex-none lg:w-44">
            <span className="sr-only">{t("search")}</span>
            <span className="relative flex w-full items-center">
              <Search className="pointer-events-none absolute left-3 size-4 text-muted-foreground" aria-hidden />
              <Input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t("searchPlaceholder")} className="pl-9" />
            </span>
          </label>
          <Button variant="outline" size="sm" className="lg:hidden" aria-expanded={filtersOpen} aria-controls="project-filters" onClick={() => setFiltersOpen((v) => !v)}>
            {t("filter")}
            {filtersActive ? <span aria-hidden className="size-1.5 rounded-full bg-accent" /> : null}
          </Button>
        </div>
        <div id="project-filters" className={`${filtersOpen ? "flex" : "hidden"} flex-col gap-3 sm:flex sm:flex-row sm:flex-wrap sm:items-center sm:justify-between lg:flex-1 lg:flex-nowrap lg:items-center lg:justify-end`}>
          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center lg:shrink-0 lg:flex-nowrap">
            <Select
              aria-label={t("engine")}
              value={engine || "all"}
              onValueChange={(value) => setEngine(value === "all" ? "" : value)}
              options={[{ value: "all", label: t("allEngines") }, ...videoEngines.map((value) => ({ value, label: engineLabel(value, locale) }))]}
              className="w-full sm:w-48 lg:w-36"
            />
            <Select
              aria-label={t("sort")}
              value={sort}
              onValueChange={(value) => setSort(value as ProjectSort)}
              options={[
                { value: "newest", label: t("sortNewest") },
                { value: "oldest", label: t("sortOldest") },
              ]}
              className="w-full sm:w-40 lg:w-28"
            />
          </div>
          <div className="whitespace-nowrap lg:shrink-0">
          <SegmentedControl
            label={t("state")}
            value={state}
            onValueChange={(value) => setState(value as ProjectStateFilter)}
            options={[
              { value: "all", label: t("stateAll") },
              { value: "running", label: t("stateRunning") },
              { value: "done", label: t("stateDone") },
              { value: "failed", label: t("stateFailed") },
            ]}
            fullWidth
            className="sm:w-auto"
          />
          </div>
        </div>
      </div>

      {projects.isError && items.length > 0 ? <InlineAlert tone="warning">{t("offline")}</InlineAlert> : null}

      {projects.isPending ? (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-x-4 gap-y-6" aria-busy="true" aria-label={t("loading")}>
          {Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="flex flex-col gap-2">
              <Skeleton className="aspect-video w-full" />
              <Skeleton className="h-3 w-2/3" />
            </div>
          ))}
        </div>
      ) : projects.isError && items.length === 0 ? (
        <ErrorState title={t("loadError")} cause={t("loadCause")} hint={t("loadHint")} retryLabel={t("retry")} onRetry={() => projects.refetch()} />
      ) : items.length === 0 ? (
        filtersActive ? (
          <EmptyState title={t("emptyFilterTitle")} description={t("emptyFilterDescription")} action={<Button variant="outline" size="sm" onClick={clearFilters}>{t("clearFilters")}</Button>} />
        ) : (
          <EmptyState
            icon={<FolderKanban className="size-5" aria-hidden />}
            title={t("emptyTitle")}
            description={t("emptyDescription")}
            action={<Link href="/" className={buttonVariants({ size: "sm" })}>{t("emptyAction")}</Link>}
          />
        )
      ) : (
        <>
          <p className="text-xs text-muted-foreground" aria-live="polite">{t("count", { count: total })}</p>
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-x-4 gap-y-6">
            {items.map((job, index) => (
              <li key={job.id} className="min-w-0">
                <ProjectCard
                  job={job}
                  priority={index < 6}
                  onOpen={() => router.push(`/projects/${encodeURIComponent(job.id)}`)}
                  onReveal={() => openFolder(job)}
                  onDelete={() => setDeleting(job)}
                />
              </li>
            ))}
          </ul>
          {projects.hasNextPage ? (
            <div className="flex justify-center">
              <Button variant="outline" onClick={() => projects.fetchNextPage()} loading={projects.isFetchingNextPage}>
                {t("loadMore")}
              </Button>
            </div>
          ) : null}
        </>
      )}

      <DeleteDialog job={deleting} onClose={() => setDeleting(null)} />
    </div>
  );
}

export function ProjectsPage() {
  const t = useT(messages);
  return (
    <Page width="full" intro={t("intro")}>
      <Suspense fallback={<Skeleton className="h-10 w-full" />}>
        <ProjectsScreen />
      </Suspense>
    </Page>
  );
}

export { ProjectDetailPage } from "./ProjectDetail";
