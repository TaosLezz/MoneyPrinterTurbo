"use client";
import Link from "next/link";
import { useState } from "react";

import { Button, EmptyState, ErrorState, Input, InlineAlert, Skeleton } from "@/components/ui";
import { CompareVideos, type CompareItem, type MediaRef } from "@/components/ui/media";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { ITEM_KEY, messages, STATE_KEY } from "./messages";
import {
  type BatchDetail, type BatchItem, useAddItem, useBatch, useBuildBatch, useCancelBatch, useCancelItem,
  useEditItem, useRemoveItem, useRetryItem,
} from "./api";

const RUNNING = ["starting", "running"];

export function BatchView({ id }: { id: string }) {
  const t = useT(messages);
  const batch = useBatch(id);
  if (batch.isPending) return <Skeleton className="h-64 w-full" />;
  if (batch.isError) {
    const missing = batch.error instanceof ApiError && batch.error.status === 404;
    return missing
      ? <EmptyState title={t("notFound")} action={<Link className="text-sm text-primary" href="/create/batch">{t("back")}</Link>} />
      : <ErrorState title={t("loadError")} hint={t("loadHint")} retryLabel={t("retryPage")} onRetry={() => void batch.refetch()} />;
  }
  return <Detail batch={batch.data} />;
}

function Detail({ batch }: { batch: BatchDetail }) {
  const t = useT(messages);
  const build = useBuildBatch();
  const cancel = useCancelBatch();
  const [consent, setConsent] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const queued = batch.items.filter((i) => i.state === "queued").length;
  const actionError = [build, cancel].find((m) => m.error)?.error;
  const stateLabel = t(STATE_KEY[batch.state] ?? "stateReady");
  const compare = batch.items.filter((i) => i.film && picked.includes(String(i.n)));
  // Every video failed for the same reason: say it once, above the list, not on every row.
  const failed = batch.items.filter((i) => i.state === "failed");
  const sharedFailure =
    batch.state === "failed" && failed.length === batch.items.length && failed.every((i) => i.error === failed[0].error)
      ? failed[0]
      : null;

  const toggle = (n: number) =>
    setPicked((prev) => {
      const key = String(n);
      if (prev.includes(key)) return prev.filter((k) => k !== key);
      return [...prev.slice(-1), key];
    });

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <p className="text-base font-medium">{batch.topic}</p>
          <p className="mt-1 font-mono text-sm tabular-nums text-muted-foreground">
            {batch.done} / {batch.total} · {stateLabel}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {batch.phase === "ready" && queued > 0 ? (
            <>
              {batch.items.length > 0 ? (
                <label className="flex items-center gap-2 text-sm text-muted-foreground">
                  <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                  {t("consentShort")}
                </label>
              ) : null}
              <Button variant="primary" loading={build.isPending} disabled={build.isPending || queued === 0}
                onClick={() => build.mutate({ id: batch.id, body: { consent, budget_usd: 0, prices: {} } })}>
                {t("buildCount", { n: queued })}
              </Button>
            </>
          ) : null}
          {batch.state === "interrupted" ? (
            <Button variant="primary" loading={build.isPending} disabled={build.isPending}
              onClick={() => build.mutate({ id: batch.id, body: { consent: false, budget_usd: 0, prices: {} } })}>
              {t("resume")}
            </Button>
          ) : null}
          {batch.state === "running" || batch.state === "writing" || batch.state === "ready" || batch.state === "interrupted" ? (
            <Button variant="secondary" loading={cancel.isPending} onClick={() => cancel.mutate({ id: batch.id, body: undefined })}>
              {t("cancelBatch")}
            </Button>
          ) : null}
        </div>
      </section>

      {actionError ? <InlineAlert tone="danger" title={t("actionError")}>{actionError instanceof ApiError ? actionError.hint : null}</InlineAlert> : null}
      {batch.error ? <InlineAlert tone="danger" title={batch.error}>{batch.hint}</InlineAlert> : null}
      {sharedFailure ? <InlineAlert tone="danger" title={sharedFailure.error}>{sharedFailure.hint}</InlineAlert> : null}
      {batch.warnings.map((w) => <InlineAlert key={w} tone="info">{w}</InlineAlert>)}

      {batch.items.length === 0 ? (
        <EmptyState title={batch.state === "writing" ? t("writing") : t("emptyItems")} />
      ) : (
        <section aria-label={t("rundown")}>
          <ol className="divide-y divide-border border-y border-border">
            {batch.items.map((item) => (
              <Row key={item.n} batch={batch} item={item} picked={picked.includes(String(item.n))} onPick={toggle}
                sharedFailureText={sharedFailure !== null} />
            ))}
          </ol>
        </section>
      )}

      {batch.phase !== "writing" && batch.phase !== "failed" ? <AddRow batch={batch} /> : null}

      {compare.length === 2 ? (
        <section className="flex flex-col gap-3">
          <h2 className="text-sm font-medium">{t("compare")}</h2>
          <CompareVideos
            items={compare.map((i): CompareItem => ({
              id: String(i.n),
              label: i.idea,
              media: i.film as unknown as MediaRef,
              facts: <span className="font-mono text-xs tabular-nums">{i.score ?? "—"}</span>,
            }))}
          />
        </section>
      ) : batch.items.some((i) => i.film) ? (
        <p className="text-sm text-muted-foreground">{t("compareHint")}</p>
      ) : null}
    </div>
  );
}

