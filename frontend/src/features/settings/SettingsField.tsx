"use client";
import { Button, Checkbox, Field, Input, SecretField, Select, Switch } from "@/components/ui";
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
  /** Positions of the saved key list marked for removal (not yet saved). */
  removed?: number[];
  onToggleRemove?: (index: number) => void;
};

const PLATFORM_LABELS: Record<string, string> = { tiktok: "TikTok", instagram: "Instagram", youtube: "YouTube" };

/** One field. Secrets are never shown in full; every edit is a draft until the form is saved. */
export function SettingsField({ field, value, secret, list, draft, dirty, onChange, onClear, onRevert, removed = [], onToggleRemove }: FieldProps) {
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
            labels={{ notSet: "", replace: t("changeKey"), clear: t("clearKey"), save: t("useKey"), cancel: t("cancel"), placeholder: t("pasteKey") }}
            onSave={(v) => onChange(v)}
            onClear={onClear}
          />
        )}
      </Field>
    );
  }

  if (field.type === "secret_list") {
    const text = Array.isArray(draft) ? (draft as string[]).join("\n") : typeof draft === "string" ? draft : "";
    const replacing = dirty && Array.isArray(draft);
    return (
      <Field id={id} label={field.label} hint={replacing ? t("newKeyWaiting") : t("keyListHint")}>
        {() => (
          <div className="flex flex-col gap-3">
            {list.count > 0 && !replacing ? (
              <ul className="flex flex-col divide-y divide-border rounded-md border border-border" aria-label={field.label}>
                {list.items.map((masked, i) => {
                  const gone = removed.includes(i);
                  return (
                    <li key={`${i}-${masked}`} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                      <span className={`font-mono tabular-nums ${gone ? "text-muted-foreground line-through" : ""}`}>
                        {t("keyN", { n: i + 1 })} · {masked}
                      </span>
                      <span className="flex items-center gap-3">
                        {gone ? <span className="text-xs text-warning">{t("keyRemoving")}</span> : null}
                        {onToggleRemove ? (
                          <Button size="sm" variant="ghost" onClick={() => onToggleRemove(i)}>
                            {gone ? t("undoRemove") : t("removeKey")}
                          </Button>
                        ) : null}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : null}
            {list.count === 0 && !replacing ? <span className="text-xs text-muted-foreground">{t("notSet")}</span> : null}
            <details className="group">
              <summary className="cursor-pointer text-sm text-secondary-foreground hover:text-foreground">
                {list.count > 0 ? t("keyListReplace") : t("keyListAdd")}
              </summary>
              <div className="mt-2 flex flex-col gap-2">
                <textarea id={id} value={replacing ? text : ""} placeholder={t("pasteKeys")} rows={3}
                  aria-describedby={`${id}-help`}
                  onChange={(e) => onChange(e.target.value.split("\n").map((s) => s.trim()).filter(Boolean))}
                  className="w-full rounded-md border border-input-border bg-background px-3 py-2 font-mono text-sm" />
                <p id={`${id}-help`} className="text-xs text-muted-foreground">{t("keyListReplaceHint")}</p>
                {replacing ? <button type="button" className="self-start text-xs underline" onClick={onRevert}>{t("cancel")}</button> : null}
              </div>
            </details>
            {list.count > 0 && !replacing ? <button type="button" className="self-start text-xs underline text-muted-foreground" onClick={onClear}>{t("clearAllKeys")}</button> : null}
          </div>
        )}
      </Field>
    );
  }

  if (field.type === "multi") {
    const chosen = Array.isArray(dirty ? draft : value) ? ((dirty ? draft : value) as string[]) : [];
    const toggleOption = (option: string) => {
      const next = chosen.includes(option) ? chosen.filter((o) => o !== option) : [...chosen, option];
      onChange(next);
    };
    return (
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">{field.label}</legend>
        {field.help ? <p className="-mt-1 mb-1 text-xs text-muted-foreground">{field.help}</p> : null}
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          {field.options.map((option) => (
            <label key={option} className="flex min-h-9 items-center gap-2 text-sm">
              <Checkbox checked={chosen.includes(option)} onCheckedChange={() => toggleOption(option)} />
              <span>{PLATFORM_LABELS[option] ?? option}</span>
            </label>
          ))}
        </div>
        {chosen.length === 0 ? <p className="text-xs text-warning">{t("multiNone")}</p> : null}
      </fieldset>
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

  if (field.type === "choice" || field.type === "int_choice") {
    // unset_ok: the first choice is "Mặc định": picking it sends null, which removes the key (never writes a value).
    // A value from the file that is not in the list stays shown and selectable; opening the page writes nothing.
    const raw = dirty ? draft : value;
    const fromFile = raw === null || raw === undefined ? "" : String(raw);
    const listed = field.options.map((o) => String(o));
    const extra = fromFile !== "" && !listed.includes(fromFile) ? [fromFile] : [];
    const DEFAULT = "__default__"; // Radix Select cannot take "" as an item value
    const choices = [...(field.unset_ok ? [DEFAULT] : []), ...listed, ...extra];
    return (
      <Field id={id} label={field.label} hint={hint} required={field.required}>
        {({ invalid }) => (
          <Select id={id} value={fromFile === "" && field.unset_ok ? DEFAULT : fromFile} invalid={invalid}
            onValueChange={(v) => onChange(v === DEFAULT ? null : field.type === "int_choice" ? Number(v) : v)}
            options={choices.map((o) => ({ value: o, label: o === DEFAULT ? t("defaultChoice") : (field.option_labels?.[o] ?? o) }))}
            placeholder={t("fieldChoose")} />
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

  if (field.type === "text_list") {
    // Shown as "a, b, c". While typing the raw text is the draft; the server splits it on save.
    const raw = dirty ? draft : value;
    const text = Array.isArray(raw) ? (raw as string[]).join(", ") : typeof raw === "string" ? raw : "";
    return (
      <Field id={id} label={field.label} hint={hint ?? t("listCommaHint")} required={field.required}>
        {({ invalid, describedBy }) => (
          <Input id={id} invalid={invalid} aria-describedby={describedBy} placeholder={placeholder} value={text}
            onChange={(e) => onChange(e.target.value)} />
        )}
      </Field>
    );
  }

  const current = String((dirty ? draft : value) ?? "");
  return (
    <Field id={id} label={field.label} hint={hint} required={field.required}>
      {({ invalid, describedBy }) => (
        <Input id={id}  invalid={invalid} aria-describedby={describedBy}
          placeholder={placeholder} value={current} onChange={(e) => onChange(e.target.value)} />
      )}
    </Field>
  );
}
