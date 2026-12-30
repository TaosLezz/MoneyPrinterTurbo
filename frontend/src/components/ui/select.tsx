"use client";
import * as React from "react";
import { Select as SelectPrimitive } from "radix-ui";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

export type SelectOption = { value: string; label: string; description?: string; disabled?: boolean };
export type SelectGroup = { label: string; options: SelectOption[] };

export type SelectProps = {
  id?: string;
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  options?: SelectOption[];
  groups?: SelectGroup[];
  placeholder?: string;
  disabled?: boolean;
  invalid?: boolean;
  name?: string;
  "aria-describedby"?: string;
  /** Accessible name of the trigger (required when there is no visible label). */
  "aria-label"?: string;
  className?: string;
  size?: "sm" | "md" | "lg";
};

export function Select({ id, value, defaultValue, onValueChange, options = [], groups, placeholder, disabled, invalid, name, className, size = "md", ...aria }: SelectProps) {
  const t = useT(uiMessages);
  const all = groups ? groups.flatMap((g) => g.options) : options;
  const selected = all.find((o) => o.value === value);
  const sizeClass = { sm: "h-8 text-sm", md: "h-9 text-sm", lg: "h-11 text-base" }[size];
  const renderItem = (o: SelectOption) => (
    <SelectPrimitive.Item
      key={o.value}
      value={o.value}
      disabled={o.disabled}
      className="relative flex cursor-default select-none items-center gap-2 rounded-sm py-1.5 pr-8 pl-2 text-sm outline-none data-[highlighted]:bg-surface data-[disabled]:opacity-50"
    >
      <span className="flex min-w-0 flex-col">
        <SelectPrimitive.ItemText>{o.label}</SelectPrimitive.ItemText>
        {o.description ? <span className="text-xs text-muted-foreground">{o.description}</span> : null}
      </span>
      <SelectPrimitive.ItemIndicator className="absolute right-2 inline-flex">
        <Check className="size-4 text-accent" aria-hidden />
      </SelectPrimitive.ItemIndicator>
    </SelectPrimitive.Item>
  );
  return (
    <SelectPrimitive.Root value={value} defaultValue={defaultValue} onValueChange={onValueChange} disabled={disabled} name={name}>
      <SelectPrimitive.Trigger
        id={id}
        aria-invalid={invalid || undefined}
        aria-describedby={aria["aria-describedby"]}
        aria-label={aria["aria-label"]}
        className={cn(
          "flex w-full min-w-0 items-center justify-between gap-2 rounded-md border border-input-border bg-surface px-3 text-left text-foreground outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring/40 disabled:cursor-not-allowed disabled:opacity-50 aria-[invalid=true]:border-danger [&>span]:min-w-0 [&>span]:truncate",
          sizeClass,
          className,
        )}
      >
        <SelectPrimitive.Value placeholder={placeholder ?? t("selectOne")}>{selected?.label}</SelectPrimitive.Value>
        <SelectPrimitive.Icon asChild>
          <ChevronDown className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        </SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          position="popper"
          sideOffset={4}
          className="z-(--z-popover) max-h-80 min-w-(--radix-select-trigger-width) overflow-hidden rounded-lg border border-border bg-elevated p-1 shadow-popover"
        >
          <SelectPrimitive.Viewport>
            {groups
              ? groups.map((g) => (
                  <SelectPrimitive.Group key={g.label}>
                    <SelectPrimitive.Label className="px-2 py-1.5 text-xs font-medium text-muted-foreground">{g.label}</SelectPrimitive.Label>
                    {g.options.map(renderItem)}
                  </SelectPrimitive.Group>
                ))
              : options.map(renderItem)}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}