function Row({ batch, item, picked, onPick, sharedFailureText }: { batch: BatchDetail; item: BatchItem; picked: boolean; onPick: (n: number) => void; sharedFailureText: boolean }) {
  const t = useT(messages);
  const edit = useEditItem();
  const remove = useRemoveItem();
  const cancelItem = useCancelItem();
  const retry = useRetryItem();
  const [draft, setDraft] = useState<string | null>(null);
  const live = RUNNING.includes(item.state);
  const editable = item.state === "queued" && (batch.phase === "ready" || batch.phase === "building");
  const errorText = item.state === "failed" ? item.error : "";
  const rowError = [edit, remove, cancelItem, retry].find((m) => m.error)?.error;

  return (
    <li data-testid="batch-item" className="grid gap-3 py-4 md:grid-cols-[2.5rem_minmax(0,1fr)_auto] md:items-start" aria-current={live ? "step" : undefined}>
      <span className="relative flex h-full flex-col items-start gap-1 font-mono text-xs tabular-nums text-muted-foreground">
        {live ? <span aria-hidden className="absolute -left-3 top-0 h-full w-px bg-primary" /> : null}
        {String(item.n).padStart(2, "0")}
      </span>
      <div className="min-w-0">
        {editable && draft !== null ? (
          <form className="flex gap-2" onSubmit={(e) => {
            e.preventDefault();
            const idea = draft.trim();
            if (!idea) return;
            edit.mutate({ id: batch.id, body: { n: item.n, idea } }, { onSuccess: () => setDraft(null) });
          }}>
            <Input aria-label={t("editIdea")} value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300} autoFocus />
            <Button type="submit" variant="secondary" loading={edit.isPending}>{t("editIdea")}</Button>
          </form>
        ) : (
          <p className="text-sm font-medium">{item.idea}</p>
        )}
        {item.hook ? <p className="mt-1 text-sm text-muted-foreground">{item.hook}</p> : null}
        <p className="mt-1 text-xs text-muted-foreground">
          {t(ITEM_KEY[item.state] ?? "itemStateQueued")}
          {item.stage ? ` · ${item.stage}` : ""}
          {item.provider ? ` · ${t("provider")}: ${item.provider}` : ""}
          {item.voice ? ` · ${t("voice")}: ${item.voice}` : ""}
          {item.score != null ? ` · ${t("score")}: ${item.score}` : ""}
        </p>
        {live ? (
          <p className="mt-2 text-xs text-muted-foreground" role="status" aria-live="polite">
            {item.percent != null ? `${Math.round(item.percent)}%` : t("noPercent")}
          </p>
        ) : null}
        {errorText && !sharedFailureText ? (
          <p className="mt-2 text-sm text-destructive" role="alert">
            {errorText} {item.hint ? <span className="text-muted-foreground">{item.hint}</span> : null}
          </p>
        ) : null}
        {item.script ? (
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">{t("scriptTitle")}</summary>
            <p className="mt-2 whitespace-pre-line leading-6 text-secondary-foreground">{item.script}</p>
          </details>
        ) : null}
        {item.film ? (
          <div className="mt-3 max-w-sm">
            <video key={item.film.url as string} src={item.film.url as string} controls preload="metadata"
              className="aspect-[9/16] w-full rounded-md bg-black" aria-label={item.idea} />
          </div>
        ) : null}
        {rowError ? <p className="mt-2 text-xs text-destructive" role="alert">{t("actionError")}</p> : null}
      </div>
      <div className="flex flex-wrap items-center gap-2 md:justify-end">
        {editable && draft === null ? (
          <Button variant="ghost" size="sm" onClick={() => setDraft(item.idea)}>{t("editIdea")}</Button>
        ) : null}
        {item.state === "queued" && batch.phase === "ready" ? (
          <Button variant="ghost" size="sm" loading={remove.isPending} onClick={() => remove.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("removeItem")}
          </Button>
        ) : null}
        {live ? (
          <Button variant="ghost" size="sm" loading={cancelItem.isPending} onClick={() => cancelItem.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("cancelItem")}
          </Button>
        ) : null}
        {item.state === "failed" || item.state === "cancelled" ? (
          <Button variant="secondary" size="sm" loading={retry.isPending} onClick={() => retry.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("retryItem")}
          </Button>
        ) : null}
        {item.film ? (
          <Button variant={picked ? "primary" : "ghost"} size="sm" aria-pressed={picked} onClick={() => onPick(item.n)}>
            {picked ? t("picked") : t("pick")}
          </Button>
        ) : null}
      </div>
    </li>
  );
}

function AddRow({ batch }: { batch: BatchDetail }) {
  const t = useT(messages);
  const add = useAddItem();
  const [idea, setIdea] = useState("");
  const [consent, setConsent] = useState(false);
  const error = add.error instanceof ApiError ? add.error : null;
  return (
    <form className="flex flex-col gap-3" onSubmit={(e) => {
      e.preventDefault();
      const text = idea.trim();
      if (!text) return;
      add.mutate({ id: batch.id, body: { idea: text, consent } }, { onSuccess: () => setIdea("") });
    }}>
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-[16rem] flex-1">
          <label htmlFor="batch-add-idea" className="mb-1 block text-sm text-muted-foreground">{t("addItem")}</label>
          <Input id="batch-add-idea" value={idea} onChange={(e) => setIdea(e.target.value)} placeholder={t("addPlaceholder")} maxLength={300} />
        </div>
        <Button type="submit" variant="secondary" disabled={!idea.trim()} loading={add.isPending}>{t("addButton")}</Button>
      </div>
      <label className="flex items-center gap-2 text-sm text-muted-foreground">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        {t("consentShort")}
      </label>
      {error ? <InlineAlert tone="danger" title={error.message}>{error.hint}</InlineAlert> : null}
    </form>
  );
}
