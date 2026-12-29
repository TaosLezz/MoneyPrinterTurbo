"use client";
import Link from "next/link";
import { useState } from "react";

import { Button, EmptyState, ErrorState, Field, Input, InlineAlert, SegmentedControl, Skeleton } from "@/components/ui";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { messages, STATE_KEY } from "./messages";
import { type BatchSummary, useBatches, useCreateBatch } from "./api";

const LENGTHS = [15, 30, 45, 60, 90] as const;
const RATIOS = ["9:16", "16:9", "1:1"] as const;
const COUNTS = ["1", "3", "5", "8"] as const;

export function BatchForm({ onCreated }: { onCreated: (id: string) => void }) {
  const t = useT(messages);
  const create = useCreateBatch();
  const [topic, setTopic] = useState("");
  const [count, setCount] = useState<string>("5");
  const [seconds, setSeconds] = useState<string>("30");
  const [ratio, setRatio] = useState<string>("9:16");
  const [style, setStyle] = useState("");
  const [auto, setAuto] = useState(false);
  const [consent, setConsent] = useState(false);

  const trimmed = topic.trim();
  const error = create.error instanceof ApiError ? create.error : null;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!trimmed || create.isPending) return;
    create.mutate(
      {
        engine: "creative",
        topic: trimmed,
        options: { count: Number(count), seconds: Number(seconds), aspect_ratio: ratio as "9:16", style: style.trim() },
        auto,
        consent,
        budget_usd: 0,
        prices: {},
      },
      { onSuccess: (detail: { id: string }) => onCreated(detail.id) },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-6" aria-busy={create.isPending}>
      <Field id="batch-topic" label={t("topic")} required>
        {(p) => (
          <Input
            id={p.id}
            aria-describedby={p.describedBy}
            aria-invalid={p.invalid || undefined}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={t("topicPlaceholder")}
            maxLength={300}
            autoFocus
          />
        )}
      </Field>
      <div className="grid gap-6 md:grid-cols-2">
        <SegmentedControl
          label={t("count")}
          value={count}
          onValueChange={setCount}
          options={COUNTS.map((c) => ({ value: c, label: c }))}
          name="batch-count"
        />
        <SegmentedControl
          label={t("length")}
          value={seconds}
          onValueChange={setSeconds}
          options={LENGTHS.map((s) => ({ value: String(s), label: String(s) }))}
          name="batch-seconds"
        />
        <SegmentedControl
          label={t("ratio")}
          value={ratio}
          onValueChange={setRatio}
          options={RATIOS.map((r) => ({ value: r, label: r }))}
          name="batch-ratio"
        />
        <Field id="batch-style" label={t("style")} hint={t("stylePlaceholder")}>
          {(p) => (
            <Input id={p.id} aria-describedby={p.describedBy} value={style} onChange={(e) => setStyle(e.target.value)} maxLength={200} />
          )}
        </Field>
      </div>
      <div className="flex flex-col gap-3 border-t border-border pt-5">
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          <span>
            <span className="block font-medium">{t("auto")}</span>
            <span className="block text-muted-foreground">{t("autoHint")}</span>
          </span>
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span className="text-muted-foreground">{t("consent")}</span>
        </label>
      </div>
      {error ? <InlineAlert tone="danger" title={error.message}>{error.hint}</InlineAlert> : null}
      {create.isError && !error ? <InlineAlert tone="danger">{t("formError")}</InlineAlert> : null}
      <div className="flex items-center gap-3">
        <Button type="submit" variant="primary" disabled={!trimmed || create.isPending} loading={create.isPending}>
          {create.isPending ? t("writing") : auto ? t("submitAuto") : t("submitReview")}
        </Button>
      </div>
    </form>
  );
}

export function EarlierBatches() {
  const t = useT(messages);
  const list = useBatches();
  if (list.isPending) return <Skeleton className="h-24 w-full" />;
  if (list.isError) return <ErrorState title={t("loadError")} hint={t("loadHint")} onRetry={() => void list.refetch()} retryLabel={t("retryPage")} />;
  if (!list.data?.length) return <EmptyState title={t("earlierEmpty")} />;
  return (
    <ol className="divide-y divide-border border-y border-border" aria-label={t("earlier")}>
      {list.data.map((row: BatchSummary) => (
        <li key={row.id} className="flex items-center gap-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{row.topic}</p>
            <p className="font-mono text-xs tabular-nums text-muted-foreground">
              {row.done} / {row.total} · {t(STATE_KEY[row.state] ?? "stateReady")}
            </p>
          </div>
          <Link href={`/create/batch?id=${row.id}`} className="text-sm text-primary underline-offset-4 hover:underline">
            {t("open")}
          </Link>
        </li>
      ))}
    </ol>
  );
}
