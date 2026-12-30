"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/select";
import { InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import type { Params } from "../state";
import { useLoomChoice, useLoomOptions, useLoomQuote, useLoomRuns, useLoomStart, type LoomQuote, type LoomRun } from "./api";
import { messages } from "./messages";

const STAGE_KEY: Record<string, "stageQueued" | "stageRunning" | "stageDone" | "stageFailed" | "stageInterrupted" | "stageCancelled"> = {
  queued: "stageQueued",
  running: "stageRunning",
  done: "stageDone",
  failed: "stageFailed",
  interrupted: "stageInterrupted",
  cancelled: "stageCancelled",
};

const SETTINGS_HREF = "/settings/materials?provider=loomloom";

type Props = {
  form: Params;
  narrationSeconds?: number;
  idPrefix: string;
};

/** LoomLoom video source: pick a model and scene count, see the price, confirm, then follow the run and choose clips. */
export function LoomLoomPanel({ form, idPrefix, narrationSeconds }: Props) {
  const t = useT(messages);
  const options = useLoomOptions();
  const runs = useLoomRuns();
  const quote = useLoomQuote();
  const start = useLoomStart();

  const [model, setModel] = useState("");
  const [scenes, setScenes] = useState("1");
  const [quoted, setQuoted] = useState<{ key: string; data: LoomQuote } | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [joined, setJoined] = useState(false);
  const [started, setStarted] = useState<LoomRun | null>(null);

  const aspect = String(form.video_aspect ?? "9:16") === "16:9" ? "16:9" : "9:16";
  const subject = String(form.video_subject ?? "").trim() || String(form.video_script ?? "").trim().slice(0, 120);
  const terms = Array.isArray(form.video_terms)
    ? (form.video_terms as string[])
    : String(form.video_terms ?? "").split(/[,，\n]/).map((s) => s.trim()).filter(Boolean);
  const clipSeconds = Number(form.video_clip_duration) || 5;

  const data = options.data;
  // The model is the person's pick, or the default of the live list until they pick one.
  const activeModel = model || (data?.state === "ready" ? data.default_model : "");

  const inputKey = JSON.stringify([activeModel, scenes, aspect, subject, terms, clipSeconds, narrationSeconds]);
  const quoteIsCurrent = quoted !== null && quoted.key === inputKey;
  const current = quoteIsCurrent ? quoted.data : null;
  const coverage = current?.coverage;
  const sceneCount = Number(scenes);

  const requestQuote = () => {
    setConfirmed(false);
    setJoined(false);
    quote.mutate(
      { subject, terms, scenes: sceneCount, model: activeModel, aspect, clip_seconds: clipSeconds, narration_seconds: narrationSeconds },
      { onSuccess: (res) => setQuoted({ key: inputKey, data: res }) },
    );
  };

  const begin = () => {
    if (!current || !confirmed) return;
    start.mutate(
      { quote_token: current.quote_token, signature: current.consent.signature, confirm: true },
      { onSuccess: (res) => { setJoined(res.joined); setStarted(res.run); setConfirmed(false); setQuoted(null); } },
    );
  };

  // The run just started is shown at once; the list then takes over (it survives a reload).
  const latest: LoomRun | undefined = started ? runs.data?.items.find((item) => item.id === started.id) ?? started : runs.data?.items[0];
  const pending = quote.isPending || start.isPending;

  if (options.isPending) return <Skeleton className="h-40" />;
  if (options.error || !data) {
    return (
      <InlineAlert tone="warning" title={t("loadErrorTitle")}>
        <Button variant="secondary" size="sm" onClick={() => void options.refetch()}>{t("retry")}</Button>
      </InlineAlert>
    );
  }
  if (data.state === "no_key") {
    return (
      <InlineAlert tone="warning" title={t("noKeyTitle")}>
        {t("noKeyHint")}{" "}
        <Link className="text-accent underline underline-offset-4" href={SETTINGS_HREF}>{t("openSettings")}</Link>
      </InlineAlert>
    );
  }
  if (data.state === "error" || !data.models?.length) {
    return (
      <InlineAlert tone="warning" title={t("loadErrorTitle")}>
        {data.hint}{" "}
        <Button variant="secondary" size="sm" onClick={() => void options.refetch()}>{t("retry")}</Button>
      </InlineAlert>
    );
  }

  const price = (raw: string) => raw.replaceAll("/秒", t("perSecond")).replaceAll("/条", t("perClip"))
    .replaceAll("秒", t("secondsUnit")).replaceAll("（", " (").replaceAll("）", ")").replaceAll("；", " · ");
  const detail = data.models.find((item) => item.id === activeModel)?.price_detail;
  const modelOptions = (data.models ?? []).map((m) => ({
    value: m.id,
    label: m.price_short ? `${m.name} · ${price(m.price_short)}` : m.name,
  }));
  const sceneOptions = Array.from({ length: data.max_scenes ?? 5 }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }));

  return (
    <section aria-labelledby={`${idPrefix}-loom-title`} className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h3 id={`${idPrefix}-loom-title`} className="text-sm font-medium text-foreground">{t("title")}</h3>
        <p className="text-sm text-muted-foreground">{t("intro")}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,12rem)] sm:items-start">
        <div className="flex flex-col gap-2 text-sm">
          <span className="font-medium text-secondary-foreground">{t("model")}</span>
          <Select
            aria-label={t("model")}
            id={`${idPrefix}-loom-model`}
            value={activeModel}
            groups={[{ label: t("model"), options: modelOptions }]}
            onValueChange={(v) => setModel(v)}
            disabled={pending}
          />
          {detail ? <p className="text-xs text-muted-foreground">{t("referencePrice")} {price(detail)}</p> : null}
        </div>
        <div className="flex flex-col gap-2 text-sm">
          <span className="font-medium text-secondary-foreground">{t("scenes")}</span>
          <Select
            aria-label={t("scenes")}
            id={`${idPrefix}-loom-scenes`}
            value={scenes}
            groups={[{ label: t("scenes"), options: sceneOptions.map((o) => ({ ...o, label: t("sceneCount", { count: o.value }) })) }]}
            onValueChange={(v) => setScenes(v)}
            disabled={pending}
          />
        </div>
      </div>

      {activeModel && !(data.models ?? []).some((m) => m.id === activeModel) ? <InlineAlert tone="warning">{t("changed")}</InlineAlert> : null}

      <div className="flex flex-col gap-3 border-t border-border pt-4">
        {current ? (
          <p className="text-sm text-foreground" aria-live="polite">
            {current.estimated
              ? t("quoteReady", { amount: current.amount_text, count: current.task_count })
              : t("quoteEstimateUnknown")}
          </p>
        ) : quoted && !quoteIsCurrent ? (
          <p className="text-sm text-muted-foreground" aria-live="polite">{t("changed")}</p>
        ) : null}
        {coverage ? (
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {t("coverage", { seconds: Number(coverage.narration_seconds), needed: Number(coverage.needed), covered: Number(coverage.covered_seconds) })}
            {Number(coverage.shortfall_seconds) > 0 ? " " + t("coverageShort", { seconds: Number(coverage.shortfall_seconds) }) : null}
          </p>
        ) : null}
        {quote.error ? <InlineAlert tone="danger">{asApiError(quote.error).message || t("failedGeneric")}</InlineAlert> : null}

        <div className="flex flex-wrap items-center gap-3">
          <Button variant="secondary" onClick={requestQuote} loading={quote.isPending} disabled={pending || !activeModel || !subject}>
            {quote.isPending ? t("quoting") : t("getQuote")}
          </Button>
          {current ? (
            <Button onClick={begin} loading={start.isPending} disabled={pending || !confirmed}>
              {start.isPending ? t("starting") : t("start")}
            </Button>
          ) : null}
        </div>
        {current ? (
          <label htmlFor={`${idPrefix}-loom-confirm`} className="flex items-start gap-3 text-sm text-foreground">
            <Checkbox
              id={`${idPrefix}-loom-confirm`}
              checked={confirmed}
              onCheckedChange={(v) => setConfirmed(v === true)}
            />
            <span>{t("confirmCharge")}</span>
          </label>
        ) : null}
        {joined ? <p className="text-sm text-muted-foreground">{t("joined")}</p> : null}
        {start.error ? <InlineAlert tone="danger">{asApiError(start.error).message || t("failedGeneric")}</InlineAlert> : null}
      </div>

      {latest ? (
        <div className="flex flex-col gap-2 border-t border-border pt-4 text-sm">
          <span className="font-medium text-secondary-foreground">{t("recentTitle")}</span>
          <p className="text-foreground">{latest.title} · {latest.stage || t(STAGE_KEY[latest.state] ?? "stageFailed")}</p>
          {latest.message ? <InlineAlert tone="warning">{latest.message} {latest.hint}</InlineAlert> : null}
          {latest.state === "done" && (latest.candidates ?? []).length > 0 ? <LoomClips key={latest.id} run={latest} idPrefix={idPrefix} /> : null}
        </div>
      ) : null}
    </section>
  );
}

