"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { useState } from "react";
import { ChevronDown, ChevronRight, RotateCcw } from "lucide-react";

import { Badge, Button, Checkbox, ErrorState, InlineAlert, Skeleton } from "@/components/ui";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { logicMessages } from "./messages.logic";
import { useContinueRequest, useRequest, useRequests, type RequestDetail, type RequestSummary } from "./api";
import { messages } from "./messages";
import { isActiveState, requestStateLabel } from "./logic";

/** Earlier and running requests. A row opens its ideas, costs and errors; nothing is invented. */
export function RequestsList() {
  const t = useT(messages);
  const list = useRequests();
  const [openId, setOpenId] = useState<string | null>(null);

  if (list.isPending) return <Skeleton className="h-28 w-full" />;
  if (list.isError) {
    return <ErrorState title={t("loadFailed")} cause={asApiError(list.error).message} retryLabel={t("retry")} onRetry={() => void list.refetch()} />;
  }
  if (list.data.length === 0) return <p className="text-sm text-muted-foreground">{t("requestsEmpty")}</p>;

  return (
    <ul className="flex flex-col divide-y divide-border border-y border-border">
      {list.data.map((row) => (
        <RequestRow key={row.id} row={row} open={openId === row.id} onToggle={() => setOpenId(openId === row.id ? null : row.id)} />
      ))}
    </ul>
  );
}

function RequestRow({ row, open, onToggle }: { row: RequestSummary; open: boolean; onToggle: () => void }) {
  const t = useT(messages);
  const lt = useT(logicMessages);
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <li className="flex flex-col">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center gap-3 py-3 text-left transition-colors hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <Chevron aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-medium">{row.topic}</span>
          <span className="text-xs tabular-nums text-muted-foreground">
            {t("requestSummary", { count: row.count, seconds: row.seconds, ratio: row.aspect_ratio })}
            {row.paid ? ` · ${t("paid")}` : ""}
          </span>
        </span>
        <Badge tone={row.state === "failed" ? "danger" : isActiveState(row.state) ? "accent" : "neutral"}>{requestStateLabel(row.state, lt)}</Badge>
      </button>
      {open ? <RequestDetails id={row.id} /> : null}
    </li>
  );
}

function RequestDetails({ id }: { id: string }) {
  const t = useT(messages);
  const detail = useRequest(id);
  if (detail.isPending) return <Skeleton className="my-3 h-24 w-full" />;
  if (detail.isError) {
    return <ErrorState title={t("loadFailed")} cause={asApiError(detail.error).message} retryLabel={t("retry")} onRetry={() => void detail.refetch()} />;
  }
  return <RequestBody detail={detail.data} />;
}

function RequestBody({ detail }: { detail: RequestDetail }) {
  const t = useT(messages);
  const continueRun = useContinueRequest();
  const [paidOk, setPaidOk] = useState(false);
  const errors = Object.entries(detail.errors);
  return (
    <div className="flex flex-col gap-4 pb-4 pl-7">
      {detail.last_line && isActiveState(detail.state) ? (
        <p className="text-xs text-muted-foreground" aria-live="polite">{detail.last_line}</p>
      ) : null}
      {detail.budget_reached ? <InlineAlert tone="warning">{t("budgetReached")}</InlineAlert> : null}
      {detail.paid && detail.spent_usd > 0 ? <p className="text-xs tabular-nums text-muted-foreground">{t("spent", { usd: detail.spent_usd.toFixed(2) })}</p> : null}
      {detail.ideas.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("noIdeas")}</p>
      ) : (
        <section aria-label={t("ideas")} className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">{t("ideas")}</h3>
          <ol className="flex flex-col gap-3">
            {detail.ideas.map((idea, index) => (
              <li key={idea.id} className="flex flex-col gap-1 border-l border-border pl-4">
                <span className="text-sm font-medium">
                  {index + 1}. {idea.title}
                </span>
                <span className="text-sm text-muted-foreground">{idea.hook}</span>
                <span className="text-xs tabular-nums text-muted-foreground">
                  {idea.format} · {idea.duration} s
                  {idea.estimated_cost_usd > 0 ? ` · ${t("cost")} ${idea.estimated_cost_usd.toFixed(2)} USD` : ""}
                  {idea.score !== null ? ` · ${idea.score}` : ""}
                </span>
              </li>
            ))}
          </ol>
        </section>
      )}
      {detail.videos.length > 0 ? (
        <section aria-label={t("rowScripts")} className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">{t("rowScripts")}</h3>
          <ol className="flex flex-col gap-3">
            {detail.videos.map((video) => (
              <li key={video.n} className="flex flex-col gap-1 border-l border-border pl-4">
                <span className="text-sm font-medium">{video.idea || `${video.n}`}</span>
                {video.script ? <span className="text-sm text-muted-foreground">{t("rowScript", { title: video.script })}</span> : null}
                <span className="text-xs tabular-nums text-muted-foreground">
                  {t("rowBeats", { hooks: video.hooks, beats: video.beats })}
                  {video.voice ? ` · ${t("rowVoice", { voice: video.voice })}` : ""}
                  {typeof video.score === "number" ? ` · ${t("rowScore", { score: video.score })}` : ""}
                </span>
                {video.error ? <span className="text-sm text-danger">{t("rowError", { error: video.error })}</span> : null}
                <span className="flex flex-wrap gap-4 pt-1 text-sm">
                  {video.storyboard ? (
                    <Link href={`/create/creative?tab=scenes&board=${encodeURIComponent(video.storyboard)}`} className="text-accent underline-offset-4 hover:underline">
                      {t("rowStoryboard")}
                    </Link>
                  ) : null}
                  {video.video && typeof video.video.url === "string" ? (
                    <a href={video.video.url} className="text-accent underline-offset-4 hover:underline">
                      {t("rowVideo")}
                    </a>
                  ) : null}
                </span>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
      {errors.length > 0 ? (
        <section className="flex flex-col gap-1">
          <h3 className="text-sm font-medium text-danger">{t("errors")}</h3>
          {errors.map(([key, text]) => (
            <p key={key} className="text-sm text-muted-foreground">{text}</p>
          ))}
        </section>
      ) : null}
      {detail.can_continue ? (
        <div className="flex flex-col gap-3">
          {detail.paid ? (
            <label className="flex items-start gap-2.5 text-sm">
              <Checkbox checked={paidOk} onCheckedChange={(value) => setPaidOk(value === true)} disabled={continueRun.isPending} />
              <span>{t("continueConsent")}</span>
            </label>
          ) : null}
          <div>
          <Button
            variant="secondary"
            size="sm"
            icon={<RotateCcw />}
            loading={continueRun.isPending}
            disabled={detail.paid && !paidOk}
            onClick={() => continueRun.mutate({ id: detail.id, consent: detail.paid && paidOk })}
          >
            {t("continueMissing")}
          </Button>
          {continueRun.isError ? <p className="mt-2 text-sm text-danger">{mutationErrorText(continueRun.error)}</p> : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
