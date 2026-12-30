"use client";

import Link from "next/link";
import { useId } from "react";

import { Checkbox, Field, Input, NumberField, SegmentedControl, Select } from "@/components/ui";
import { useT } from "@/i18n";
import type { CharacterChoice, Readiness } from "./api";
import { messages } from "./messages";
import {
  BUDGET_MAX,
  COUNT_MAX,
  COUNT_MIN,
  SECONDS_MAX,
  SECONDS_MIN,
  SECONDS_STEP,
  TOPIC_MAX,
  type CreativeForm,
  type FormErrors,
  type Ratio,
} from "./logic";

export function FormFields({
  form,
  errors,
  patch,
  readiness,
  characters,
  disabled,
}: {
  form: CreativeForm;
  errors: FormErrors;
  patch: (next: Partial<CreativeForm>) => void;
  readiness: Readiness | undefined;
  characters: CharacterChoice[];
  disabled: boolean;
}) {
  const t = useT(messages);
  const ids = { topic: "creative-topic", count: useId(), seconds: useId(), style: useId(), budget: useId(), voice: useId() };
  const paid = readiness?.paid ?? [];

  return (
    <div className="flex flex-col gap-6">
      <Field id={ids.topic} label={t("topic")} error={errors.topic} required>
        <Input
          className="max-sm:h-10"
          id={ids.topic}
          value={form.topic}
          onChange={(event) => patch({ topic: event.target.value })}
          placeholder={t("topicPlaceholder")}
          maxLength={TOPIC_MAX}
          invalid={Boolean(errors.topic)}
          disabled={disabled}
          autoFocus
        />
      </Field>

      <div className="grid gap-6 sm:grid-cols-2">
        <Field id={ids.count} label={t("count")} hint={t("countHelp")} error={errors.count}>
          <NumberField
            id={ids.count}
            value={form.count}
            onValueChange={(value) => patch({ count: value ?? form.count })}
            min={COUNT_MIN}
            max={COUNT_MAX}
            step={1}
            disabled={disabled}
            invalid={Boolean(errors.count)}
          />
        </Field>
        <Field id={ids.seconds} label={t("seconds")} error={errors.seconds}>
          <NumberField
            id={ids.seconds}
            value={form.seconds}
            onValueChange={(value) => patch({ seconds: value ?? form.seconds })}
            min={SECONDS_MIN}
            max={SECONDS_MAX}
            step={SECONDS_STEP}
            unit={t("secondsUnit")}
            disabled={disabled}
            invalid={Boolean(errors.seconds)}
          />
        </Field>
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium">{t("ratio")}</span>
        {/* Radix keeps a hidden radio input per option, placed outside the row; it is never focused, so it is hidden here. */}
        <div className="relative [&_input[aria-hidden=true]]:hidden">
        <SegmentedControl
          label={t("ratio")}
          value={form.aspectRatio}
          onValueChange={(value) => patch({ aspectRatio: value as Ratio })}
          disabled={disabled}
          options={[
            { value: "9:16", label: t("ratioVertical") },
            { value: "16:9", label: t("ratioHorizontal") },
            { value: "1:1", label: t("ratioSquare") },
          ]}
        />
        </div>
      </div>

      <Field id={ids.voice} label={t("voiceLabel")} hint={t("voiceHelp")}>
        <Select
          id={ids.voice}
          value={form.characterId || "__default__"}
          onValueChange={(value) => patch({ characterId: value === "__default__" ? "" : value })}
          disabled={disabled}
          options={[
            { value: "__default__", label: t("madeVoiceDefault") },
            ...characters.map((c) => ({ value: c.id, label: c.name, disabled: !c.voice_id, description: c.voice_id ? undefined : t("voiceMissing") })),
          ]}
        />
        {characters.some((c) => !c.voice_id) ? (
          <Link className="mt-2 inline-block text-sm text-accent underline-offset-4 hover:underline" href="/characters">
            {t("voiceAddLink")}
          </Link>
        ) : null}
      </Field>

      <Field id={ids.style} label={t("style")}>
        <Input
          className="max-sm:h-10"
          id={ids.style}
          value={form.style}
          onChange={(event) => patch({ style: event.target.value })}
          placeholder={t("stylePlaceholder")}
          maxLength={200}
          disabled={disabled}
        />
      </Field>

      <div className="flex flex-col gap-1">
        <label className="flex items-start gap-3">
          <Checkbox checked={form.build} onCheckedChange={(value) => patch({ build: value === true })} disabled={disabled} />
          <span className="flex flex-col">
            <span className="text-sm font-medium">{t("buildNow")}</span>
            <span className="text-sm text-muted-foreground">{t("buildNowHelp")}</span>
          </span>
        </label>
      </div>

      {readiness?.ready && paid.length > 0 ? (
        <div className="flex flex-col gap-4 border-t border-border pt-6">
          <Field id={ids.budget} label={t("budget")} hint={t("budgetHelp")} error={errors.budgetUsd}>
            <NumberField
              id={ids.budget}
              value={form.budgetUsd}
              onValueChange={(value) => patch({ budgetUsd: value ?? 0 })}
              min={0}
              max={BUDGET_MAX}
              step={0.5}
              precision={2}
              unit={t("budgetUnit")}
              disabled={disabled}
              invalid={Boolean(errors.budgetUsd)}
            />
          </Field>
          {form.budgetUsd > 0 ? (
            <div className="flex flex-col gap-3">
              {paid.map((name) => (
                <PriceRow key={name} name={name} form={form} patch={patch} disabled={disabled} unitLabel={t("priceUnit")} readLabel={t("priceRead")} writeLabel={t("priceWrite")} />
              ))}
              {errors.prices ? <p className="text-sm text-danger">{errors.prices}</p> : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function PriceRow({
  name,
  form,
  patch,
  disabled,
  unitLabel,
  readLabel,
  writeLabel,
}: {
  name: string;
  form: CreativeForm;
  patch: (next: Partial<CreativeForm>) => void;
  disabled: boolean;
  unitLabel: string;
  readLabel: string;
  writeLabel: string;
}) {
  const current = form.prices[name] ?? { read: 0, write: 0 };
  const setPrice = (key: "read" | "write", value: number | null) =>
    patch({ prices: { ...form.prices, [name]: { ...current, [key]: value ?? 0 } } });
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="text-sm font-medium">{name}</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id={`${name}-read`} label={readLabel} hint={unitLabel}>
          <NumberField id={`${name}-read`} value={current.read} onValueChange={(v) => setPrice("read", v)} min={0} max={1000} step={0.01} precision={2} disabled={disabled} />
        </Field>
        <Field id={`${name}-write`} label={writeLabel} hint={unitLabel}>
          <NumberField id={`${name}-write`} value={current.write} onValueChange={(v) => setPrice("write", v)} min={0} max={1000} step={0.01} precision={2} disabled={disabled} />
        </Field>
      </div>
    </fieldset>
  );
}