/** The clips of a finished run: each is a player (no download until played) with a choice per scene. */
function LoomClips({ run, idPrefix }: { run: LoomRun; idPrefix: string }) {
  const t = useT(messages);
  const choice = useLoomChoice(run.id);
  const [chosen, setChosen] = useState<number[]>(run.chosen ?? []);
  const toggle = (index: number) => {
    const next = chosen.includes(index) ? chosen.filter((i) => i !== index) : [...chosen, index].sort((a, b) => a - b);
    choice.mutate(next, { onSuccess: (out) => setChosen(out.chosen ?? []) });
  };
  return (
    <div className="flex flex-col gap-3">
      <span className="font-medium text-secondary-foreground">{t("candidates")}</span>
      {chosen.length > 0 ? <p className="text-sm text-muted-foreground">{t("chosenCount", { count: chosen.length })}</p> : null}
      <ul className="grid gap-3 sm:grid-cols-2">
        {(run.candidates ?? []).map((clip) => {
          const picked = chosen.includes(clip.index);
          return (
            <li key={clip.index} className="flex flex-col gap-2">
              <video
                src={clip.url}
                controls
                preload="none"
                aria-label={t("sceneOf", { index: clip.index })}
                className="max-h-56 w-full rounded-md border border-border bg-elevated"
              />
              <div className="flex items-center justify-between gap-2 text-sm">
                <span id={`${idPrefix}-clip-${clip.index}`} className="min-w-0 truncate text-muted-foreground">{t("sceneOf", { index: clip.index })}</span>
                <Button
                  variant={picked ? "secondary" : "ghost"}
                  size="sm"
                  aria-pressed={picked}
                  aria-labelledby={`${idPrefix}-clip-${clip.index}`}
                  onClick={() => toggle(clip.index)}
                  disabled={choice.isPending}
                >
                  {picked ? t("chosen") : t("choose")}
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      {choice.error ? <InlineAlert tone="danger">{asApiError(choice.error).message || t("failedGeneric")}</InlineAlert> : null}
    </div>
  );
}
