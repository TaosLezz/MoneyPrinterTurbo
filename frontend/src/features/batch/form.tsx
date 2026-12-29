"use client";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button, EmptyState, ErrorState, Field, Input, InlineAlert, SegmentedControl, Skeleton } from "@/components/ui";
import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { VoicePicker } from "@/features/voices/voice-picker";
import { messages, STATE_KEY } from "./messages";
import type { BatchPrefill } from "./prefill";
import {
  type BatchSummary, type StyleOption, useBatches, useCreateBatch, usePlanVoice, useStyleOptions, useWriteAngles,
} from "./api";

const LENGTHS = [15, 30, 45, 60, 90] as const;
const RATIOS = ["9:16", "16:9", "1:1"] as const;
const COUNTS = ["1", "3", "5", "8"] as const;
const VOICE_ENGINES: EngineId[] = ["local", "classic"];
const FORM_ID = "batch-form";
const MAX_VIDEOS = 10;

type EngineId = "creative" | "local" | "sitcom" | "classic";
/** Batch engine → the style name /create/options uses for the same way of making video. */
const ENGINES: { id: EngineId; style: string; label: "engineCreative" | "engineLocal" | "engineSitcom" | "engineClassic" }[] = [
  { id: "creative", style: "creative", label: "engineCreative" },
  { id: "local", style: "local", label: "engineLocal" },
  { id: "sitcom", style: "sitcom", label: "engineSitcom" },
  { id: "classic", style: "stock", label: "engineClassic" },
];

const normalise = (text: string) => text.trim().toLowerCase().split(/\s+/).join(" ");

/** Rows follow the count: extra rows are the topic until the person edits them; dropped rows come off the end. */
function resizeRows(rows: string[], count: number, topic: string): string[] {
  if (rows.length >= count) return rows.slice(0, count);
  return [...rows, ...Array.from({ length: count - rows.length }, () => topic)];
}

