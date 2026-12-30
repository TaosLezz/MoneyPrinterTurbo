"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { InlineAlert } from "@/components/ui/states";
import { useT } from "@/i18n";
import { asApiError } from "@/lib/api/errors";
import { useLoomForget, useLoomQuote, useLoomResume, useLoomRun, useLoomStatus } from "@/features/scripts/api";
import type { Params } from "../state";
import { messages } from "./messages";

export type WriterChoice = "local" | "loomloom";

type Props = {
  form: Params;
  set: (patch: Partial<Params>) => void;
  idPrefix: string;
  writer: WriterChoice;
  onWriterChange: (writer: WriterChoice) => void;
};

/**
 * The script writer choice of the script step. The local writer is rendered by the step when writer is "local".
 * LoomLoom: quote, confirm, run, candidates. "Dùng" takes the script and the keywords of a candidate.
 */
export function LoomScriptWriter({ form, set, idPrefix, writer, onWriterChange }: Props) {
  const t = useT(messages);
  const [count, setCount] = useState("3");
  const [quoteToken, setQuoteToken] = useState<string | null>(null);
  const [quotedInput, setQuotedInput] = useState("");
  const [quoteText, setQuoteText] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const quote = useLoomQuote();
  const run = useLoomRun();
  const status = useLoomStatus(runId);
  const resume = useLoomResume();
  const forget = useLoomForget();

  const subject = String(form.video_subject ?? "").trim();
  const input = JSON.stringify([subject, count]);
  const choice = (
    <SegmentedControl
      label={t("writerLabel")}
      value={writer}
      onValueChange={(v) => onWriterChange(v as WriterChoice)}
      options={[
        { value: "local", label: t("writerLocal") },
        { value: "loomloom", label: t("writerLoom") },
      ]}
    />
  );
  if (writer !== "loomloom") return <div className="flex flex-col gap-2">{choice}</div>;

  const data = status.data;
  const candidates = data?.candidates ?? [];
  const busy = run.isPending || (data?.status === "running" && runId !== null);

  return (
    <section aria-labelledby={`${idPrefix}-writer-title`} className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <h3 id={`${idPrefix}-writer-title`} className="text-sm font-medium text-foreground">{t("writerLabel")}</h3>
        {choice}
      </div>
      <p className="text-sm text-muted-foreground">{t("loomIntro")}</p>

      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-2 text-sm">
          <span className="font-medium text-secondary-foreground">{t("loomCount")}</span>
          <Select
            aria-label={t("loomCount")}
            id={`${idPrefix}-loom-count`}
            value={count}
            groups={[{ label: t("loomCount"), options: ["2", "3", "4", "5"].map((n) => ({ value: n, label: n })) }]}
            onValueChange={(v) => setCount(v)}
            disabled={busy}
          />
        </div>
        <Button
          variant="secondary"
          disabled={!subject || busy || quote.isPending}
          loading={quote.isPending}
          onClick={() =>
            quote.mutate(
              { subject, candidate_count: Number(count), duration_seconds: 60, language: "auto", style: "" },
              {
                onSuccess: (res) => {
                  setRunId(null);
                  setQuotedInput(input);
                  setQuoteToken(res.quote_token);
                  setQuoteText(res.amount_text);
                  setConfirmed(false);
                },
              },
            )
          }
        >
          {t("loomQuote")}
        </Button>
      </div>
      {!subject ? <p className="text-sm text-muted-foreground">{t("loomNeedSubject")}</p> : null}
      {quoteToken && quotedInput === input && !quote.isPending && !runId ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-foreground" aria-live="polite">{t("loomQuoted", { amount: quoteText })}</p>
          <label htmlFor={`${idPrefix}-loom-script-confirm`} className="flex items-start gap-3 text-sm text-foreground">
            <Checkbox id={`${idPrefix}-loom-script-confirm`} checked={confirmed} onCheckedChange={(v) => setConfirmed(v === true)} />
            <span>{t("loomConfirm")}</span>
          </label>
          <div>
            <Button
              disabled={!confirmed || run.isPending}
              loading={run.isPending}
              onClick={() =>
                run.mutate(quoteToken, {
                  onSuccess: (res) => {
                    setRunId(res.run_id);
                    setQuoteToken(null);
                  },
                })
              }
            >
              {t("loomStart")}
            </Button>
          </div>
        </div>
      ) : null}
      {quote.error ? <InlineAlert tone="danger">{asApiError(quote.error).message || t("loomFailed")}</InlineAlert> : null}
      {run.error ? <InlineAlert tone="danger">{asApiError(run.error).message || t("loomFailed")}</InlineAlert> : null}

      {runId && data ? (
        <div className="flex flex-col gap-3 border-t border-border pt-4 text-sm">
          <p className="text-foreground" aria-live="polite">
            {data.status === "running" ? t("loomWaiting") : data.status === "completed" ? t("loomDone") : t("loomStopped")}
          </p>
          {data.status === "paused" || data.status === "failed" ? (
            <div className="flex flex-wrap items-center gap-3">
              <InlineAlert tone="warning">{data.error || t("loomPaused")}</InlineAlert>
              <Button variant="secondary" size="sm" loading={resume.isPending} onClick={() => resume.mutate(runId)}>{t("loomResume")}</Button>
              <Button variant="ghost" size="sm" onClick={() => forget.mutate(runId, { onSuccess: () => setRunId(null) })}>{t("loomForget")}</Button>
            </div>
          ) : null}
          {data.status === "completed" && candidates.length === 0 ? <p className="text-muted-foreground">{t("loomNoCandidates")}</p> : null}
          <ul className="flex flex-col gap-3">
            {candidates.map((c) => (
              <li key={c.row_index} className="flex flex-col gap-2 rounded-md border border-border p-3">
                <p className="whitespace-pre-line text-foreground">{c.script}</p>
                {c.video_terms.length > 0 ? <p className="text-muted-foreground">{c.video_terms.join(", ")}</p> : null}
                <div>
                  <Button size="sm" variant="secondary" onClick={() => set({ video_script: c.script, video_terms: c.video_terms.join(", ") })}>
                    {t("loomUse")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
