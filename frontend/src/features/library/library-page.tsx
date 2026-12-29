"use client";
import * as React from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Filter, FolderPlus, Search, X } from "lucide-react";
import { Button, EmptyState, ErrorState, Select, SegmentedControl, Sheet, SheetContent, Skeleton, Input, Badge } from "@/components/ui";
import { Page, PageWorkspace } from "@/components/layout/page";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useShortcut } from "@/hooks/use-shortcut";
import { useLibraryFacets, useLibraryItems, useLibrarySummary, type Facets } from "./api";
import { BulkBar } from "./bulk-bar";
import { DetailsPane } from "./details-pane";
import { FiltersPanel } from "./filters-panel";
import { LibraryList } from "./library-list";
import { messages } from "./messages";
import { SourcesSheet } from "./sources-sheet";
import { EMPTY_SELECTION, retainVisible, type Selection } from "./selection";
import {
  activeChips,
  countActiveFilters,
  EMPTY_FILTERS,
  parseLibraryParams,
  removeChip,
  SORTS,
  toLibraryParams,
  type FilterChip,
  type FilterKey,
  type LibraryFilters,
  type LibrarySort,
  type LibraryUrlState,
} from "./url-state";

const SORT_KEYS: Record<LibrarySort, keyof typeof messages.vi> = {
  date_desc: "sortDateDesc",
  date_asc: "sortDateAsc",
  title_asc: "sortTitleAsc",
  title_desc: "sortTitleDesc",
  duration_asc: "sortDurationAsc",
  duration_desc: "sortDurationDesc",
  runs_desc: "sortRunsDesc",
  topic_asc: "sortTopicAsc",
};

const ORIENTATION_KEYS = {
  landscape: "orientationLandscape",
  portrait: "orientationPortrait",
  square: "orientationSquare",
} as const;

const STATE_LABEL_KEYS = {
  done: "stateDone",
  unknown: "stateUnknown",
  error: "stateError",
  pending: "statePending",
  processing: "stateProcessing",
  missing: "stateMissing",
} as const;

/** After the details close: the open tile is scrolled into view and the list gets focus again. */
function focusListAfterClose(id: string | null) {
  window.requestAnimationFrame(() => {
    if (id) document.getElementById(`lib-item-${id}`)?.scrollIntoView({ block: "nearest" });
    document.querySelector<HTMLElement>('[role="listbox"]')?.focus();
  });
}

export function LibraryPage() {
  return (
    <React.Suspense fallback={<LibraryFallback />}>
      <LibraryScreen />
    </React.Suspense>
  );
}

function LibraryFallback() {
  const t = useT(messages);
  return (
    <Page width="full">
      <Skeleton className="h-10 w-full" aria-label={t("loading")} />
    </Page>
  );
}

