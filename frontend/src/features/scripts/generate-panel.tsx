"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Loader2 } from "lucide-react";

import { Button, Disclosure, Field, InlineAlert, Input, NumberField, Panel, PanelHeader, Select, Switch, Textarea } from "@/components/ui";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import {
  useCancelGenerate,
  useGenerate,
  useGenerateStatus,
  useLoomForget,
  useLoomQuote,
  useLoomResume,
  useLoomRun,
  useLoomStatus,
  type GenerateRun,
  type LoomQuoteOut,
  type ScriptOptions,
} from "./api";
import { messages } from "./messages";

const REWRITE_LIMIT = 2000;
const LANGUAGES = ["", "vi-VN", "en-US", "zh-CN", "de-DE", "fr-FR", "es-ES", "ja-JP", "ko-KR", "ru-RU", "id-ID", "th-TH", "tr-TR"];

export function GeneratePanel({
  subject,
  scriptText,
  options,
  onUseText,
}: {
  subject: string;
  scriptText: string;
  options: ScriptOptions | undefined;
  onUseText: (text: string) => void;
}) {
  return (
    <div className="flex flex-col gap-6">
      <LocalWriter subject={subject} scriptText={scriptText} options={options} onUseText={onUseText} />
      <LoomLoomBatch subject={subject} options={options} onUseText={onUseText} />
    </div>
  );
}

