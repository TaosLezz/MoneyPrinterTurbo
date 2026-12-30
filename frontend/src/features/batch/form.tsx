"use client";
import { mutationErrorText } from "@/features/mutation-error";
import { ArrowUpRight, Plus, RefreshCw, X } from "lucide-react";
import Link from "next/link";
import { useRef, useState, type ReactNode } from "react";

import { Button, buttonVariants, Checkbox, EmptyState, ErrorState, Field, Input, InlineAlert, SegmentedControl, Skeleton } from "@/components/ui";
import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useWriters } from "@/features/creative/api";
import { displayName } from "@/features/voices/names";
import { VoicePicker } from "@/features/voices/voice-picker";
import { messages, STATE_KEY } from "./messages";
import { checkIdea, IdeaInput } from "./idea";
import type { BatchPrefill } from "./prefill";
import {
  type BatchSummary, type StyleOption, useBatches, useCreateBatch, usePlanVoice, useStyleOptions, useWriteAngles,
} from "./api";

const LENGTHS = [15, 30, 45, 60, 90] as const;
const RATIOS = ["9:16", "16:9", "1:1"];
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
  const [chosen, setEngine] = useState<EngineId>(initialEngine);
  // The engine the person picked stays; a handed-over or default engine that cannot run gives way to the first that can.
  const [engineTouched, setEngineTouched] = useState(false);
  const [topic, setTopic] = useState(initialTopic);
  const [count, setCount] = useState<string>(String(initialCount));
  const [requestedSeconds, setSeconds] = useState<string>(String(prefill?.seconds ?? 30));
  const [requestedRatio, setRatio] = useState<string>(prefill?.ratio ?? "9:16");
  const [style, setStyle] = useState(prefill?.style ?? "");
  const [voice, setVoice] = useState<{ id: string; name: string } | null>(null);
  const [auto, setAuto] = useState(false);
  const [approval, setApproval] = useState<string | null>(null);
  const [rows, setRows] = useState<string[]>(() =>
    resizeRows([], initialCount, initialTopic));
  const [rowsTopic, setRowsTopic] = useState(initialTopic.trim());
  const countOptions = Array.from(new Set([...COUNTS, String(initialCount)])).sort((a, b) => Number(a) - Number(b));
  const [note, setNote] = useState<{ tone: "info" | "danger"; text: string } | null>(null);
  const [needsConsent, setNeedsConsent] = useState(false);
  // A corrected request needs a new key. Retries of the same body reuse the reservation.
  const submissions = useRef(new Map<string, string>());

  const trimmed = topic.trim();
  const countNumber = Number(count);
  const option = (id: EngineId): StyleOption | undefined =>
    options.data?.find((o) => o.style === ENGINES.find((e) => e.id === id)?.style);
  // Until the person picks an engine, the first engine that can run is shown (the home page's engine counts as a pick).
  const readyFirst = ENGINES.find((e) => option(e.id)?.state === "ready")?.id;
  const engine: EngineId = !engineTouched && option(chosen)?.state !== "ready" && readyFirst ? readyFirst : chosen;
  const isBatch = engine !== "creative";
  const current = option(engine);
  const ratios = current?.ratios ?? (engine === "local" ? ["9:16"] : engine === "sitcom" ? ["16:9"] : RATIOS);
  const ratio = ratios.includes(requestedRatio) ? requestedRatio : ratios[0];
  const writerOnly = engine === "classic" || engine === "sitcom";
  const maxSeconds = current?.seconds?.max ?? (engine === "local" ? 60 : 90);
  const seconds = String(Math.max(15, Math.min(maxSeconds, Math.round(Number(requestedSeconds) / 5) * 5)));
  const lengths = Array.from(new Set([...LENGTHS, Number(seconds)])).filter((s) => s <= maxSeconds).sort((a, b) => a - b);
  const engineReady = current?.state === "ready";
  // The engine's own limit: the creative engine makes up to 50 films, the batch engines 10.
  const maxCount = current?.max_count ?? (engine === "creative" ? 50 : 10);
  const countValid = Number.isInteger(countNumber) && countNumber >= 1 && countNumber <= maxCount;
  const writers = useWriters();
  const paidWriter = Boolean(current?.may_charge);
  const cost = { budget_usd: 0, prices: {} };
  const signature = JSON.stringify([engine, count, seconds, ratio, auto, style, trimmed, current, writers.data, cost]);
  const consent = approval === signature;
  // Discard stale approval even if the user later switches back to the same selection.
  if (approval !== null && !consent) setApproval(null);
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
    setEngineTouched(true);
    setEngine(id);
    if (id !== "creative" && countNumber > MAX_VIDEOS) {
      setCount(String(MAX_VIDEOS));
      setRows((prev) => resizeRows(prev, MAX_VIDEOS, trimmed));
    }
  };
  const chooseCount = (value: string) => {
    setCount(value);
    const n = Number(value);
    if (Number.isInteger(n) && n >= 1 && n <= MAX_VIDEOS) setRows((prev) => resizeRows(prev, n, trimmed));
  };

  // Equal angles are marked: the second and later copies name the first video they repeat.
  const firstSeen = new Map<string, number>();
  const sameAs = new Map<number, number>();
  rows.forEach((row, index) => {
    const key = normalise(row);
    if (!key) return;
    const seen = firstSeen.get(key);
    if (seen === undefined) firstSeen.set(key, index + 1);
    else sameAs.set(index, seen);
  });
  const invalidRow = isBatch ? rows.findIndex((row, i) => checkIdea(engine, row).invalid || sameAs.has(i)) : -1;
  const ideasOk = invalidRow === -1;

  const missing: MissingItem[] = [];
  if (current && !engineReady) missing.push({ id: "engine", text: current.reason || t("engineHint"), href: current.settings ?? undefined });
  if (engine === "local" && voice === null && voiceProblem) missing.push({ id: "voice", text: voiceProblem, href: "/settings/tts" });
  if (paidWriter && !consent) missing.push({ id: "consent", text: t(isBatch ? "consentWriter" : "consent") });

  if (current && engineReady && !countValid) missing.push({ id: "count", text: t("countRange", { n: maxCount }) });
  const canSubmit = Boolean(trimmed) && engineReady && countValid && ideasOk && !create.isPending && (!paidWriter || consent);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    const body = {
      engine,
      topic: trimmed,
      options: { count: isBatch ? rows.length : countNumber, seconds: Number(seconds), aspect_ratio: ratio as "9:16", style: style.trim() },
      auto,
      consent,
      ...cost,
      voice: VOICE_ENGINES.includes(engine) ? voice?.id ?? "" : "",
      ideas: isBatch ? rows.map((row) => checkIdea(engine, row).text) : [],
      write_ideas: false,
    };
    const fingerprint = JSON.stringify(body);
    const key = submissions.current.get(fingerprint) ?? crypto.randomUUID();
    submissions.current.set(fingerprint, key);
    create.mutate(
      { ...body, idempotency_key: key },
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
    setApproval(null);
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
            setNote({ tone: "danger", text: mutationErrorText(error) });
          }
        },
      },
    );
  };

  const made: ReactNode[] = [
    `${t("engineLabel")}: ${t(ENGINES.find((e) => e.id === engine)?.label ?? "engineCreative")}`,
    writerOnly ? t("madeFrame", { n: rows.length, ratio }) : t("madeLine", { n: isBatch ? rows.length : countNumber, s: seconds, ratio }),
  ];
  if (VOICE_ENGINES.includes(engine)) {
    made.push(`${t("voiceLabel")}: ${voice?.name ?? (voiceName ? `${t("voiceAuto")} · ${voiceName}` : t("voiceAuto"))}`);
  }

  const lengthLabel = t(writerOnly ? "writerLength" : "length");
  const lengthControl = (
    <div className="flex flex-col gap-2 self-start">
      <span className="text-sm font-medium">{lengthLabel}</span>
      <SegmentedControl
        label={lengthLabel}
        value={seconds}
        onValueChange={setSeconds}
        options={lengths.map((s) => ({ value: String(s), label: String(s) }))}
        name="batch-seconds"
      />
    </div>
  );

  const startLabel = isBatch
    ? t(auto ? "createBatchAuto" : "createBatch")
    : t(auto ? "submitAuto" : "submitReview");
  const action = trimmed && engineReady && countValid && !ideasOk ? (
    // The one thing left to do: the button goes to that line instead of standing there disabled.
    <Button variant="primary" onClick={() => document.getElementById(`batch-idea-${invalidRow + 1}`)?.focus()}>
      {t("fixIdea", { n: invalidRow + 1 })}
    </Button>
  ) : (
    <Button type="submit" form={FORM_ID} variant="primary" disabled={!canSubmit} loading={create.isPending}>
      {create.isPending ? t("writing") : startLabel}
    </Button>
  );
  // The tick stands above the button before the first call: the options say whether the writer may bill.
  const consentNode = engine === "creative" || paidWriter || needsConsent ? (
    <div className="flex items-start gap-3">
      <Checkbox id="batch-consent" className="mt-0.5" checked={consent} onCheckedChange={(value) => setApproval(value === true ? signature : null)} />
      <label htmlFor="batch-consent">{isBatch ? t("consentWriter") : t("consent")}</label>
    </div>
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
                  <label key={item.id} className={`relative flex items-start gap-3 p-3 text-sm ${engine === item.id ? "bg-surface" : ""} ${ready ? "" : "text-muted-foreground"}`}>
                    {/* The whole 40 px row is the target; the native radio is hidden and a drawn dot shows the choice. */}
                    <input
                      type="radio"
                      name="batch-engine"
                      className="peer absolute left-0 top-0 size-10 cursor-pointer opacity-0"
                      checked={engine === item.id}
                      disabled={!ready}
                      onChange={() => chooseEngine(item.id)}
                    />
                    <span aria-hidden="true" className="mt-2.5 flex size-4 shrink-0 items-center justify-center rounded-full border border-input-border peer-checked:border-accent peer-focus-visible:ring-2 peer-focus-visible:ring-accent peer-disabled:opacity-50">
                      {engine === item.id ? <span className="size-2 rounded-full bg-accent" /> : null}
                    </span>
                    <span className="min-w-0">
                      <span className="block font-medium">{t(item.label)}</span>
                      <span className="block text-muted-foreground">{opt?.line ?? ""}</span>
                      {!ready && opt ? (
                        <span className="mt-1 block text-xs text-warning">
                          {opt.reason || t("engineHint")}{" "}
                          {opt.settings ? <Link href={opt.settings} className="inline-flex min-h-10 items-center text-accent underline-offset-4 hover:underline">{t("fixSettings")}</Link> : null}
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
          <div className="flex flex-col gap-2 self-start">
            <span className="text-sm font-medium">{t("count")}</span>
            <div className="flex flex-wrap items-center gap-3">
              <SegmentedControl
                label={t("count")}
                value={count}
                onValueChange={chooseCount}
                options={countOptions.filter((c) => Number(c) <= maxCount).map((c) => ({ value: c, label: c }))}
                name="batch-count"
              />
              <Input
                type="number"
                min={1}
                max={maxCount}
                step={1}
                inputMode="numeric"
                aria-label={t("countTyped")}
                title={t("countTyped")}
                className="w-24"
                value={count}
                aria-invalid={!countValid || undefined}
                onChange={(e) => chooseCount(e.target.value)}
              />
            </div>
            <span className="text-xs text-muted-foreground">{t("countMax", { n: maxCount })}</span>
          </div>
          {!writerOnly && lengthControl}
          <div className="flex flex-col gap-2 self-start">
            <span className="text-sm font-medium">{t("ratio")}</span>
            {ratios.length === 1 ? <span className="font-mono text-sm">{ratio}</span> : (
              <SegmentedControl
                label={t("ratio")}
                value={ratio}
                onValueChange={setRatio}
                options={ratios.map((r) => ({ value: r, label: r }))}
                name="batch-ratio"
              />
            )}
          </div>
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
            <div className="flex items-center justify-between">
              <label htmlFor="batch-voice" className="text-sm font-medium">{t("voiceLabel")}</label>
              {voice ? (
                <Button variant="ghost" size="sm" onClick={() => setVoice(null)}>{t("voiceReset")}</Button>
              ) : null}
            </div>
            <VoicePicker
              id="batch-voice"
              label={`${t("voiceLabel")}: ${voice?.name ?? t("voiceAuto")}`}
              value={voice?.id ?? null}
              onChange={(id, item) => setVoice({ id, name: displayName(item) })}
              placeholder={t("voiceAuto")}
            />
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
                disabled={!trimmed || !countValid || writeAngles.isPending || !engineReady || (paidWriter && !consent)} onClick={() => writeIdeas()}>
                {writeAngles.isPending ? t("writingIdeas") : t("writeIdeas")}
              </Button>
            </div>
            {writerOnly && lengthControl}
            {note ? <InlineAlert tone={note.tone}>{note.text}</InlineAlert> : null}
            <ol className="flex flex-col gap-3">
              {rows.map((row, index) => (
                <li key={index} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-2 gap-y-2 sm:grid-cols-[2rem_minmax(0,1fr)_auto]">
                  <span className="pt-2.5 font-mono text-xs tabular-nums text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
                  <IdeaInput
                    id={`batch-idea-${index + 1}`}
                    engine={engine}
                    aria-label={t("ideaRow", { n: index + 1 })}
                    duplicate={sameAs.get(index)}
                    // Empty lines are filled from the topic, so they are only a mistake once there is one.
                    optional={!trimmed}
                    value={row}
                    onChange={(e) => setRows((prev) => prev.map((r, i) => (i === index ? e.target.value : r)))}
                  />
                  <div className="col-start-2 flex items-center gap-1 sm:col-start-auto">
                    <Button variant="ghost" size="sm" icon={<RefreshCw aria-hidden />} disabled={!trimmed || writeAngles.isPending || !engineReady}
                      onClick={() => writeIdeas(index)}>
                      {t("ideaRegenerate")}
                    </Button>
                    <Button variant="ghost" size="sm" icon={<X aria-hidden />} disabled={rows.length <= 1}
                      onClick={() => {
                        setCount(String(rows.length - 1));
                        setRows((prev) => prev.filter((_, i) => i !== index));
                      }}>
                      {t("ideaRemove")}
                    </Button>
                  </div>
                </li>
              ))}
            </ol>
            <div>
              <Button variant="ghost" size="sm" icon={<Plus aria-hidden />} className="-ml-3" disabled={rows.length >= MAX_VIDEOS}
                onClick={() => chooseCount(String(rows.length + 1))}>
                {t("ideaAdd")}
              </Button>
            </div>
          </section>
        ) : null}
        <div className="flex items-start gap-3 border-t border-border pt-6 text-sm">
          <Checkbox id="batch-auto" className="mt-0.5" checked={auto} onCheckedChange={(value) => setAuto(value === true)} />
          <label htmlFor="batch-auto" className="block">
            <span className="block font-medium">{t("auto")}</span>
            <span className="block text-muted-foreground">{t("autoHint")}</span>
          </label>
        </div>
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
    <>
      <ol className="divide-y divide-border border-y border-border" aria-label={t("earlier")}>
        {list.data.slice(0, 5).map((row: BatchSummary) => (
          <li key={row.id} className="flex items-center gap-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{row.topic}</p>
              <p className="text-sm text-muted-foreground">
                <time dateTime={row.created_at}>{row.created_at.slice(0, 10).split("-").reverse().join("/")}</time> · {row.done} / {row.total} · {t(STATE_KEY[row.state] ?? "stateReady")}
              </p>
            </div>
            <Link href={`/create/batch?id=${row.id}`} className={buttonVariants({ variant: "ghost", size: "sm" })}>
              {t("open")} <ArrowUpRight aria-hidden />
            </Link>
          </li>
        ))}
      </ol>
      <Link href="/history" className="inline-flex min-h-10 items-center self-start text-sm hover:underline">{t("history")}</Link>
    </>
  );
}
