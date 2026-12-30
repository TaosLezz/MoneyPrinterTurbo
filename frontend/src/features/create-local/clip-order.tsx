import { Button, Skeleton } from "@/components/ui";
import { useT } from "@/i18n";
import { useLibraryItems, type LibraryItem } from "../library/api";
import { DEFAULT_SORT, EMPTY_FILTERS } from "../library/url-state";
import { messages } from "./messages";

type Props = { ids: string[]; scenes: number; disabled: boolean; change: (ids: string[]) => void };

export function ClipOrder({ ids, scenes, disabled, change }: Props) {
  const t = useT(messages);
  const query = useLibraryItems({ ...EMPTY_FILTERS, kind: "clip" }, DEFAULT_SORT);
  const clips = query.data?.pages.flatMap(page => page.items).filter(row => row.kind === "clip" && row.online) ?? [];
  const label = (row: LibraryItem) => [row.title, row.duration != null && t("secondsOption", { count: row.duration }), row.id.slice(0, 6)].filter(Boolean).join(" · ");
  return (
    <>
      <p role="status" className="text-sm">{t("clipCount", { count: ids.length, scenes })}</p>
      {query.isPending ? <Skeleton className="h-10" /> : null}
      {query.isError ? <Button onClick={() => void query.refetch()}>{t("retryClips")}</Button> : null}
      {clips.length ? (
        <select className="w-full rounded-md border border-input-border bg-surface p-2 text-sm"
          aria-label={t("addClip")} disabled={disabled || ids.length >= scenes} value=""
          onChange={event => change([...ids, event.target.value])}>
          <option value="" disabled>{t("addClip")}</option>
          {clips.map(row => <option key={row.id} value={row.id} disabled={ids.includes(row.id)}>{label(row)}</option>)}
        </select>
      ) : query.isSuccess && !query.hasNextPage ? <p>{t("noClips")}</p> : null}
      {query.hasNextPage && <Button variant="secondary" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>{t("moreClips")}</Button>}
      <ol className="grid gap-3 sm:grid-cols-2">
        {ids.map((id, i) => {
          const clip = clips.find(row => row.id === id);
          const scene = t("clipScene", { index: i + 1 });
          return (
            <li key={id} className="min-w-0 break-words text-sm">
              {scene} · {clip ? label(clip) : id.slice(0, 6)}
              {clip?.media && <video className="w-full" aria-label={scene} controls preload="none" src={clip.media.url} />}
              <Button variant="ghost" size="sm" disabled={disabled} onClick={() => change(ids.filter(key => key !== id))}>
                {t("removeClip", { index: i + 1 })}
              </Button>
            </li>
          );
        })}
      </ol>
    </>
  );
}
