"use client";
import { mutationErrorText } from "@/features/mutation-error";
import { Plus, RotateCcw, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button, Progress, EmptyState, ErrorState, InlineAlert, Skeleton } from "@/components/ui";
import { useWriters } from "@/features/creative/api";
import { checkIdea, IdeaInput } from "./idea";
import { FilmGrid, finished, Preview, Script } from "./films";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { ITEM_KEY, messages, STATE_KEY } from "./messages";
import {
  type BatchDetail, type BatchItem, useAddItem, useBatch, useBuildBatch, useCancelBatch, useCancelItem,
  useEditItem, useRemoveItem, useRetryItem,
} from "./api";

const RUNNING = ["starting", "running", "writing", "write", "build", "voice"];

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
  return <Detail key={id} batch={batch.data} />;
}

function Detail({ batch }: { batch: BatchDetail }) {
  const t = useT(messages);
  const build = useBuildBatch();
  const cancel = useCancelBatch();
  const writers = useWriters();
  const paid = batch.engine === "creative" && Boolean(writers.data?.paid.length);
  const writer = paid ? JSON.stringify(writers.data) : "";
  const signature = JSON.stringify([writer, batch.items.map((item) => [item.n, item.idea])]);
  const [approval, approve] = useState<string | null>(null);
  const consent = paid && signature === approval;
  if (approval && !consent) approve(null);
  const queued = batch.items.filter((i) => i.state === "queued").length;
  const invalid = batch.items.find((item) =>
    item.state === "queued" && (batch.engine === "local" || batch.engine === "sitcom") && checkIdea(batch.engine, item.idea).invalid
  );
  // Opens that video's idea field: the row mounts again with its editor open and focused.
  const [fixing, setFixing] = useState<{ n: number; turn: number } | null>(null);
  const fix = invalid ? (
    <Button variant="primary" onClick={() => setFixing((last) => ({ n: invalid.n, turn: (last?.turn ?? 0) + 1 }))}>
      {t("fixIdea", { n: invalid.n })}
    </Button>
  ) : null;
  const actionError = [build, cancel].sort((a, b) => b.submittedAt - a.submittedAt)[0].error;
  const stateLabel = t(STATE_KEY[batch.state] ?? "stateReady");
  const films = batch.items.filter(finished);
  const failed = batch.items.filter((item) => item.state === "failed");
  const rows = [...failed, ...batch.items.filter((item) => item.state !== "failed" && !finished(item))];

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <section className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-4">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold [overflow-wrap:anywhere]">{batch.topic}</h2>
          <p role="status" className="mt-1 text-sm tabular-nums text-muted-foreground">
            {films.length} / {batch.total} {t("complete")}
            {failed.length > 0 && <span className="text-danger"> · {t("failures", { n: failed.length })}</span>}
            {!(failed.length && ["partial", "failed"].includes(batch.state)) && <> · {stateLabel}</>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {films.length > 0 && ["done", "partial"].includes(batch.state) && (
            <Preview header batch={batch} films={films} initial={films[0]} />
          )}
          {batch.phase === "ready" && queued > 0 ? (
            <>
              {paid ? (
                <label className="flex items-center gap-2 text-sm text-muted-foreground">
                  <input type="checkbox" checked={consent} onChange={(e) => approve(e.target.checked ? signature : null)} />
                  {t("consentShort")}
                </label>
              ) : null}
              {fix ?? (
                <Button variant="primary" loading={build.isPending} disabled={build.isPending || queued === 0 || (paid && !consent)}
                  onClick={() => build.mutate({ id: batch.id, body: { consent, budget_usd: 0, prices: {} } })}>
                  {t("buildCount", { n: queued })}
                </Button>
              )}
            </>
          ) : null}
          {batch.state === "interrupted" ? fix ?? (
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

      {actionError ? <InlineAlert tone="danger" title={t("actionError")}>{mutationErrorText(actionError)}</InlineAlert> : null}
      {batch.error ? <InlineAlert tone="danger" title={batch.error}>{batch.hint}</InlineAlert> : null}
      {batch.warnings.map((w) => <InlineAlert key={w} tone="info">{w}</InlineAlert>)}

      {batch.items.length === 0 ? (
        batch.state === "writing" ? <Progress label={t("writing")} value={null} /> : <EmptyState title={t("emptyItems")} />
      ) : (
        <section aria-label={t("rundown")} className="flex min-w-0 flex-col gap-5">
          {rows.length > 0 && (
            <ol className="divide-y divide-border border-b border-border">
              {rows.map((item) => {
                const open = fixing?.n === item.n;
                return <Row key={open ? `${item.n}:${fixing.turn}` : item.n} batch={batch} item={item} open={open} />;
              })}
            </ol>
          )}
          {films.length > 0 && <FilmGrid batch={batch} films={films} />}
        </section>
      )}
      {["ready", "building", "done"].includes(batch.phase) && (
        <AddRow batch={batch} writer={writer} />
      )}
    </div>
  );
}

/** The queue source of a video whose engine makes one job per video. */
const JOB_SOURCE: Record<string, string> = { local: "vietnamese", classic: "classic", sitcom: "sitcom" };

function Row({ batch, item, open }: { batch: BatchDetail; item: BatchItem; open: boolean }) {
  const t = useT(messages);
  const edit = useEditItem();
  const remove = useRemoveItem();
  const cancelItem = useCancelItem();
  const retry = useRetryItem();
  const [draft, setDraft] = useState<string | null>(open ? item.idea : null);
  const checked = checkIdea(batch.engine, draft ?? item.idea);
  const live = RUNNING.includes(item.state);
  const stage = batch.engine === "series" ? "" : item.stage;
  const editable = item.state === "queued" && (batch.phase === "ready" || batch.phase === "building");
  const errorText = item.state === "failed" ? item.error : "";
  const rowError = [edit, remove, cancelItem, retry].sort((a, b) => b.submittedAt - a.submittedAt)[0].error;

  return (
    <li className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-2 gap-y-2 py-3 sm:grid-cols-[2rem_minmax(0,1fr)_auto] sm:items-center"
      aria-current={live ? "step" : undefined}>
      <span className="self-start pt-0.5 font-mono text-xs text-muted-foreground">{String(item.n).padStart(2, "0")}</span>
      <div className="min-w-0 [overflow-wrap:anywhere]">
        <h3 className="line-clamp-2 text-sm font-medium">{item.idea || t("ideaRow", { n: item.n })}</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          <span className={item.state === "failed" ? "text-danger" : undefined}>
            {t(ITEM_KEY[item.state] ?? "itemStateQueued")}
          </span>
          {!live && stage && ` · ${stage}`}
          {item.voice && ` · ${t("voice")}: ${item.voice}`}
          {item.score != null && ` · ${t("score")}: ${item.score}`}
          {item.provider && ` · ${t("provider")}: ${item.provider}`}
        </p>
        {live && (
          <Progress className="mt-2 max-w-md" label={t("progress")} stage={stage}
            value={item.percent == null ? null : item.percent * 100} />
        )}
        {errorText && (
          <p className="mt-1 text-sm text-danger">
            {errorText} <span className="text-muted-foreground">{item.hint}</span>
            {JOB_SOURCE[batch.engine] && item.child_id ? (
              <Link className="ml-2 text-accent underline underline-offset-4" href={`/queue?job=${encodeURIComponent(`${JOB_SOURCE[batch.engine]}:${item.child_id}`)}`}>
                {t("errorDetails")}
              </Link>
            ) : null}
          </p>
        )}
        {rowError && <p className="mt-1 text-sm text-danger" role="alert">{mutationErrorText(rowError)}</p>}
      </div>
      <div className="col-start-2 flex flex-wrap items-center gap-2 sm:col-start-3">
        {(item.idea || editable) && (
          <Button variant="ghost" size="sm" aria-expanded={draft !== null} aria-controls={`idea-${item.n}`}
            onClick={() => setDraft(draft === null ? item.idea : null)}>{t("editIdea")}</Button>
        )}
        {item.state === "queued" && batch.phase === "ready" ? (
          <Button variant="ghost" size="sm" icon={<X aria-hidden />} loading={remove.isPending} onClick={() => remove.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("removeItem")}
          </Button>
        ) : null}
        {live && batch.engine !== "series" ? (
          <Button variant="ghost" size="sm" loading={cancelItem.isPending} onClick={() => cancelItem.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("cancelItem")}
          </Button>
        ) : null}
        {batch.engine !== "series" && (item.state === "failed" || item.state === "cancelled") ? (
          <Button variant="secondary" size="sm" icon={<RotateCcw aria-hidden />} loading={retry.isPending} onClick={() => retry.mutate({ id: batch.id, body: { n: item.n } })}>
            {t("retryItem")}
          </Button>
        ) : null}
      </div>
      <div id={`idea-${item.n}`} hidden={draft === null} className="col-span-full sm:col-start-2 sm:col-end-[-1]">
        {!editable && draft !== null && <p className="text-sm [overflow-wrap:anywhere]">{item.idea}</p>}
        {item.hook && <p className="mb-2 text-sm text-muted-foreground [overflow-wrap:anywhere]">{item.hook}</p>}
        {editable && draft !== null && (
          <form className="flex flex-wrap gap-2" onSubmit={(event) => {
            event.preventDefault();
            if (!checked.invalid) edit.mutate({ id: batch.id, body: { n: item.n, idea: checked.text } }, { onSuccess: () => setDraft(null) });
          }}>
            <IdeaInput engine={batch.engine} aria-label={t("editIdea")} value={draft}
              onChange={(event) => setDraft(event.target.value)} autoFocus />
            <Button type="submit" loading={edit.isPending} disabled={checked.invalid}>{t("save")}</Button>
            <Button variant="ghost" onClick={() => setDraft(null)}>{t("dismiss")}</Button>
          </form>
        )}
      </div>
      {item.script && <div className="col-span-full sm:col-start-2 sm:col-end-[-1]"><Script item={item} /></div>}
    </li>
  );
}

function AddRow({ batch, writer }: { batch: BatchDetail; writer: string }) {
  const t = useT(messages);
  const add = useAddItem();
  const [idea, setIdea] = useState("");
  const [approval, approve] = useState("");
  const paid = Boolean(writer);
  const consent = paid && approval === writer;
  if (approval && !consent) approve("");
  const checked = checkIdea(batch.engine, idea);
  const error = add.error;
  return (
    <form aria-label={t("addItem")} className="flex max-w-3xl flex-col gap-3" onSubmit={(e) => {
      e.preventDefault();
      if (checked.invalid || (paid && !consent)) return;
      add.mutate({ id: batch.id, body: { idea: checked.text, consent } }, { onSuccess: () => { setIdea(""); approve(""); } });
    }}>
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1">
          <label htmlFor="batch-add-idea" className="mb-1 block text-sm text-muted-foreground">{t("addItem")}</label>
          <IdeaInput optional engine={batch.engine} id="batch-add-idea" value={idea} onChange={(e) => { setIdea(e.target.value); approve(""); }} placeholder={t("addPlaceholder")} />
        </div>
        <Button type="submit" icon={<Plus aria-hidden />} variant="secondary" disabled={checked.invalid || (paid && !consent)} loading={add.isPending}>{t("addButton")}</Button>
      </div>
      {paid && <label className="flex items-center gap-2 text-sm text-muted-foreground">
        <input type="checkbox" checked={consent} onChange={(e) => approve(e.target.checked ? writer : "")} />
        {t("consentShort")}
      </label>}
      {error ? <InlineAlert tone="danger">{mutationErrorText(error)}</InlineAlert> : null}
    </form>
  );
}
