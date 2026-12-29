"use client";
import * as React from "react";
import { Minus, Plus } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { IconButton } from "./icon-button";
import { inputVariants } from "./input";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

export type NumberFieldProps = {
  id: string;
  value: number | null;
  onValueChange: (value: number | null) => void;
  min?: number;
  max?: number;
  step?: number;
  /** Decimal places used when displaying and rounding. */
  precision?: number;
  unit?: string;
  disabled?: boolean;
  invalid?: boolean;
  incrementLabel?: string;
  decrementLabel?: string;
  className?: string;
  "aria-describedby"?: string;
};

export function clampNumber(n: number, min?: number, max?: number) {
  let v = n;
  if (min !== undefined) v = Math.max(min, v);
  if (max !== undefined) v = Math.min(max, v);
  return v;
}

/** Parses "1,5" and "1.5" alike. Returns null for empty or non-numeric text. */
export function parseNumber(text: string): number | null {
  const t = text.trim().replace(",", ".");
  if (t === "" || t === "-" || t === ".") return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}

export function NumberField({ id, value, onValueChange, min, max, step = 1, precision = 0, unit, disabled, invalid, incrementLabel, decrementLabel, className, ...aria }: NumberFieldProps) {
  const t = useT(uiMessages);
  const [text, setText] = React.useState(value === null ? "" : value.toFixed(precision));
  const [focused, setFocused] = React.useState(false);
  // Keep the text in sync when the parent changes the value (not while typing).
  const shown = focused ? text : value === null ? "" : value.toFixed(precision);

  const commit = (n: number | null) => {
    if (n === null) {
      onValueChange(null);
      return;
    }
    const rounded = Number(clampNumber(n, min, max).toFixed(precision));
    onValueChange(rounded);
  };
  const nudge = (dir: 1 | -1) => {
    const base = value ?? (min ?? 0);
    commit(base + dir * step);
  };
  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowUp") {
      e.preventDefault();
      nudge(1);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      nudge(-1);
    }
  };

  return (
    <div className={cn("flex items-stretch gap-1", className)}>
      <IconButton label={decrementLabel ?? t("decrease")} variant="secondary" size="icon" disabled={disabled || (min !== undefined && value !== null && value <= min)} onClick={() => nudge(-1)}>
        <Minus aria-hidden />
      </IconButton>
      <div className="relative min-w-0 flex-1">
        <input
          id={id}
          role="spinbutton"
          inputMode="decimal"
          autoComplete="off"
          disabled={disabled}
          aria-invalid={invalid || undefined}
          aria-valuenow={value ?? undefined}
          aria-valuemin={min}
          aria-valuemax={max}
          value={shown}
          onFocus={() => {
            setFocused(true);
            setText(value === null ? "" : value.toFixed(precision));
          }}
          onChange={(e) => {
            setText(e.target.value);
            const n = parseNumber(e.target.value);
            if (n !== null) onValueChange(n);
          }}
          onBlur={() => {
            setFocused(false);
            commit(parseNumber(text));
          }}
          onKeyDown={onKeyDown}
          className={cn(inputVariants({ size: "md", mono: true }), "border-input-border text-center", unit && "pr-10")}
          {...aria}
        />
        {unit ? <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center font-mono text-xs text-muted-foreground">{unit}</span> : null}
      </div>
      <IconButton label={incrementLabel ?? t("increase")} variant="secondary" size="icon" disabled={disabled || (max !== undefined && value !== null && value >= max)} onClick={() => nudge(1)}>
        <Plus aria-hidden />
      </IconButton>
    </div>
  );
}
