"use client";

import { Popover } from "radix-ui";
import { ChevronDown } from "lucide-react";

import { VoicePicker } from "@/features/voices/voice-picker";
import { cn } from "@/lib/utils/cn";
import type { StyleOut } from "./api";
import { COUNT_OPTIONS, RATIO_OPTIONS, SECONDS_OPTIONS, type CreateInput } from "./state";

/** One compact choice: shows its current value, opens a short list. */
function Chip({ label, value, children }: { label: string; value: string; children: React.ReactNode }) {
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          type="button"
          aria-label={`${label}: ${value}`}
          className="inline-flex h-8 max-w-full items-center gap-1 rounded-full border border-border bg-background/60 px-2.5 text-sm text-foreground hover:border-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="truncate">{value}</span>
          <ChevronDown aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="start" sideOffset={8} collisionPadding={12} className="z-50 max-h-[70vh] w-72 overflow-y-auto rounded-lg border border-border bg-elevated p-1.5 shadow-popover outline-none">
          <p className="px-2 pb-1 pt-1 text-xs text-muted-foreground">{label}</p>
          {children}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function Option({ selected, disabled, onSelect, children, hint }: { selected: boolean; disabled?: boolean; onSelect: () => void; children: React.ReactNode; hint?: string }) {
  return (
    <button
      type="button"
      role="menuitemradio"
      aria-checked={selected}
      disabled={disabled}
      onClick={onSelect}
      className={cn(
        "flex w-full flex-col items-start gap-0.5 rounded-md px-2.5 py-2 text-left text-sm hover:bg-background focus-visible:bg-background focus-visible:outline-none",
        selected && "text-accent",
        disabled && "opacity-50",
      )}
    >
      <span className="font-medium">{children}</span>
      {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
    </button>
  );
}

export function StyleChip({ value, styles, onChange, label }: { value: string; styles: StyleOut[]; onChange: (style: string) => void; label: string }) {
  return (
    <Chip label="Phong cách" value={label}>
      <div role="menu" aria-label="Phong cách" className="space-y-0.5">
        {styles.map((item) => (
          <Option
            key={item.style}
            selected={item.style === value}
            disabled={item.state !== "ready" && item.style !== value}
            onSelect={() => onChange(item.style)}
            hint={item.state === "ready" ? item.line : item.reason || item.line}
          >
            {item.label}
          </Option>
        ))}
      </div>
    </Chip>
  );
}

export function NumberChips({ input, onChange, maxCount, maxSeconds }: { input: CreateInput; onChange: (patch: Partial<CreateInput>) => void; maxCount: number; maxSeconds: number }) {
  return (
    <>
      <Chip label="Thời lượng" value={`${input.seconds} giây`}>
        <div role="menu" aria-label="Thời lượng" className="grid grid-cols-3 gap-1 p-1">
          {SECONDS_OPTIONS.filter((s) => s <= maxSeconds).map((s) => (
            <Option key={s} selected={input.seconds === s} onSelect={() => onChange({ seconds: s })}>{`${s} giây`}</Option>
          ))}
        </div>
      </Chip>
      <Chip label="Tỷ lệ khung hình" value={input.ratio}>
        <div role="menu" aria-label="Tỷ lệ" className="space-y-0.5">
          {RATIO_OPTIONS.map((r) => (
            <Option key={r} selected={input.ratio === r} onSelect={() => onChange({ ratio: r })} hint={r === "9:16" ? "Dọc, cho điện thoại" : r === "16:9" ? "Ngang, cho máy tính" : "Vuông"}>{r}</Option>
          ))}
        </div>
      </Chip>
      <Chip label="Số video" value={`${input.count} video`}>
        <div role="menu" aria-label="Số video" className="grid grid-cols-2 gap-1 p-1">
          {COUNT_OPTIONS.filter((c) => c <= maxCount).map((c) => (
            <Option key={c} selected={input.count === c} onSelect={() => onChange({ count: c })}>{`${c} video`}</Option>
          ))}
        </div>
      </Chip>
    </>
  );
}

/** A chip like the others; it opens the shared voice picker (the real list from the API). */
export function VoiceChip({ value, onChange }: { value: string; onChange: (voice: string) => void }) {
  const shown = value === "auto" ? "Tự động" : value;
  return (
    <Chip label="Giọng" value={`Giọng: ${shown}`}>
      <VoicePicker
        id="home-voice"
        label="Giọng"
        value={value === "auto" ? null : value}
        placeholder="Tự động"
        onChange={(voiceId) => onChange(voiceId)}
      />
    </Chip>
  );
}
