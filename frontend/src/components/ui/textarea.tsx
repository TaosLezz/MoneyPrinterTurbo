"use client";
import * as React from "react";
import { cn } from "@/lib/utils/cn";
import { inputVariants } from "./input";

export type TextareaProps = React.ComponentProps<"textarea"> & {
  invalid?: boolean;
  /** Grow with content instead of scrolling. */
  autoGrow?: boolean;
  /** Shows "n / max" under the field. */
  maxLength?: number;
  counterLabel?: (count: number, max: number) => string;
  ref?: React.Ref<HTMLTextAreaElement>;
};

export function Textarea({ className, invalid, autoGrow = false, maxLength, counterLabel, value, defaultValue, onChange, ref, ...props }: TextareaProps) {
  const inner = React.useRef<HTMLTextAreaElement | null>(null);
  const [count, setCount] = React.useState(String(value ?? defaultValue ?? "").length);
  const setRefs = React.useCallback(
    (node: HTMLTextAreaElement | null) => {
      inner.current = node;
      if (typeof ref === "function") ref(node);
      else if (ref) (ref as React.RefObject<HTMLTextAreaElement | null>).current = node;
    },
    [ref],
  );
  const shown = value !== undefined ? String(value).length : count;
  const resize = React.useCallback(() => {
    const el = inner.current;
    if (!autoGrow || !el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [autoGrow]);
  React.useLayoutEffect(resize, [resize, value]);
  return (
    <div className="flex flex-col gap-1">
      <textarea
        ref={setRefs}
        value={value}
        defaultValue={defaultValue}
        maxLength={maxLength}
        aria-invalid={invalid || undefined}
        onChange={(e) => {
          setCount(e.currentTarget.value.length);
          resize();
          onChange?.(e);
        }}
        className={cn(inputVariants({ size: "md" }), "min-h-20 resize-y py-2 leading-6 border-input-border", autoGrow && "resize-none overflow-hidden", className)}
        {...props}
      />
      {maxLength !== undefined ? (
        <span className="self-end font-mono text-xs tabular-nums text-muted-foreground">
          {counterLabel ? counterLabel(shown, maxLength) : `${shown} / ${maxLength}`}
        </span>
      ) : null}
    </div>
  );
}
