"use client";

import Link from "next/link";
import { useId } from "react";

import { Checkbox, Field, Input, NumberField, SegmentedControl, Skeleton } from "@/components/ui";
import { useT } from "@/i18n";
import type { Readiness } from "./api";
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
  estimateText,
  consent,
  onConsent,
  disabled,
}: {
  form: CreativeForm;
  errors: FormErrors;
  patch: (next: Partial<CreativeForm>) => void;
  readiness: Readiness | undefined;
  estimateText: string | null;
  consent: boolean;
  onConsent: (value: boolean) => void;
  disabled: boolean;
}) {
  const t = useT(messages);
  const ids = { topic: useId(), count: useId(), seconds: useId(), style: useId(), budget: useId() };
  const paid = readiness?.paid ?? [];
  const paidWriterNames = paid.join(", ");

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
        <div className="relative overflow-hidden p-1 [&_input[aria-hidden=true]]:hidden">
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

      <WriterBlock readiness={readiness} estimateText={estimateText} />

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
          <label className="flex items-start gap-3">
            <Checkbox checked={consent} onCheckedChange={(value) => onConsent(value === true)} disabled={disabled} aria-describedby={`${ids.budget}-consent`} />
            <span className="flex flex-col">
              <span className="text-sm font-medium">{t("consent", { provider: paidWriterNames })}</span>
              <span id={`${ids.budget}-consent`} className="text-sm text-muted-foreground">{t("consentHelp")}</span>
              {errors.consent ? <span className="text-sm text-danger">{errors.consent}</span> : null}
            </span>
          </label>
        </div>
      ) : null}
    </div>
  );
}

/** One place for the writer answer: ready (with what it costs in calls) or what is missing, once. */
function WriterBlock({ readiness, estimateText }: { readiness: Readiness | undefined; estimateText: string | null }) {
  const t = useT(messages);
  if (!readiness) return <Skeleton className="h-16 w-full" />;
  if (!readiness.ready) {
    return (
      <div className="flex flex-col gap-2 border-l-2 border-warning pl-4">
        <p className="text-sm font-medium">{t("missingTitle")}</p>
        <p className="text-sm text-muted-foreground">{readiness.missing}</p>
        <Link href="/settings/llm" className="inline-flex min-h-10 w-fit items-center text-sm text-accent underline-offset-4 hover:underline">
          {t("missingAction")}
        </Link>
      </div>
    );
  }
  const paidNow = readiness.paid.length > 0;
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p className="font-medium">{t("writerReady")}</p>
      <p className="text-muted-foreground">{paidNow ? `${t("writerPaid")}: ${readiness.paid.join(", ")}` : t("writerFree")}</p>
      {estimateText ? <p className="font-mono tabular-nums text-muted-foreground">{estimateText}</p> : null}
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
