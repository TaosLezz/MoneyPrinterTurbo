"use client";
import * as React from "react";
import { ChevronDown } from "lucide-react";
import { Button, Popover, PopoverContent, PopoverTrigger, Sheet, SheetContent, SheetTrigger, Input, Skeleton, ErrorState, InlineAlert } from "@/components/ui";
import { useT } from "@/i18n";
import { useAllVoices, useProviders, type VoiceOut } from "./api";
import { messages } from "./messages";
import { ProfileNotice } from "./profile-notice";
import { VoiceList } from "./voice-list";
import { voiceMatches } from "./facets";
import { ConsentPrompt } from "./consent";
import { useVoicePreview } from "./preview";
import { defaultSentence, displayName } from "./names";
import { settingsHref } from "./settings-link";
import { usePhone } from "./use-phone";

export type VoiceScope = {
  engine?: string;
  provider?: string;
  /** Exact choices supplied by an engine. Catalogue entries with matching IDs provide details and previews. */
  choices?: readonly VoiceOut[];
};

export type VoicePickerProps = {
  id?: string;
  label: string;
  /** Chosen voice id, or null. */
  value: string | null;
  onChange: (voiceId: string, voice: VoiceOut) => void;
  onClear?: () => void;
  scope?: VoiceScope;
  disabled?: boolean;
  placeholder?: string;
  className?: string;
};

/** Favourites first, then recently used, then the rest. The order inside each group stays as the list gave it. */
export function pickerOrder(items: VoiceOut[]): VoiceOut[] {
  const rank = (v: VoiceOut) => (v.favourite ? 0 : v.recent ? 1 : 2);
  return [...items].sort((a, b) => rank(a) - rank(b));
}

/**
 * Shared voice choice for create screens. Same list and keyboard as the Voices page, compact rows.
 * A popover on wide screens, a sheet on phones. Preview works here too, with the same consent rules.
 * Use it wherever a voice is picked: characters, new videos, agents.
 */
export function VoicePicker({ id, label, value, onChange, onClear, scope, disabled, placeholder, className }: VoicePickerProps) {
  const t = useT(messages);
  const [open, setOpen] = React.useState(false);
  const [q, setQ] = React.useState("");
  const [active, setActive] = React.useState<string | null>(value);
  const voices = useAllVoices();
  const providers = useProviders();
  const phone = usePhone();
  const labelId = React.useId();

  const scopeEngine = scope?.engine;
  const scopeProvider = scope?.provider;
  const choices = scope?.choices;
  const scoped = React.useMemo(() => {
    const catalogue = voices.data?.items ?? [];
    const rows = choices ? choices.map((v) => catalogue.find((row) => row.id === v.id) ?? v) : catalogue;
    return rows.filter((v) => (!scopeEngine || v.engine === scopeEngine) && (!scopeProvider || v.provider === scopeProvider));
  }, [voices.data, choices, scopeEngine, scopeProvider]);
  const items = React.useMemo(() => pickerOrder(scoped.filter((v) => voiceMatches(v, q))), [scoped, q]);
  // The preview endpoint accepts catalogue IDs only. Engine-only voices are still selectable.
  const canPreview = (v: VoiceOut) => voices.data?.items.some((row) => row.id === v.id);
  const groups = choices ? [items.filter(canPreview), items.filter((v) => !canPreview(v))] : [items];
  const chosen = voices.data?.items.find((v) => v.id === value) ?? choices?.find((v) => v.id === value);
  const previewSentence = defaultSentence((items.find((v) => v.id === active) ?? chosen)?.language);
  const preview = useVoicePreview(previewSentence);

  // Providers that serve these voices and are not ready: say why, and where to fix it.
  const offered = new Set(scoped.map((v) => v.provider));
  const notReady = (providers.data ?? []).filter((p) => offered.has(p.provider) && p.state !== "ready");

  const trigger = (
    <button
      id={id}
      type="button"
      disabled={disabled}
      aria-label={label}
      aria-haspopup="dialog"
      className={`flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input-border bg-surface px-3 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:opacity-50 ${className ?? ""}`}
    >
      <span className="flex min-w-0 items-center gap-2">
        <span className={chosen ? "truncate text-foreground" : "truncate text-muted-foreground"}>
          {chosen ? displayName(chosen) : value ? value : placeholder ?? t("pickerNone")}
        </span>
        {chosen && chosen.state !== "ready" ? <span className="shrink-0 text-xs text-warning">{t("notUsableShort")}</span> : null}
      </span>
      <ChevronDown aria-hidden className="size-4 shrink-0 text-muted-foreground" />
    </button>
  );

  const body = (
    <div className="flex min-w-0 flex-col gap-2">
      {notReady.map((p) => {
        const href = settingsHref(p.settings_link);
        return (
          <InlineAlert key={p.provider} tone="warning" title={`${p.label}: ${p.reason || t("providerNotReady")}`}>
            {p.action ? <span>{p.action}</span> : null}
            {href ? <a href={href} className="mt-1 block text-accent underline-offset-4 hover:underline">{t("openSettings")}</a> : null}
          </InlineAlert>
        );
      })}
      {preview.gate.request ? <ConsentPrompt request={preview.gate.request} onConfirm={preview.gate.confirm} onCancel={preview.gate.cancel} /> : null}
      <Input size="sm" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("pickerSearch")} aria-label={t("pickerSearch")} />
      {chosen ? <p className="text-xs text-muted-foreground">{t("chosenColon")} <span className="text-foreground">{displayName(chosen)}</span></p> : null}
      {value && onClear ? (
        <Button size="sm" variant="ghost" onClick={() => { onClear(); setQ(""); setOpen(false); }}>
          {placeholder ?? t("pickerNone")}
        </Button>
      ) : null}
      {voices.isPending ? (
        <div className="flex flex-col gap-2" aria-label={t("loading")}>
          <Skeleton className="h-11 w-full" />
          <Skeleton className="h-11 w-full" />
        </div>
      ) : voices.isError ? (
        <ErrorState title={t("errorTitle")} hint={t("errorHint")} retryLabel={t("retry")} onRetry={() => void voices.refetch()} />
      ) : items.length === 0 ? (
        <p className="py-3 text-sm text-muted-foreground">{t("noMatchOther")}</p>
      ) : groups.map((group, index) => group.length > 0 && (
        <VoiceList
          key={index}
          compact
          showChoose
          items={group}
          labelledBy={labelId}
          activeId={active}
          onActiveChange={setActive}
          playingId={preview.playingId}
          previewState={preview.state}
          previewMedia={preview.media}
          previewError={preview.error}
          onPlay={index === 0 ? preview.play : undefined}
          chosenId={value}
          onChoose={(v) => {
            onChange(v.id, v);
            setQ("");
            setOpen(false);
          }}
        />
      ))}
    </div>
  );

  if (phone) {
    return (
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>{trigger}</SheetTrigger>
        <SheetContent title={t("pickerTitle")}>
          <div id={labelId} className="sr-only">{t("pickerTitle")}</div>
          {body}
        </SheetContent>
        <ProfileNotice voice={chosen} />
      </Sheet>
    );
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent className="flex w-[min(92vw,26rem)] flex-col gap-2 p-3" align="start">
        <h3 id={labelId} className="text-sm font-semibold">{t("pickerTitle")}</h3>
        {body}
      </PopoverContent>
      <ProfileNotice voice={chosen} />
    </Popover>
  );
}