function LibraryScreen() {
  const t = useT(messages);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const url = React.useMemo(() => parseLibraryParams(new URLSearchParams(params.toString())), [params]);

  const writeUrl = React.useCallback(
    (next: LibraryUrlState) => {
      const query = toLibraryParams(next).toString();
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
    },
    [pathname, router],
  );

  const setFilters = (filters: LibraryFilters) => writeUrl({ ...url, filters });
  const setSort = (sort: LibrarySort) => writeUrl({ ...url, sort });
  const setView = (view: "grid" | "list") => writeUrl({ ...url, view });
  const openItem = React.useCallback((id: string | null) => writeUrl({ ...url, item: id }), [url, writeUrl]);

  const [text, setText] = React.useState(url.filters.q);
  const [syncedQ, setSyncedQ] = React.useState(url.filters.q);
  // When the URL changes by other means (a chip, a shared link), the box follows it.
  if (url.filters.q !== syncedQ) {
    setSyncedQ(url.filters.q);
    setText(url.filters.q);
  }
  const debounced = useDebouncedValue(text, 300);
  const searchRef = React.useRef<HTMLInputElement | null>(null);
  React.useEffect(() => {
    const next = debounced.trim();
    if (next !== url.filters.q) writeUrl({ ...url, filters: { ...url.filters, q: next } });
    // Only the typed text drives the URL; the URL itself is read through `url` on the next render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);
  useShortcut("/", (event) => {
    event.preventDefault();
    searchRef.current?.focus();
  });

  const [sourcesOpen, setSourcesOpen] = React.useState(false);
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const [detailsSheet, setDetailsSheet] = React.useState(false);

  const items = useLibraryItems(url.filters, url.sort);
  const facets = useLibraryFacets(url.filters);
  const summary = useLibrarySummary();

  const rows = React.useMemo(() => items.data?.pages.flatMap((p) => p.items) ?? [], [items.data]);
  const total = items.data?.pages[0]?.total ?? 0;
  const ids = React.useMemo(() => rows.map((r) => r.id), [rows]);

  const [picked, setPicked] = React.useState<Selection>(EMPTY_SELECTION);
  const filterKey = JSON.stringify([url.filters, url.sort]);
  const [seenFilterKey, setSeenFilterKey] = React.useState(filterKey);
  if (filterKey !== seenFilterKey) {
    setSeenFilterKey(filterKey);
    setPicked(EMPTY_SELECTION);
  }
  // A selection only holds items that are on screen now.
  const selection = React.useMemo(() => retainVisible(picked, ids), [picked, ids]);
  const setSelection = setPicked;

  const activeCount = countActiveFilters(url.filters);
  const labelOf = (key: FilterKey, value: string) => {
    if (key === "state" && value in STATE_LABEL_KEYS) return t(STATE_LABEL_KEYS[value as keyof typeof STATE_LABEL_KEYS]);
    if (key === "orientation") return t(ORIENTATION_KEYS[value as keyof typeof ORIENTATION_KEYS]);
    return facetLabel(facets.data, key, value);
  };
  const chips = activeChips(url.filters, labelOf, t);
  const clearFilters = () => writeUrl({ ...url, filters: { ...EMPTY_FILTERS, tagMode: url.filters.tagMode } });
  const removeOneChip = (chip: FilterChip) => setFilters(removeChip(url.filters, chip));

  const libraryEmpty = !items.isPending && !items.isError && summary.data?.items === 0 && activeCount === 0;
  const noResult = !items.isPending && !items.isError && rows.length === 0 && !libraryEmpty;
  const offline = items.error instanceof ApiError && items.error.status === 0;

  const selectedRow = url.item;
  // Back returns focus to the list, on the tile that was open.
  const closeDetails = React.useCallback(() => {
    openItem(null);
    setDetailsSheet(false);
    focusListAfterClose(selectedRow);
  }, [openItem, selectedRow]);
  // Escape on desktop closes the details column (the sheet closes on Escape by itself).
  React.useEffect(() => {
    if (!selectedRow) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || document.querySelector('[role="dialog"]')) return;
      closeDetails();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedRow, closeDetails]);
  const detailsNode = (
    <DetailsPane id={selectedRow} onClose={closeDetails} onNavigate={(id) => openItem(id)} />
  );

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col gap-4 px-4 pb-4 pt-4 sm:px-6 lg:flex-row lg:gap-0 lg:px-0 lg:pb-0 lg:pt-0">
        <section className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 px-0 lg:px-6 lg:py-5">
          <header className="flex flex-col gap-3">
            {/* Phone: two rows. Row 1 search and sources; row 2 type, filters, sort. From sm: one row. */}
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-0 flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                <Input
                  ref={searchRef}
                  type="search"
                  size="md"
                  aria-label={t("search")}
                  placeholder={t("search")}
                  className="h-10 pl-9"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                />
              </div>
              <Button variant="secondary" size="md" icon={<FolderPlus className="size-4" aria-hidden />} onClick={() => setSourcesOpen(true)} aria-label={t("sources")} className="shrink-0 sm:hidden" />
              <Button variant="secondary" size="md" className="hidden shrink-0 sm:inline-flex" icon={<FolderPlus className="size-4" aria-hidden />} onClick={() => setSourcesOpen(true)}>
                {t("sources")}
              </Button>
              <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5 max-lg:basis-full sm:gap-2 lg:flex-none lg:flex-nowrap">
                <label htmlFor="lib-kind-bar" className="sr-only">{t("kind")}</label>
                <Select
                  id="lib-kind-bar"
                  size="md"
                  className="w-24 md:w-32 lg:w-40"
                  value={url.filters.kind ?? "all"}
                  onValueChange={(value) => setFilters({ ...url.filters, kind: value === "all" ? null : value })}
                  options={[{ value: "all", label: t("any") }, ...(facets.data?.kinds ?? []).map((o) => ({ value: o.value, label: `${o.label} · ${o.count}` }))]}
                />
                <Button size="md" variant="secondary" className="shrink-0" icon={<Filter className="size-4" aria-hidden />} aria-haspopup="dialog" onClick={() => setFiltersOpen(true)}>
                  {activeCount ? t("filtersCount", { count: activeCount }) : t("filters")}
                </Button>
                <label htmlFor="lib-sort" className="sr-only">{t("sort")}</label>
                <Select
                  id="lib-sort"
                  size="md"
                  className="w-[9.5rem] min-w-0 md:w-40 lg:w-48"
                  value={url.sort}
                  onValueChange={(value) => setSort(value as LibrarySort)}
                  options={SORTS.map((s) => ({ value: s, label: t(SORT_KEYS[s]) }))}
                />
                <div className="hidden lg:block">
                  <SegmentedControl
                    label={t("view")}
                    size="md"
                    value={url.view}
                    onValueChange={(value) => setView(value as "grid" | "list")}
                    options={[
                      { value: "grid", label: t("viewGrid") },
                      { value: "list", label: t("viewList") },
                    ]}
                  />
                </div>
              </div>
            </div>

            <div className="flex min-h-7 flex-wrap items-center gap-2">
              <p className="mr-1 font-mono text-xs tabular-nums text-muted-foreground" aria-live="polite">
                {items.isPending ? t("loading") : t("total", { count: total })}
              </p>
              {chips.map((chip) => (
                <Badge key={`${chip.key}-${chip.value}`} tone="accent" className="gap-1 pr-1">
                  {chip.label}
                  <button
                    type="button"
                    aria-label={`${t("clearFilters")}: ${chip.label}`}
                    className="rounded-xs p-0.5 hover:bg-accent-soft"
                    onClick={() => removeOneChip(chip)}
                  >
                    <X className="size-3" aria-hidden />
                  </button>
                </Badge>
              ))}
              {chips.length > 1 ? (
                <Button size="sm" variant="ghost" onClick={clearFilters}>{t("clearFilters")}</Button>
              ) : null}
            </div>
          </header>

          {selection.ids.length > 0 ? (
            <BulkBar selection={selection} loadedCount={ids.length} onSelectAll={() => setSelection({ ids, anchor: ids[0] ?? null, focus: ids[ids.length - 1] ?? null })} onClear={() => setSelection(EMPTY_SELECTION)} />
          ) : null}

          <div className="flex min-h-0 flex-1 flex-col">
            {items.isPending ? (
              <LibrarySkeleton view={url.view} />
            ) : items.isError ? (
              <ErrorState
                title={offline ? t("offlineTitle") : t("errorTitle")}
                cause={offline ? t("offlineCause") : undefined}
                hint={offline ? t("offlineHint") : t("errorHint")}
                retryLabel={t("retry")}
                onRetry={() => void items.refetch()}
              />
            ) : libraryEmpty ? (
              <EmptyState
                title={t("emptyTitle")}
                description={t("emptyBody")}
                action={<Button variant="primary" icon={<FolderPlus className="size-4" aria-hidden />} onClick={() => setSourcesOpen(true)}>{t("emptyAction")}</Button>}
              />
            ) : noResult ? (
              <EmptyState title={t("noResultTitle")} description={t("noResultBody")} action={<Button onClick={clearFilters}>{t("noResultAction")}</Button>} />
            ) : (
              <LibraryList
                items={rows}
                total={total}
                view={url.view}
                hasNext={!!items.hasNextPage}
                loadingMore={items.isFetchingNextPage}
                onLoadMore={() => void items.fetchNextPage()}
                selection={selection}
                onSelection={setSelection}
                onOpen={(id) => {
                  openItem(id);
                  // Below xl the details open in a sheet; from xl they sit in their own column.
                  setDetailsSheet(!window.matchMedia("(min-width: 1280px)").matches);
                }}
                openId={selectedRow}
                groupByTopic={url.sort === "topic_asc"}
              />
            )}
          </div>
        </section>

        {/* Details: column from xl, sheet below */}
        {selectedRow ? (
          <aside aria-label={t("detailTitle")} className="hidden min-h-0 w-[22rem] shrink-0 overflow-y-auto border-l border-border xl:block">
            {detailsNode}
          </aside>
        ) : null}
      </div>

      <Sheet open={detailsSheet && !!selectedRow} onOpenChange={(open) => { setDetailsSheet(open); if (!open) openItem(null); }}>
        <SheetContent title={t("detailTitle")} className="xl:hidden">
          {detailsNode}
        </SheetContent>
      </Sheet>
      <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
        <SheetContent title={t("filters")}>
          <FiltersPanel hideKind filters={url.filters} facets={facets.data} onChange={setFilters} onClear={clearFilters} inSheet />
        </SheetContent>
      </Sheet>
      <SourcesSheet open={sourcesOpen} onOpenChange={setSourcesOpen} />
      <span className="sr-only">{summary.data ? t("scannerCounts", { items: summary.data.items, copies: summary.data.copies, exports: summary.data.exports, waiting: summary.data.waiting }) : ""}</span>
    </PageWorkspace>
  );
}

function LibrarySkeleton({ view }: { view: "grid" | "list" }) {
  const t = useT(messages);
  return (
    <div aria-busy="true" aria-label={t("loading")} className={view === "grid" ? "grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] gap-3" : "flex flex-col gap-2"}>
      {Array.from({ length: 12 }).map((_, i) => (
        <div key={i} className={view === "grid" ? "flex flex-col gap-2 rounded-md border border-border p-2" : "flex items-center gap-3 rounded-md border border-border p-2"}>
          <Skeleton className={view === "grid" ? "aspect-video w-full" : "h-14 w-24 shrink-0"} />
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-3 w-1/3" />
        </div>
      ))}
    </div>
  );
}

function facetLabel(facets: Facets | undefined, key: FilterKey, value: string): string {
  if (!facets) return value;
  const lists: Partial<Record<FilterKey, { value: string; label: string }[]>> = {
    kind: facets.kinds,
    topic: facets.topics,
    voice: facets.voices,
    source: facets.sources,
    style: facets.styles,
  };
  return lists[key]?.find((o) => o.value === value)?.label ?? value;
}