function LocalWriter({ subject, scriptText, options, onUseText }: { subject: string; scriptText: string; options: ScriptOptions | undefined; onUseText: (text: string) => void }) {
  const t = useT(messages);
  const [topic, setTopic] = useState(subject);
  const [paragraphs, setParagraphs] = useState(1);
  const [language, setLanguage] = useState("");
  const [stylePrompt, setStylePrompt] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [matchKeywords, setMatchKeywords] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [started, setStarted] = useState<GenerateRun | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [rewriting, setRewriting] = useState(false);
  const generate = useGenerate();
  const status = useGenerateStatus(jobId);
  const cancel = useCancelGenerate();
  const current: GenerateRun | null = status.data ?? started;
  const busy = current?.state === "queued" || current?.state === "running" || generate.isPending;

  const writerReady = options?.writer.ready ?? false;
  const rewriteText = `Viết lại kịch bản sau, giữ ý chính và số đoạn:\n${scriptText}`;
  const rewriteTooLong = rewriting && rewriteText.length > REWRITE_LIMIT;

  const run = async (asRewrite: boolean) => {
    setProblem(null);
    setRewriting(asRewrite);
    try {
      const body = {
        idempotency_key: `gen-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
        subject: topic.trim() || subject.trim() || "Video",
        language,
        paragraphs,
        style_prompt: asRewrite ? rewriteText : stylePrompt,
        system_prompt: systemPrompt,
        match_keywords_to_script: matchKeywords,
      };
      const next = await generate.mutateAsync(body);
      setStarted(next);
      setJobId(next.job_id);
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const stop = async () => {
    if (!jobId) return;
    try {
      const next = await cancel.mutateAsync(jobId);
      setStarted(next);
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const result = current?.state === "done" ? current.result : null;
  const failure = current && (current.state === "failed" || current.state === "cancelled") ? current.problem : null;

  return (
    <Panel className="flex flex-col gap-4">
      <PanelHeader title={t("generateTitle")} description={t("generateHint")} />
      {!writerReady && options ? (
        <InlineAlert tone="warning" title={t("notReady")}>
          {options.writer.reason}
          {options.writer.hint ? <span className="block">{options.writer.hint}</span> : null}
          <Link className="mt-1 inline-block text-accent underline underline-offset-4" href="/settings">{t("openSettings")}</Link>
        </InlineAlert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="gen-subject" label={t("subject")}>
          {({ id }) => <Input id={id} value={topic} onChange={(event) => setTopic(event.target.value)} maxLength={500} disabled={busy} />}
        </Field>
        <Field id="gen-language" label={t("language")}>
          {({ id }) => (
            <Select id={id} value={language} onValueChange={setLanguage} disabled={busy}
              options={LANGUAGES.map((code) => ({ value: code, label: code === "" ? t("autoLanguage") : code }))} />
          )}
        </Field>
        <Field id="gen-paragraphs" label={t("paragraphs")}>
          {({ id }) => (
            <NumberField id={id} value={paragraphs} onValueChange={(value) => setParagraphs(value ?? 1)} min={options?.paragraphs.min ?? 1} max={options?.paragraphs.max ?? 10} disabled={busy} />
          )}
        </Field>
        <div className="flex items-center justify-between gap-3 self-end">
          <span className="text-sm text-secondary-foreground">{t("matchKeywords")}</span>
          <Switch checked={matchKeywords} onCheckedChange={setMatchKeywords} disabled={busy} aria-label={t("matchKeywords")} />
        </div>
      </div>
      <Field id="gen-style" label={t("stylePrompt")}>
        {({ id }) => (
          <Textarea id={id} value={stylePrompt} onChange={(event) => setStylePrompt(event.target.value)} rows={2}
            maxLength={options?.prompt_limit ?? 2000} disabled={busy} />
        )}
      </Field>
      <Disclosure title={t("systemPrompt")}>
        <div className="flex flex-col gap-2">
          <Textarea aria-label={t("systemPrompt")} value={systemPrompt} onChange={(event) => setSystemPrompt(event.target.value)} rows={6}
            maxLength={options?.system_prompt_limit ?? 8000} disabled={busy} placeholder={options?.default_system_prompt} />
          <div>
            <Button variant="ghost" size="sm" onClick={() => setSystemPrompt("")} disabled={busy}>{t("systemPromptReset")}</Button>
          </div>
        </div>
      </Disclosure>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" disabled={!writerReady || busy || topic.trim() === ""} loading={generate.isPending} onClick={() => void run(false)}>
          {t("writeButton")}
        </Button>
        {scriptText.trim() !== "" ? (
          <Button variant="secondary" disabled={!writerReady || busy || rewriteTooLong} onClick={() => void run(true)}>
            {t("rewrite")}
          </Button>
        ) : null}
        {busy ? (
          <>
            <span className="flex items-center gap-2 text-sm text-secondary-foreground" aria-live="polite">
              <Loader2 aria-hidden className="size-4 animate-spin" /> {t("writing")}
            </span>
            <Button variant="ghost" size="sm" onClick={() => void stop()} loading={cancel.isPending}>{t("cancelWrite")}</Button>
          </>
        ) : null}
      </div>
      {rewriteTooLong ? <p className="text-sm text-danger">Kịch bản quá dài để viết lại bằng AI. Hãy rút gọn bớt.</p> : null}
      {problem ? (
        <InlineAlert tone="danger" title={t("writeFailed")}>
          {problem.message}
          {problem.hint ? <span className="block text-muted-foreground">{problem.hint}</span> : null}
        </InlineAlert>
      ) : null}
      {failure ? (
        <InlineAlert tone={current?.state === "cancelled" ? "info" : "danger"} title={current?.state === "cancelled" ? t("cancelled") : t("writeFailed")}>
          {failure.message}
          {failure.hint ? <span className="block text-muted-foreground">{failure.hint}</span> : null}
        </InlineAlert>
      ) : null}
      {result ? (
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4">
          <p className="whitespace-pre-line text-sm text-foreground">{result.script}</p>
          {result.keywords.length > 0 ? (
            <p className="text-xs text-muted-foreground">{t("keywords")}: {result.keywords.join(", ")}</p>
          ) : null}
          {result.warnings.map((warning) => (
            <p key={warning} className="text-xs text-warning">{warning}</p>
          ))}
          <div>
            <Button variant="primary" size="sm" onClick={() => onUseText(result.script)}>{t("useScript")}</Button>
          </div>
        </div>
      ) : null}
    </Panel>
  );
}

function LoomLoomBatch({ subject, options, onUseText }: { subject: string; options: ScriptOptions | undefined; onUseText: (text: string) => void }) {
  const t = useT(messages);
  const [topic, setTopic] = useState(subject);
  const [count, setCount] = useState(2);
  const [seconds, setSeconds] = useState(60);
  const [style, setStyle] = useState("");
  const [quote, setQuote] = useState<LoomQuoteOut | null>(null);
  const [quotedKey, setQuotedKey] = useState("");
  const [consent, setConsent] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const quoteMutation = useLoomQuote();
  const runMutation = useLoomRun();
  const status = useLoomStatus(runId);
  const resume = useLoomResume();
  const forget = useLoomForget();

  const inputKey = useMemo(() => JSON.stringify([topic, count, seconds, style]), [topic, count, seconds, style]);
  const stale = quote !== null && quotedKey !== inputKey;
  const backend = options?.backend === "loomloom";

  const getQuote = async () => {
    setProblem(null);
    setConsent(false);
    try {
      const next = await quoteMutation.mutateAsync({ subject: topic.trim(), candidate_count: count, duration_seconds: seconds, style, language: "" });
      setQuote(next);
      setQuotedKey(inputKey);
    } catch (error) {
      setQuote(null);
      setProblem(asApiError(error));
    }
  };

  const execute = async () => {
    if (!quote) return;
    setProblem(null);
    try {
      const next = await runMutation.mutateAsync(quote.quote_token);
      setRunId(next.run_id);
      setQuote(null);
      setConsent(false);
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const data = status.data;
  return (
    <Panel className="flex flex-col gap-4">
      <PanelHeader title={t("loomTitle")} description={t("loomHint")} />
      {backend ? <p className="text-xs text-muted-foreground">Nguồn viết đang chọn là LoomLoom.</p> : null}
      <div className="grid gap-3 sm:grid-cols-3">
        <Field id="loom-subject" label={t("subject")}>
          {({ id }) => <Input id={id} value={topic} onChange={(event) => setTopic(event.target.value)} disabled={runId !== null} />}
        </Field>
        <Field id="loom-count" label={t("candidates")}>
          {({ id }) => <NumberField id={id} value={count} onValueChange={(v) => setCount(v ?? 1)} min={1} max={10} disabled={runId !== null} />}
        </Field>
        <Field id="loom-seconds" label={t("duration")}>
          {({ id }) => <NumberField id={id} value={seconds} onValueChange={(v) => setSeconds(v ?? 10)} min={10} max={600} step={10} disabled={runId !== null} />}
        </Field>
      </div>
      <Field id="loom-style" label={t("stylePrompt")}>
        {({ id }) => <Textarea id={id} value={style} onChange={(event) => setStyle(event.target.value)} rows={2} disabled={runId !== null} />}
      </Field>
      <div>
        <Button variant="secondary" onClick={() => void getQuote()} loading={quoteMutation.isPending} disabled={runId !== null || topic.trim() === ""}>
          {t("quote")}
        </Button>
      </div>
      {problem ? (
        <InlineAlert tone="danger" title={problem.code === "loomloom_key_missing" ? t("loomKeyMissing") : problem.message}>
          {problem.code === "loomloom_key_missing" ? (
            <Link className="text-accent underline underline-offset-4" href="/settings">{t("openSettings")}</Link>
          ) : problem.hint}
        </InlineAlert>
      ) : null}
      {quote && !stale ? (
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4">
          <p className="text-sm text-foreground">{t("quoteSummary", { tasks: quote.task_count, amount: quote.amount_text })}</p>
          <label className="flex items-start gap-3 text-sm text-secondary-foreground">
            <input type="checkbox" className="mt-0.5 size-4 accent-[var(--accent)]" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
            <span>{t("loomConsent")}</span>
          </label>
          <div>
            <Button variant="primary" disabled={!consent} loading={runMutation.isPending} onClick={() => void execute()}>{t("loomRun")}</Button>
          </div>
        </div>
      ) : null}
      {stale ? <InlineAlert tone="warning">{t("quoteChanged")}</InlineAlert> : null}
      {runId && data ? (
        <div className="flex flex-col gap-3" aria-live="polite">
          {data.status === "running" ? (
            <p className="flex items-center gap-2 text-sm text-secondary-foreground">
              <Loader2 aria-hidden className="size-4 animate-spin" />
              {t("loomProgress", { done: data.completed_tasks ?? 0, total: data.total_tasks ?? 0 })}
              {data.retry_after ? <span className="text-muted-foreground">{t("loomWaiting", { seconds: Math.ceil(data.retry_after) })}</span> : null}
            </p>
          ) : null}
          {data.status === "paused" ? (
            <InlineAlert tone="warning" title={t("loomPaused")}>{data.error}</InlineAlert>
          ) : null}
          {data.status === "account_changed" ? <InlineAlert tone="warning">{t("loomAccount")}</InlineAlert> : null}
          {data.status === "failed" || data.status === "cancelled" ? (
            <InlineAlert tone="danger">{data.error || data.status}</InlineAlert>
          ) : null}
          {data.status === "completed" && data.candidates.length > 0 ? (
            <div className="flex flex-col gap-2">
              <span className="text-sm font-medium text-foreground">{t("loomCandidates")}</span>
              <ul className="flex flex-col gap-2">
                {data.candidates.map((candidate) => (
                  <li key={candidate.row_index} className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-3">
                    <p className="whitespace-pre-line text-sm text-secondary-foreground">{candidate.script}</p>
                    <p className="text-xs text-muted-foreground">{candidate.video_terms.join(", ")}</p>
                    <div>
                      <Button variant="secondary" size="sm" onClick={() => onUseText(candidate.script)}>{t("loomUse")}</Button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {(data.status === "paused" || data.status === "account_changed") ? (
              <Button variant="secondary" size="sm" loading={resume.isPending} onClick={() => resume.mutate(runId, { onSuccess: () => void status.refetch() })}>
                {t("loomResume")}
              </Button>
            ) : null}
            <Button
              variant="ghost"
              size="sm"
              loading={forget.isPending}
              onClick={() => forget.mutate(runId, { onSuccess: () => { setRunId(null); setQuote(null); } })}
              title={t("loomStopHint")}
            >
              {t("loomStop")}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">{t("loomStopHint")}</p>
        </div>
      ) : null}
    </Panel>
  );
}
