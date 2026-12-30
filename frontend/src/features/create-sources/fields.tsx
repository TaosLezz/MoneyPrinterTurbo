"use client";

import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { MultiSelect } from "@/components/ui/multi-select";
import { NumberField } from "@/components/ui/number-field";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/field";
import type { FieldOut, Params } from "./state";

export type FontOption = { value: string; label: string };

/** Turns the server's field description into a control. Labels, help and options all come from the catalogue. */
export function CatalogueField({
  field,
  value,
  onChange,
  disabled,
  fonts = [],
  idPrefix = "f",
}: {
  field: FieldOut;
  value: Params[string] | undefined;
  onChange: (value: Params[string]) => void;
  disabled?: boolean;
  fonts?: FontOption[];
  idPrefix?: string;
}) {
  const id = `${idPrefix}-${field.param}`;
  const hint = field.help || undefined;
  const label = field.label;

  switch (field.type) {
    case "choice": {
      const current = value === null || value === undefined ? "" : String(value);
      const options = (field.options ?? []).map((o) => ({
        value: String(o.value),
        label: o.label,
        description: o.hint || undefined,
        disabled: Boolean(o.disabled_reason),
      }));
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy }) => (
            <Select
              id={fid}
              aria-label={label}
              aria-describedby={describedBy}
              value={current}
              disabled={disabled}
              options={options}
              onValueChange={(next) => {
                const original = (field.options ?? []).find((o) => String(o.value) === next);
                onChange(original ? (original.value as Params[string]) : next);
              }}
            />
          )}
        </Field>
      );
    }
    case "multichoice": {
      const current = Array.isArray(value) ? value.map(String) : [];
      return (
        <MultiSelect
          id={id}
          label={label}
          options={(field.options ?? []).map((o) => ({ value: String(o.value), label: o.label }))}
          value={current}
          disabled={disabled}
          onValueChange={(next) => onChange(next)}
        />
      );
    }
    case "switch":
      return (
        <div className="flex items-center justify-between gap-4 py-1">
          <label htmlFor={id} className="text-sm text-secondary-foreground">
            {label}
            {hint ? <span className="block text-xs text-muted-foreground">{hint}</span> : null}
          </label>
          <Switch id={id} checked={Boolean(value)} disabled={disabled} onCheckedChange={(on) => onChange(on)} />
        </div>
      );
    case "number":
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy }) => (
            <NumberField
              id={fid}
              aria-describedby={describedBy}
              value={typeof value === "number" ? value : Number(field.default ?? 0)}
              min={field.min ?? undefined}
              max={field.max ?? undefined}
              step={field.step ?? 1}
              disabled={disabled}
              onValueChange={(next) => onChange(next)}
            />
          )}
        </Field>
      );
    case "slider": {
      const numeric = typeof value === "number" ? value : Number(field.default ?? 0);
      return (
        <Slider
          id={id}
          label={label}
          value={numeric}
          min={field.min ?? 0}
          max={field.max ?? 1}
          step={field.step ?? 0.05}
          disabled={disabled}
          onValueChange={(next) => onChange(next)}
        />
      );
    }
    case "color": {
      const current = typeof value === "string" && value ? value : "#FFFFFF";
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy }) => (
            <div className="flex items-center gap-2">
              <input
                id={fid}
                aria-describedby={describedBy}
                type="color"
                value={/^#[0-9a-fA-F]{6}$/.test(current) ? current : "#ffffff"}
                disabled={disabled}
                onChange={(e) => onChange(e.target.value.toUpperCase())}
                className="h-9 w-12 cursor-pointer rounded-md border border-border bg-transparent p-1"
              />
              <span className="text-sm text-muted-foreground">{current}</span>
            </div>
          )}
        </Field>
      );
    }
    case "font": {
      const current = typeof value === "string" ? value : "";
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy }) => (
            <Select
              id={fid}
              aria-describedby={describedBy}
              value={current}
              disabled={disabled}
              options={fonts.map((f) => ({ value: f.value, label: f.label }))}
              onValueChange={(next) => onChange(next)}
            />
          )}
        </Field>
      );
    }
    case "textarea":
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy, invalid }) => (
            <Textarea
              id={fid}
              aria-describedby={describedBy}
              invalid={invalid}
              value={typeof value === "string" ? value : ""}
              disabled={disabled}
              onChange={(e) => onChange(e.target.value)}
            />
          )}
        </Field>
      );
    case "text":
      return (
        <Field id={id} label={label} hint={hint}>
          {({ id: fid, describedBy, invalid }) => (
            <Input
              id={fid}
              aria-describedby={describedBy}
              invalid={invalid}
              value={typeof value === "string" ? value : ""}
              disabled={disabled}
              onChange={(e) => onChange(e.target.value)}
            />
          )}
        </Field>
      );
    default:
      // "voice", "file", "files" have their own steps (voice picker, uploads).
      return null;
  }
}
