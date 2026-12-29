"use client";
import { Field, Input, SecretField, Select, Switch } from "@/components/ui";
import { useT } from "@/i18n";

import { messages } from "./messages";
import type { FieldOut, SecretList, SecretValue } from "./types";

export type FieldProps = {
  field: FieldOut;
  /** Server value (secrets reduced to set/masked). */
  value: unknown;
  secret: SecretValue;
  list: SecretList;
  /** The draft value if the user changed this field. */
  draft: unknown;
  dirty: boolean;
  onChange: (value: unknown) => void;
  onClear: () => void;
  onRevert: () => void;
};

/** One field. Secrets are never shown in full; every edit is a draft until the form is saved. */
export function SettingsField({ field, value, secret, list, draft, dirty, onChange, onClear, onRevert }: FieldProps) {
  const t = useT(messages);
  const id = `setting-${field.path.replace(/\./g, "-")}`;
  const hint = dirty && field.type !== "secret" ? t("editedHint") : field.help || undefined;
  const placeholder = field.placeholder ? t("defaultValue", { value: field.placeholder }) : undefined;

  if (field.type === "secret") {
    return (
      <Field id={id} label={field.label} hint={dirty ? t("newKeyWaiting") : field.help || undefined} required={field.required}>
        {() => (
          <SecretField
            id={id}
            maskedValue={secret.set && !dirty ? secret.masked : null}
            labels={{ notSet: t("notSet"), replace: t("changeKey"), clear: t("clearKey"), save: t("useKey"), cancel: t("cancel"), placeholder: t("pasteKey") }}
            onSave={(v) => onChange(v)}
            onClear={onClear}
          />
        )}
      </Field>
    );
  }

  if (field.type === "secret_list") {
    const text = Array.isArray(draft) ? (draft as string[]).join("\n") : typeof draft === "string" ? draft : "";
    return (
      <Field id={id} label={field.label} hint={dirty ? t("newKeyWaiting") : t("keyListHint")}>
        {() => (
          <div className="flex flex-col gap-2">
            <span className="text-xs text-muted-foreground">{list.count > 0 && !dirty ? t("keysSaved", { count: list.count }) : t("notSet")}</span>
            <textarea id={id} value={dirty ? text : ""} placeholder={t("pasteKeys")} rows={3}
              onChange={(e) => onChange(e.target.value.split("\n").map((s) => s.trim()).filter(Boolean))}
              className="w-full rounded-md border border-input-border bg-background px-3 py-2 font-mono text-sm" />
            <div className="flex gap-3 text-xs">
              {dirty ? <button type="button" className="underline" onClick={onRevert}>{t("cancel")}</button> : null}
              {list.count > 0 && !dirty ? <button type="button" className="underline" onClick={onClear}>{t("clearKey")}</button> : null}
            </div>
          </div>
        )}
      </Field>
    );
  }

  if (field.type === "switch") {
    const checked = (dirty ? draft : value) === true;
    return (
      <Field id={id} label={field.label} hint={field.help || undefined}>
        {() => (
          <div className="flex items-center gap-3">
            <Switch id={id} checked={checked} onCheckedChange={(v) => onChange(v)} />
            <span className="text-sm text-secondary-foreground">{checked ? t("fieldOn") : t("fieldOff")}</span>
          </div>
        )}
      </Field>
    );
  }

  if (field.type === "choice") {
    const current = String((dirty ? draft : value) ?? field.default ?? "");
    return (
      <Field id={id} label={field.label} hint={hint} required={field.required}>
        {({ invalid }) => (
          <Select id={id} value={current} onValueChange={(v) => onChange(v)} invalid={invalid}
            options={field.options.map((o) => ({ value: o, label: o }))} placeholder={t("fieldChoose")} />
        )}
      </Field>
    );
  }

  if (field.type === "number") {
    const current = String((dirty ? draft : value) ?? "");
    return (
      <Field id={id} label={field.label} hint={hint}>
        {({ invalid }) => (
          <Input id={id} type="number" inputMode="numeric" mono invalid={invalid} value={current} placeholder={placeholder}
            min={field.min ?? undefined} max={field.max ?? undefined}
            onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />
        )}
      </Field>
    );
  }

  const current = String((dirty ? draft : value) ?? "");
  return (
    <Field id={id} label={field.label} hint={hint} required={field.required}>
      {({ invalid, describedBy }) => (
        <Input id={id} mono={field.type === "url" || field.type === "model"} invalid={invalid} aria-describedby={describedBy}
          placeholder={placeholder} value={current} onChange={(e) => onChange(e.target.value)} />
      )}
    </Field>
  );
}
