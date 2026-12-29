"use client";
import * as React from "react";
import { ChevronDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger, Input, Skeleton, ErrorState } from "@/components/ui";
import { useT } from "@/i18n";
import { useAllVoices, type VoiceOut } from "./api";
import { messages } from "./messages";
import { VoiceList } from "./voice-list";
import { voiceMatches } from "./facets";

export type VoiceScope = { engine?: string; provider?: string };

export type VoicePickerProps = {
  id?: string;
  label: string;
  /** Chosen voice id, or null. */
  value: string | null;
  onChange: (voiceId: string, voice: VoiceOut) => void;
  /** Only voices of this engine or provider are offered, e.g. { engine: "vieneu" }. */
  scope?: VoiceScope;
  disabled?: boolean;
  placeholder?: string;
  className?: string;
};

/**
 * Shared voice choice for create screens. Same list and keyboard as the Voices page, compact rows.
 * Use it wherever a voice is picked: characters, new videos, agents.
 */
export function VoicePicker({ id, label, value, onChange, scope, disabled, placeholder, className }: VoicePickerProps) {
  const t = useT(messages);
  const [open, setOpen] = React.useState(false);
  const [q, setQ] = React.useState("");
  const [active, setActive] = React.useState<string | null>(value);
  const voices = useAllVoices();
  const items = React.useMemo(() => {
    const all: VoiceOut[] = voices.data?.items ?? [];
    return all
      .filter((v) => (scope?.engine ? v.engine === scope.engine : true))
      .filter((v) => (scope?.provider ? v.provider === scope.provider : true))
      .filter((v) => voiceMatches(v, q));
  }, [voices.data, scope, q]);
  const chosen: VoiceOut | null = voices.data?.items.find((v) => v.id === value) ?? null;
  const labelId = React.useId();

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          id={id}
          type="button"
          disabled={disabled}
          aria-label={label}
          aria-haspopup="dialog"
          className={`flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input-border bg-surface px-3 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:opacity-50 ${className ?? ""}`}
        >
          <span className={chosen ? "truncate text-foreground" : "truncate text-muted-foreground"}>
            {chosen?.name ?? (value ? value : placeholder ?? t("pickerNone"))}
          </span>
          <ChevronDown aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="flex w-[min(92vw,26rem)] flex-col gap-2 p-3" align="start">
        <h3 id={labelId} className="text-sm font-semibold">{t("pickerTitle")}</h3>
        <Input size="sm" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("pickerSearch")} aria-label={t("pickerSearch")} />
        {voices.isPending ? (
          <div className="flex flex-col gap-2" aria-label={t("loading")}>
            <Skeleton className="h-11 w-full" />
            <Skeleton className="h-11 w-full" />
          </div>
        ) : voices.isError ? (
          <ErrorState title={t("errorTitle")} hint={t("errorHint")} retryLabel={t("retry")} onRetry={() => void voices.refetch()} />
        ) : (
          <VoiceList
            compact
            showChoose
            items={items}
            labelledBy={labelId}
            playingId={null}
            onPlay={undefined}
            activeId={active}
            onActiveChange={setActive}
            chosenId={value}
            onChoose={(v) => {
              onChange(v.id, v);
              setOpen(false);
            }}
          />
        )}
      </PopoverContent>
    </Popover>
  );
}
