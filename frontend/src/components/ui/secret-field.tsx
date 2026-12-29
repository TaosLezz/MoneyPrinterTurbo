"use client";
import * as React from "react";
import { Eye, EyeOff } from "lucide-react";
import { Button } from "./button";
import { Input } from "./input";
import { Badge } from "./badge";
import { translate, useT } from "@/i18n";
import { uiMessages } from "./messages";

export type SecretFieldLabels = {
  notSet: string;
  saved: string;
  replace: string;
  clear: string;
  save: string;
  cancel: string;
  placeholder: string;
  show: string;
  hide: string;
};

/** Vietnamese defaults; the field itself follows the interface language. */
export const DEFAULT_SECRET_LABELS: SecretFieldLabels = secretLabels(translate(uiMessages, "vi"));

function secretLabels(t: ReturnType<typeof translate<keyof typeof uiMessages.vi>>): SecretFieldLabels {
  return {
    notSet: t("secretNotSet"),
    saved: t("secretSaved"),
    replace: t("secretReplace"),
    clear: t("secretClear"),
    save: t("secretSave"),
    cancel: t("cancel"),
    placeholder: t("secretPlaceholder"),
    show: t("secretShow"),
    hide: t("secretHide"),
  };
}

export type SecretFieldProps = {
  id: string;
  /** Masked form from the server, e.g. "sk-…abcd". null/undefined = not set. */
  maskedValue?: string | null;
  labels?: Partial<SecretFieldLabels>;
  disabled?: boolean;
  /** Called with the raw value once. The field forgets it right after. */
  onSave: (value: string) => void | Promise<void>;
  onClear: () => void | Promise<void>;
  busy?: boolean;
  invalid?: boolean;
  "aria-describedby"?: string;
};

/**
 * Secret value field. The raw value is never displayed once saved; the server gives a masked form.
 * States: chưa có (not set), đã lưu (saved, masked), đang thay (replacing: input open).
 * Replace and clear are separate actions. The typed value is cleared from memory after save.
 */
export function SecretField({ id, maskedValue, labels, disabled, onSave, onClear, busy = false, invalid, ...aria }: SecretFieldProps) {
  const t = useT(uiMessages);
  const L = { ...secretLabels(t), ...labels };
  const saved = Boolean(maskedValue);
  const [replacing, setReplacing] = React.useState(false);
  const [draft, setDraft] = React.useState("");
  const [reveal, setReveal] = React.useState(false);
  const editing = !saved || replacing;

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const value = draft.trim();
    if (!value || busy) return;
    setDraft("");
    setReveal(false);
    await onSave(value);
    setReplacing(false);
  };

  const cancel = () => {
    setDraft("");
    setReveal(false);
    setReplacing(false);
  };

  if (!editing) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="success">{L.saved}</Badge>
        <span id={id} className="font-mono text-sm tabular-nums text-secondary-foreground" {...aria}>
          {maskedValue}
        </span>
        <div className="ml-auto flex gap-2">
          <Button size="sm" variant="secondary" disabled={disabled || busy} onClick={() => setReplacing(true)}>
            {L.replace}
          </Button>
          <Button size="sm" variant="ghost" disabled={disabled || busy} onClick={() => void onClear()} loading={busy}>
            {L.clear}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {saved ? <Badge tone="warning">{t("secretReplacing")}</Badge> : L.notSet ? <Badge>{L.notSet}</Badge> : null}
        <div className="relative min-w-0 flex-1">
          <Input
            id={id}
            type={reveal ? "text" : "password"}
            mono
            autoComplete="off"
            spellCheck={false}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={L.placeholder}
            disabled={disabled || busy}
            invalid={invalid}
            aria-describedby={aria["aria-describedby"]}
            className="pr-10"
          />
          <button
            type="button"
            aria-label={reveal ? L.hide : L.show}
            onClick={() => setReveal((v) => !v)}
            className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-muted-foreground hover:text-foreground"
          >
            {reveal ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
          </button>
        </div>
      </div>
      <div className="flex justify-end gap-2">
        {replacing ? (
          <Button size="sm" variant="ghost" onClick={cancel}>
            {L.cancel}
          </Button>
        ) : null}
        <Button type="submit" size="sm" variant="primary" disabled={!draft.trim() || disabled} loading={busy}>
          {L.save}
        </Button>
      </div>
    </form>
  );
}
