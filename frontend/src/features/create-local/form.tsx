"use client";

import { ProfileNotice } from "../voices/profile-notice";
import { ClipOrder } from "./clip-order";
import { Disclosure, Field, Input, Label, RadioCards, SegmentedControl, Select, Slider, Switch, Textarea, Skeleton } from "@/components/ui";
import { useState } from "react";
import { useT } from "@/i18n";
import type { LocalOptions, LocalForm, ScriptCheck, WriterOption } from "./state";
import { AUTO_VOICE, LINE_LIMIT, SECONDS_PER_LINE, TOPIC_LIMIT, checkScript } from "./state";
import type { SuggestionsOut, VoiceOut } from "./api";
import { messages } from "./messages";

export type FormProps = {
  value: LocalForm;
  patch: (next: Partial<LocalForm>) => void;
  options: LocalOptions | undefined;
  voices: VoiceOut[] | undefined;
  suggestions: SuggestionsOut | undefined;
  consent: boolean;
  onConsent: (next: boolean) => void;
  apiKey: string;
  onApiKey: (next: string) => void;
  disabled: boolean;
};

export function LocalFormFields(props: FormProps) {
  const [showApi, setShowApi] = useState(false);
  const { value, patch, options, voices, suggestions, onConsent, apiKey, onApiKey, disabled } = props;
  const t = useT(messages);
  const check = checkScript(value.script, value.seconds, t);
  const scenes = Math.floor(value.seconds / SECONDS_PER_LINE);

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="sec-topic" className="flex flex-col gap-4">
        <h2 id="sec-topic" className="sr-only">{t("topicLabel")}</h2>
        <SegmentedControl
          label={t("modeAi")}
          value={value.mode}
          onValueChange={(mode) => patch({ mode: mode as LocalForm["mode"] })}
          options={[
            { value: "ai", label: t("modeAi") },
            { value: "script", label: t("modeScript") },
          ]}
          disabled={disabled}
          fullWidth
        />
        <Field id="topic" label={t("topicLabel")} required>
          {({ id, describedBy, invalid }) => (
            <Textarea
              id={id}
              aria-describedby={describedBy}
              invalid={invalid}
              value={value.topic}
              onChange={(event) => patch({ topic: event.target.value })}
              placeholder={t("topicPlaceholder")}
              maxLength={TOPIC_LIMIT}
              counterLabel={(count, max) => `${count}/${max}`}
              rows={3}
              disabled={disabled}
            />
          )}
        </Field>
        {value.mode === "ai" ? (suggestions && suggestions.items.length > 0 ? (
          <Field id="suggest" label={t("suggestions")} hint={suggestions?.message ?? undefined}>
            {({ id }) => (
              <Select
                id={id}
                placeholder={suggestions && suggestions.items.length > 0 ? t("suggestionsPick") : t("suggestionsEmpty")}
                disabled={disabled || !suggestions || suggestions.items.length === 0}
                options={(suggestions?.items ?? []).map((item) => ({
                  value: item.topic,
                  label: `${item.topic} · ${item.clip_count} clip`,
                }))}
                onValueChange={(topic) => patch({ topic })}
                value=""
              />
            )}
          </Field>
        ) : null) : (
          <Field
            id="script"
            label={t("scriptLabel")}
            hint={`${t("scriptHelp")} ${t("scriptCount", { count: check.count, expected: check.expected })}`}
            error={check.problems[0]}
          >
            {({ id, describedBy, invalid }) => (
              <Textarea
                id={id}
                aria-describedby={describedBy}
                invalid={invalid || !check.ok}
                value={value.script}
                onChange={(event) => patch({ script: event.target.value })}
                rows={9}
                disabled={disabled}
                placeholder={t("scriptExample")}
              />
            )}
          </Field>
        )}
        {value.mode === "script" ? <LineList check={check} /> : null}
      </section>

      <section aria-label={t("secondsLabel")} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="voice" label={t("voiceLabel")}>
            {({ id }) => (
              <Select
                id={id}
                value={value.voice}
                onValueChange={(voice) => patch({ voice })}
                disabled={disabled}
                options={voiceOptions(voices, t)}
              />
            )}
          </Field>
          <Field id="seconds" label={t("secondsLabel")} hint={t("secondsValue", { seconds: value.seconds, scenes })}>
            {({ id }) => (
              <Select
                id={id}
                value={String(value.seconds)}
                onValueChange={(seconds) => patch({ seconds: Number(seconds) })}
                disabled={disabled}
                options={secondOptions(options, t)}
              />
            )}
          </Field>
        </div>
        <p className="text-xs text-muted-foreground">{t("format")}</p>
        <ProfileNotice voice={voices?.find(v => v.id === value.voice)} />
      </section>

      <section aria-labelledby="sec-style" className="flex flex-col gap-4">
        <h2 id="sec-style" className="text-sm font-medium text-foreground">{t("styleLabel")}</h2>
        <SegmentedControl
          label={t("styleLabel")}
          value={value.style}
          onValueChange={(style) => patch({ style: style as LocalForm["style"] })}
          options={[
            { value: "standard", label: t("styleStandard") },
            { value: "review", label: t("styleReview") },
          ]}
          disabled={disabled}
          fullWidth
        />
        {value.style === "review" ? <p className="text-sm text-muted-foreground">{t("styleReviewHelp")}</p> : null}
      </section>

      {value.mode === "ai" ? (
        <section aria-labelledby="sec-writer" className="flex flex-col gap-3">
          <h2 id="sec-writer" className="text-sm font-medium text-foreground">{t("writerLabel")}</h2>
          {options ? <RadioCards
            label={t("writerLabel")}
            value={value.writer}
            onValueChange={(writer) => {
              onConsent(false);
              patch({ writer: writer as LocalForm["writer"] });
            }}
            columns={3}
            options={writerCards(options.writers, t)}
          /> : (
            <div aria-hidden className="grid gap-3 sm:grid-cols-3">
              {[0, 1, 2].map((n) => <Skeleton key={n} className="h-14 w-full" />)}
            </div>
          )}
          {value.writer === "openai" ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-secondary-foreground">
                {t("writtenBy", { source: t("writerOpenai"), model: value.model })}{" "}
                <button type="button" className="text-accent underline underline-offset-4" aria-expanded={showApi}
                  onClick={() => setShowApi((open) => !open)}>{t("change")}</button>
              </p>
              {showApi || !value.baseUrl.trim() || !value.model.trim() ? (
                <div className="grid gap-3 sm:grid-cols-2">
              <Field id="base" label={t("baseUrl")} required>
                {({ id, describedBy, invalid }) => (
                  <Input id={id} aria-describedby={describedBy} invalid={invalid} value={value.baseUrl} disabled={disabled}
                    onChange={(event) => patch({ baseUrl: event.target.value })} autoComplete="off" />
                )}
              </Field>
              <Field id="model" label={t("model")} required>
                {({ id, describedBy, invalid }) => (
                  <Input id={id} aria-describedby={describedBy} invalid={invalid} value={value.model} disabled={disabled}
                    onChange={(event) => patch({ model: event.target.value })} autoComplete="off" />
                )}
              </Field>
              <Field id="apikey" label={t("apiKey")} hint={t("apiKeyHelp")}>
                {({ id, describedBy }) => (
                  <Input id={id} aria-describedby={describedBy} type="password" value={apiKey} disabled={disabled}
                    onChange={(event) => onApiKey(event.target.value)} autoComplete="off" spellCheck={false} />
                )}
              </Field>
            </div>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}

      <Disclosure title={t("moreOptions")} description={t("moreOptionsHelp")}>
        <div className="flex flex-col gap-5">
          <ToggleRow id="hermes" label={t("hermes")} help={options?.hermes.ready ? t("hermesHelp") : options?.hermes.reason}
            checked={value.hermes} disabled={disabled || !options?.hermes.ready} onChange={(hermes) => patch({ hermes })} />
          <ToggleRow id="fresh" label={t("fresh")} help={t("freshHelp")} checked={value.fresh} disabled={disabled}
            onChange={(fresh) => patch({ fresh })} />
          <ToggleRow id="dissolve" label={t("dissolve")} checked={value.dissolve} disabled={disabled}
            onChange={(dissolve) => patch({ dissolve })} />
          <ToggleRow id="captions" label={t("captions")} checked={value.captions} disabled={disabled}
            onChange={(captions) => patch({ captions })} />
          <Slider id="music" label={t("music")} value={value.music} min={0} max={40} step={1}
            format={(v) => `${v}%`} disabled={disabled} onValueChange={(music) => patch({ music })} />
          <div className="flex flex-col gap-2">
            <Label>{t("clipSource")}</Label>
            <RadioCards
              label={t("clipSource")}
              value={value.clips ? "ordered" : "auto"}
              onValueChange={mode => patch({ clips: mode === "ordered" ? [] : undefined })}
              columns={2}
              options={[
                { value: "auto", title: t("clipsAuto"), description: t("clipsAutoDesc"), disabled },
                { value: "ordered", title: t("clipsOrdered"), description: t("clipsOrderedDesc"), disabled },
              ]}
            />
            {value.clips && <ClipOrder ids={value.clips} scenes={scenes} disabled={disabled} change={clips => patch({ clips })} />}
          </div>
        </div>
      </Disclosure>
    </div>
  );
}

function LineList({ check }: { check: ScriptCheck }) {
  const t = useT(messages);
  if (check.lines.length === 0) return null;
  return (
    <ol className="flex max-h-56 flex-col gap-1 overflow-auto rounded-lg border border-border bg-surface p-2 text-sm" aria-label={t("linesLabel")}>
      {check.lines.map((line) => (
        <li key={line.number} className="flex items-start gap-2 rounded px-2 py-1">
          <span className="w-6 shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{line.number}</span>
          <span className={line.ok ? "min-w-0 flex-1 text-secondary-foreground" : "min-w-0 flex-1 text-danger"}>{line.text}</span>
          <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
            {line.chars}/{LINE_LIMIT}
          </span>
        </li>
      ))}
    </ol>
  );
}

function ToggleRow({ id, label, help, checked, disabled, onChange }: { id: string; label: string; help?: string; checked: boolean; disabled?: boolean; onChange: (next: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <Label htmlFor={id} className={disabled ? "text-muted-foreground" : undefined}>{label}</Label>
        {help ? <p className="text-xs text-muted-foreground">{help}</p> : null}
      </div>
      <Switch id={id} checked={checked} disabled={disabled} onCheckedChange={onChange} aria-label={label} />
    </div>
  );
}

export function consentFor(writer: LocalForm["writer"], writers: WriterOption[] | undefined): string | null {
  const found = writers?.find((w) => w.id === writer);
  return found?.consent_text ?? null;
}

function writerCards(writers: WriterOption[], t: (key: "writerOllama" | "writerOpenai" | "writerCodex") => string) {
  const label: Record<string, "writerOllama" | "writerOpenai" | "writerCodex"> = {
    ollama: "writerOllama",
    openai: "writerOpenai",
    codex: "writerCodex",
  };
  return writers.map((w) => ({
    value: w.id,
    title: t(label[w.id] ?? "writerOllama"),
    description: w.ready ? undefined : w.hint || undefined,
    disabled: !w.ready && w.id !== "openai",
    disabledReason: w.ready ? undefined : w.reason,
  }));
}

function voiceOptions(voices: VoiceOut[] | undefined, t: (key: "voiceAuto" | "voiceNone") => string) {
  const ready = (voices ?? []).filter((voice) => voice.state === "ready" || (voice.kind === "profile" && voice.state === "unknown"));
  return [
    { value: AUTO_VOICE, label: t("voiceAuto") },
    ...ready.map((voice) => ({ value: voice.id, label: voice.kind === "profile" ? voice.name + " · " + voice.engine : voice.name })),
    ...(ready.length === 0 ? [{ value: "__none", label: t("voiceNone"), disabled: true }] : []),
  ];
}

function secondOptions(options: LocalOptions | undefined, t: (key: "secondsOption", values: { count: number }) => string) {
  const range = options?.seconds ?? { min: 10, max: 60, step: 5 };
  const out: { value: string; label: string }[] = [];
  for (let s = range.min; s <= range.max; s += range.step) out.push({ value: String(s), label: t("secondsOption", { count: s }) });
  return out;
}
