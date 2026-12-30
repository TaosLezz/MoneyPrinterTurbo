"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { Loader2 } from "lucide-react";
import { AudioPlayer } from "@/components/ui/media";
import { Button, Checkbox, InlineAlert, Textarea, Field } from "@/components/ui";
import { useCompare, useCompareResults, type VoiceOut } from "./api";
import { ConsentPrompt, isConsentError, useConsentGate } from "./consent";
import { displayName } from "./names";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";
import { translate, useT, type Locale } from "@/i18n";

export type CompareTrayProps = {
  voices: VoiceOut[];
  onRemove: (id: string) => void;
  onClear: () => void;
  sample: string;
  onSampleChange: (text: string) => void;
};

/** Similarity is a number from the engine, explained in words. It is never shown as a percentage of a person. */
export function similarityWords(value: number | null | undefined, locale: Locale = "vi"): string | null {
  if (value === null || value === undefined) return null;
  const number = locale === "vi" ? value.toFixed(2).replace(".", ",") : value.toFixed(2);
  return translate(messages, locale)("similarity", { value: number });
}

/** Bottom tray: 2–4 voices, one sentence, A/B/C results. Blind mode hides the names until you reveal one. */
export function CompareTray({ voices, onRemove, onClear, sample, onSampleChange }: CompareTrayProps) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const compare = useCompare();
  const gate = useConsentGate();
  const [jobIds, setJobIds] = React.useState<string[]>([]);
  const job = useCompareResults(jobIds);
  const [blind, setBlind] = React.useState(false);
  const [revealed, setRevealed] = React.useState<Set<string>>(new Set());
  const canRun = voices.length >= 2 && sample.trim().length > 0;
  const results = job.data?.results ?? [];
  const jobId = jobIds[0] ?? null;
  const ended = ["done", "failed", "cancelled", "interrupted"].includes(job.data?.state ?? "");
  const letters = ["A", "B", "C", "D"];

  function start(consent: boolean) {
    setRevealed(new Set());
    setJobIds([]);
    compare.mutate(
      { voice_ids: voices.map((v) => v.id), text: sample.trim(), consent },
      {
        onSuccess: (out) => setJobIds(out.job_ids?.length ? out.job_ids : [out.job_id]),
        onError: (err) => {
          // The server wants consent this session did not give: ask inline, then run again.
          if (isConsentError(err)) gate.ask(voices, sample.trim(), t("actionCompare"), start);
        },
      },
    );
  }
  const run = () => gate.guard(voices, sample.trim(), t("actionCompare"), start);

  if (voices.length === 0) return null;
  return (
    <section aria-label={t("compareRegion")} className="border-t border-border bg-elevated">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-3 px-4 py-3 sm:px-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-foreground">{t("compare")}</span>
          {voices.map((v, i) => (
            <button key={v.id} type="button" onClick={() => onRemove(v.id)} className="inline-flex min-h-8 items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 text-xs text-secondary-foreground hover:border-border-strong">
              <span className="font-mono text-muted-foreground">{blind ? letters[i] : ""}</span>
              {blind && !revealed.has(v.id) ? t("voiceLetter", { letter: letters[i] }) : displayName(v)}
              <span aria-hidden className="text-muted-foreground">×</span>
              <span className="sr-only">{t("removeNamed", { name: displayName(v) })}</span>
            </button>
          ))}
          <Button size="sm" variant="ghost" onClick={onClear}>{t("clearAll")}</Button>
          <label className="ml-auto flex items-center gap-2 text-sm text-secondary-foreground">
            <Checkbox checked={blind} onCheckedChange={(c) => { setBlind(c === true); setRevealed(new Set()); }} />
            {t("hideNames")}
          </label>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <Field id="compare-sample" label={t("sameSentence")} className="min-w-0 flex-1">
            {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} rows={1} autoGrow maxLength={200} value={sample} onChange={(e) => onSampleChange(e.target.value)} />}
          </Field>
          <Button variant="primary" disabled={!canRun} loading={compare.isPending || Boolean(jobId) && !ended && !job.isError} onClick={run}>
            {t("compareCount", { count: voices.length })}
          </Button>
        </div>
        {gate.request ? <ConsentPrompt request={gate.request} onConfirm={gate.confirm} onCancel={gate.cancel} /> : null}
        {compare.isError && !isConsentError(compare.error) ? <InlineAlert tone="danger">{mutationErrorText(compare.error)}</InlineAlert> : null}
        {job.data?.state === "failed" || job.data?.state === "cancelled" || job.data?.state === "interrupted" ? (
          <InlineAlert tone="danger">{job.data.error || t("compareUnfinished")}</InlineAlert>
        ) : null}
        {jobId && !ended ? (
          <p className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 aria-hidden className="size-3.5 animate-spin motion-reduce:animate-none" />{t("compareRunning")}</p>
        ) : null}
        {results.length > 0 ? (
          <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {results.map((r, i) => {
              const voice = voices.find((v) => v.id === r.voice_id);
              const hidden = blind && !revealed.has(r.voice_id);
              return (
                <li key={r.voice_id || i} className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">{hidden ? t("voiceLetter", { letter: letters[i] ?? i + 1 }) : r.name}</span>
                    {hidden ? <Button size="sm" variant="ghost" onClick={() => setRevealed(new Set(revealed).add(r.voice_id))}>{t("showName")}</Button> : null}
                  </div>
                  {r.media ? <AudioPlayer media={r.media} variant="row" group="voices-compare" />
                    : r.error || ended ? <p className="text-xs text-danger">{r.error || t("noAudio")}</p>
                    : <p className="text-xs text-muted-foreground">{t("compareWaiting")}</p>}
                  {r.seconds !== null && r.seconds !== undefined ? <span className="font-mono text-xs text-muted-foreground">{t("madeIn", { seconds: locale === "vi" ? r.seconds.toFixed(1).replace(".", ",") : r.seconds.toFixed(1) })}</span> : null}
                  {similarityWords(r.similarity) ? <p className="text-xs leading-5 text-muted-foreground">{similarityWords(r.similarity, locale)}</p> : null}
                  {r.voice_id && !voice && !hidden ? <span className="text-xs text-muted-foreground">{t("goneFromList")}</span> : null}
                </li>
              );
            })}
          </ul>
        ) : null}
      </div>
    </section>
  );
}