export function BatchForm({ onCreated, earlier, prefill }: { onCreated: (id: string) => void; earlier?: ReactNode; prefill?: BatchPrefill }) {
  const t = useT(messages);
  const create = useCreateBatch();
  const options = useStyleOptions();
  const writeAngles = useWriteAngles();
  // The home page may hand over the topic and the number of videos; each video then gets its own row, ready to type.
  const initialEngine = (prefill?.engine as EngineId | undefined) ?? "creative";
  const initialTopic = prefill?.topic ?? "";
  const initialCount = prefill?.count ?? 5;
  const [engine, setEngine] = useState<EngineId>(initialEngine);
  const [topic, setTopic] = useState(initialTopic);
  const [count, setCount] = useState<string>(String(initialCount));
  const [seconds, setSeconds] = useState<string>(String(prefill?.seconds ?? 30));
  const [ratio, setRatio] = useState<string>(prefill?.ratio ?? "9:16");
  const [style, setStyle] = useState(prefill?.style ?? "");
  const [voice, setVoice] = useState<string | null>(null);
  const [auto, setAuto] = useState(false);
  const [consent, setConsent] = useState(false);
  const [rows, setRows] = useState<string[]>(() =>
    initialEngine !== "creative" && initialTopic ? Array.from({ length: initialCount }, () => initialTopic) : []);
  const [rowsTopic, setRowsTopic] = useState(initialTopic.trim());
  const countOptions = Array.from(new Set([...COUNTS, String(initialCount)])).sort((a, b) => Number(a) - Number(b));
  const [note, setNote] = useState<{ tone: "info" | "danger"; text: string } | null>(null);
  const [needsConsent, setNeedsConsent] = useState(false);
  // One key per form: a double click sends the same key, so the server creates one batch.
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  const trimmed = topic.trim();
  const isBatch = engine !== "creative";
  const countNumber = Number(count);
  const option = (id: EngineId): StyleOption | undefined =>
    options.data?.find((o) => o.style === ENGINES.find((e) => e.id === id)?.style);
  const current = option(engine);
  const engineReady = current?.state === "ready";
  const paidWriter = Boolean(current?.may_charge);
  const plan = usePlanVoice(trimmed, engine === "local" && engineReady);
  const voiceProblem = plan.data?.problems?.[0]?.message ?? "";
  const voiceName = plan.data?.voice_name ?? "";

  const changeTopic = (next: string) => {
    setTopic(next);
    // Rows still holding the old topic follow the new one; rows the person typed stay as they are.
    setRows((prev) => prev.map((row) => (row.trim() === rowsTopic ? next : row)));
    setRowsTopic(next.trim());
  };
  const chooseEngine = (id: EngineId) => {
    setEngine(id);
    if (id !== "creative" && rows.length === 0) {
      setRows(resizeRows([], countNumber, trimmed));
      setRowsTopic(trimmed);
    }
  };
  const chooseCount = (value: string) => {
    setCount(value);
    if (isBatch) setRows((prev) => resizeRows(prev, Number(value), trimmed));
  };

  // Equal angles are marked: the second and later copies name the first video they repeat.
  const firstSeen = new Map<string, number>();
  const sameAs = new Map<number, number>();
  rows.forEach((row, index) => {
    const key = normalise(row);
    if (!key) return;
    const seen = firstSeen.get(key);
    if (seen === undefined) firstSeen.set(key, index);
    else sameAs.set(index, seen);
  });
  const emptyRows = rows.some((row) => !row.trim());
  const ideasOk = !isBatch || (rows.length > 0 && !emptyRows && sameAs.size === 0);

  const missing: MissingItem[] = [];
  if (current && !engineReady) missing.push({ id: "engine", text: current.reason || t("engineHint"), href: current.settings ?? undefined });
  if (isBatch && emptyRows) missing.push({ id: "ideas", text: t("noIdeas") });
  if (isBatch && sameAs.size > 0) missing.push({ id: "same", text: t("ideaSame", { n: (sameAs.values().next().value ?? 0) + 1 }) });
  if (engine === "local" && voice === null && voiceProblem) missing.push({ id: "voice", text: voiceProblem, href: "/settings/tts" });
  if (isBatch && paidWriter && !consent) missing.push({ id: "consent", text: t("consentWriter") });

  const canSubmit = Boolean(trimmed) && engineReady && ideasOk && !create.isPending && !(isBatch && paidWriter && !consent);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    create.mutate(
      {
        engine,
        topic: trimmed,
        options: { count: isBatch ? rows.length : countNumber, seconds: Number(seconds), aspect_ratio: ratio as "9:16", style: style.trim() },
        auto,
        consent,
        budget_usd: 0,
        prices: {},
        voice: VOICE_ENGINES.includes(engine) ? voice ?? "" : "",
        ideas: isBatch ? rows.map((row) => row.trim()) : [],
        write_ideas: false,
        idempotency_key: idempotencyKey,
      },
      { onSuccess: (detail: { id: string }) => onCreated(detail.id) },
    );
  };

  /** All rows from the writer, or one row again (`index`). The writer is only asked when the person does it. */
  const writeIdeas = (index?: number) => {
    if (paidWriter && !consent) {
      setNeedsConsent(true);
      setNote({ tone: "danger", text: t("ideasNeedConsent") });
      return;
    }
    setNote(null);
    writeAngles.mutate(
      { topic: trimmed, count: index === undefined ? countNumber : 1, seconds: Number(seconds), aspect_ratio: ratio as "9:16", consent },
      {
        onSuccess: (out) => {
          setNeedsConsent(false);
          if (index === undefined) {
            setRows(resizeRows(out.angles, countNumber, trimmed));
            setRowsTopic(trimmed);
            setNote({
              tone: out.angles.length < countNumber ? "danger" : "info",
              text: out.angles.length < countNumber
                ? t("writeIdeasShort", { n: out.angles.length })
                : t("writeIdeasDone", { n: out.angles.length, writer: out.writer }),
            });
          } else if (out.angles[0]) {
            const angle = out.angles[0];
            setRows((prev) => prev.map((row, i) => (i === index ? angle : row)));
          }
        },
        onError: (error) => {
          if (error instanceof ApiError && error.status === 422) {
            setNeedsConsent(true);
            setNote({ tone: "danger", text: t("ideasNeedConsent") });
          } else if (error instanceof ApiError && error.status === 409) {
            setNote({ tone: "info", text: t("writeIdeasNone") });
          } else {
            setNote({ tone: "danger", text: t("writeIdeasFailed") });
          }
        },
      },
    );
  };

  const made: ReactNode[] = [
    `${t("engineLabel")}: ${t(ENGINES.find((e) => e.id === engine)?.label ?? "engineCreative")}`,
    `${isBatch ? rows.length : countNumber} · ${seconds} s · ${ratio}`,
  ];
  if (VOICE_ENGINES.includes(engine)) {
    made.push(`${t("voiceLabel")}: ${voice ?? (voiceName ? `${t("voiceAuto")} · ${voiceName}` : t("voiceAuto"))}`);
  }

  const action = (
    <Button type="submit" form={FORM_ID} variant="primary" disabled={!canSubmit} loading={create.isPending}>
      {create.isPending ? t("writing") : isBatch ? (auto ? t("createBatchAuto") : t("createBatch")) : auto ? t("submitAuto") : t("submitReview")}
    </Button>
  );
  // The tick stands above the button before the first call: the options say whether the writer may bill.
  const consentNode = engine === "creative" || paidWriter || needsConsent ? (
    <label className="flex items-start gap-3">
      <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
      <span>{isBatch ? t("consentWriter") : t("consent")}</span>
    </label>
  ) : null;

  const error = create.error instanceof ApiError ? create.error : null;

  return (
    <CreateFrame
      intro={t("intro")}
      made={made}
      missing={missing}
      consent={consentNode}
      action={action}
      alerts={(
        <>
          {error ? <InlineAlert tone="danger" title={error.message}>{error.hint}</InlineAlert> : null}
          {create.isError && !error ? <InlineAlert tone="danger">{t("formError")}</InlineAlert> : null}
        </>
      )}
    >
      <form id={FORM_ID} onSubmit={submit} className="flex flex-col gap-8" aria-busy={create.isPending}>
        <Field id="batch-topic" label={t("topic")} required>
          {(p) => (
            <Input
              id={p.id}
              aria-describedby={p.describedBy}
              aria-invalid={p.invalid || undefined}
              value={topic}
              onChange={(e) => changeTopic(e.target.value)}
              placeholder={t("topicPlaceholder")}
              maxLength={300}
              autoFocus
            />
          )}
        </Field>

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-medium">{t("engineLabel")}</legend>
          {options.isPending ? <Skeleton className="h-24 w-full" /> : null}
          {options.isError ? (
            <ErrorState title={t("loadError")} hint={t("loadHint")} retryLabel={t("retryPage")} onRetry={() => void options.refetch()} />
          ) : null}
          {options.data ? (
            <div className="flex flex-col divide-y divide-border border-y border-border">
              {ENGINES.map((item) => {
                const opt = option(item.id);
                const ready = opt?.state === "ready";
                return (
                  <label key={item.id} className={`flex items-start gap-3 py-3 text-sm ${ready ? "" : "text-muted-foreground"}`}>
                    <input
                      type="radio"
                      name="batch-engine"
                      className="mt-1"
                      checked={engine === item.id}
                      disabled={!ready}
                      onChange={() => chooseEngine(item.id)}
                    />
                    <span className="min-w-0">
                      <span className="block font-medium">{t(item.label)}</span>
                      <span className="block text-muted-foreground">{opt?.line ?? ""}</span>
                      {!ready && opt ? (
                        <span className="mt-1 block text-xs text-warning">
                          {opt.reason || t("engineHint")}{" "}
                          {opt.settings ? <Link href={opt.settings} className="text-accent underline-offset-4 hover:underline">{t("fixSettings")}</Link> : null}
                        </span>
                      ) : null}
                    </span>
                  </label>
                );
              })}
            </div>
          ) : null}
        </fieldset>

        <div className="grid gap-6 md:grid-cols-2">
          <SegmentedControl
            label={t("count")}
            value={count}
            onValueChange={chooseCount}
            options={countOptions.map((c) => ({ value: c, label: c }))}
            name="batch-count"
          />
          <SegmentedControl
            label={t("length")}
            value={seconds}
            onValueChange={setSeconds}
            options={LENGTHS.map((s) => ({ value: String(s), label: String(s) }))}
            name="batch-seconds"
          />
          {engine !== "local" ? (
            <SegmentedControl
              label={t("ratio")}
              value={ratio}
              onValueChange={setRatio}
              options={RATIOS.map((r) => ({ value: r, label: r }))}
              name="batch-ratio"
            />
          ) : null}
          {engine === "creative" ? (
            <Field id="batch-style" label={t("style")} hint={t("stylePlaceholder")}>
              {(p) => (
                <Input id={p.id} aria-describedby={p.describedBy} value={style} onChange={(e) => setStyle(e.target.value)} maxLength={200} />
              )}
            </Field>
          ) : null}
        </div>

        {VOICE_ENGINES.includes(engine) ? (
          <div className="flex flex-col gap-2">
            <VoicePicker
              id="batch-voice"
              label={t("voiceLabel")}
              value={voice}
              onChange={(voiceId) => setVoice(voiceId)}
              placeholder={t("voiceAuto")}
            />
            <div>
              <Button variant="ghost" size="sm" disabled={voice === null} onClick={() => setVoice(null)}>{t("voiceAuto")}</Button>
            </div>
            <p className="text-xs text-muted-foreground">{t("voiceHint")}</p>
          </div>
        ) : null}

        {isBatch ? (
          <section className="flex flex-col gap-4 border-t border-border pt-6" aria-labelledby="batch-ideas-title">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 id="batch-ideas-title" className="text-sm font-medium">{t("ideasLabel")}</h2>
                <p className="mt-1 text-xs text-muted-foreground">{t("ideasHint")}</p>
              </div>
              <Button variant="secondary" size="sm" loading={writeAngles.isPending}
                disabled={!trimmed || writeAngles.isPending || !engineReady || (paidWriter && !consent)} onClick={() => writeIdeas()}>
                {writeAngles.isPending ? t("writingIdeas") : t("writeIdeas")}
              </Button>
            </div>
            {note ? <InlineAlert tone={note.tone}>{note.text}</InlineAlert> : null}
            <ol className="flex flex-col gap-3">
              {rows.map((row, index) => (
                <li key={index} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-2 gap-y-2 sm:grid-cols-[2rem_minmax(0,1fr)_auto]">
                  <span className="pt-2.5 font-mono text-xs tabular-nums text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
                  <div className="min-w-0">
                    <Input
                      aria-label={t("ideaRow", { n: index + 1 })}
                      invalid={sameAs.has(index) || !row.trim()}
                      value={row}
                      maxLength={300}
                      onChange={(e) => setRows((prev) => prev.map((r, i) => (i === index ? e.target.value : r)))}
                    />
                    {sameAs.has(index) ? (
                      <p className="mt-1 text-xs text-warning">{t("ideaSame", { n: (sameAs.get(index) ?? 0) + 1 })}</p>
                    ) : null}
                  </div>
                  <div className="col-start-2 flex items-center gap-1 sm:col-start-auto">
                    <Button variant="ghost" size="sm" disabled={!trimmed || writeAngles.isPending || !engineReady}
                      onClick={() => writeIdeas(index)}>
                      {t("ideaRegenerate")}
                    </Button>
                    <Button variant="ghost" size="sm" disabled={rows.length <= 1}
                      onClick={() => setRows((prev) => prev.filter((_, i) => i !== index))}>
                      {t("ideaRemove")}
                    </Button>
                  </div>
                </li>
              ))}
            </ol>
            <div>
              <Button variant="ghost" size="sm" className="-ml-3" disabled={rows.length >= MAX_VIDEOS}
                onClick={() => setRows((prev) => [...prev, trimmed])}>
                {t("ideaAdd")}
              </Button>
            </div>
          </section>
        ) : null}
        <label className="flex items-start gap-3 border-t border-border pt-6 text-sm">
          <input type="checkbox" className="mt-1" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          <span>
            <span className="block font-medium">{t("auto")}</span>
            <span className="block text-muted-foreground">{t("autoHint")}</span>
          </span>
        </label>
        {earlier}
      </form>
    </CreateFrame>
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
