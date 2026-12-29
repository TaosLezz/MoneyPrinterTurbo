"use client";

import { Clapperboard } from "lucide-react";

import { Badge, ErrorState, Skeleton } from "@/components/ui";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useBoards, type BoardItem } from "./api";
import { scenesMessages } from "./messages";

/** Written storyboards and examples. A finished film gives the real still of its storyboard. */
export function BoardsList({ selected, onSelect }: { selected: string | null; onSelect: (token: string) => void }) {
  const t = useT(scenesMessages);
  const boards = useBoards();

  if (boards.isPending) return <Skeleton className="h-48 w-full" />;
  if (boards.isError) {
    return <ErrorState title={t("loadFailed")} cause={asApiError(boards.error).message} retryLabel={t("retry")} onRetry={() => void boards.refetch()} />;
  }
  const items = boards.data;
  const made = items.filter((b) => b.origin === "made");
  const examples = items.filter((b) => b.origin !== "made");
  if (items.length === 0) return <p className="text-sm text-muted-foreground">{t("listEmpty")}</p>;

  return (
    <div className="flex flex-col gap-6">
      {made.length > 0 ? <BoardGroup title={t("listTitle")} items={made} selected={selected} onSelect={onSelect} /> : <p className="text-sm text-muted-foreground">{t("listEmpty")}</p>}
      {examples.length > 0 ? (
        <details className="group">
          <summary className="cursor-pointer text-sm font-medium text-muted-foreground hover:text-foreground">
            {t("listExamples")} ({examples.length})
          </summary>
          <div className="mt-3">
            <BoardGroup title={t("listExamples")} items={examples} selected={selected} onSelect={onSelect} hideHeading />
          </div>
        </details>
      ) : null}
    </div>
  );
}

function BoardGroup({ title, items, selected, onSelect, hideHeading = false }: { title: string; items: BoardItem[]; selected: string | null; onSelect: (token: string) => void; hideHeading?: boolean }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      {hideHeading ? null : <h2 className="text-sm font-medium">{title}</h2>}
      <ul className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((board) => (
          <BoardCard key={board.id} board={board} active={board.id === selected} onSelect={() => onSelect(board.id)} />
        ))}
      </ul>
    </section>
  );
}

function BoardCard({ board, active, onSelect }: { board: BoardItem; active: boolean; onSelect: () => void }) {
  const t = useT(scenesMessages);
  const still = board.film?.poster ?? null;
  return (
    <li className="min-w-0">
      <button
        type="button"
        onClick={onSelect}
        aria-current={active ? "true" : undefined}
        className={`flex w-full min-w-0 gap-3 rounded-lg p-2 text-left transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${active ? "bg-surface" : ""}`}
      >
        <span className="flex aspect-[9/16] w-16 shrink-0 items-center justify-center overflow-hidden rounded-md border border-border bg-background">
          {still ? (
            // A real still from the finished film, not a picture made up for the list.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={still} alt="" className="size-full object-cover" loading="lazy" />
          ) : (
            <Clapperboard aria-hidden className="size-5 text-muted-foreground" />
          )}
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="truncate text-sm font-medium">{board.title}</span>
          <span className="font-mono text-xs tabular-nums text-muted-foreground">
            {board.format_label} · {board.seconds.toFixed(0)} s · {t("scenesCount", { count: board.shots })}
          </span>
          <span className="flex flex-wrap gap-1">
            {board.film || board.origin !== "made" ? null : <Badge tone="neutral">{t("notBuilt")}</Badge>}
            {board.problems.length > 0 ? <Badge tone="warning">{board.problems.length}</Badge> : null}
          </span>
        </span>
      </button>
    </li>
  );
}
