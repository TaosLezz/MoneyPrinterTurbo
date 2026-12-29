"use client";

import { useState } from "react";
import { Clapperboard } from "lucide-react";

import { Button, InlineAlert } from "@/components/ui";
import { Page } from "@/components/layout/page";
import { asApiError } from "@/lib/api/errors";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useT } from "@/i18n";
import { useCallEstimate, useStartRequest, useWriters } from "./api";
import { FormFields } from "./form";
import { messages } from "./messages";
import { RequestsList } from "./requests";
import { DEFAULT_FORM, RATIOS, buildRequestBody, callsText, validateForm, type CreativeForm } from "./logic";

const DRAFT_VERSION = 1;

function isCreativeForm(value: unknown): value is CreativeForm {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.topic === "string" &&
    typeof v.count === "number" &&
    typeof v.seconds === "number" &&
    typeof v.style === "string" &&
    typeof v.build === "boolean" &&
    typeof v.budgetUsd === "number" &&
    RATIOS.includes(v.aspectRatio as (typeof RATIOS)[number]) &&
    typeof v.prices === "object" &&
    v.prices !== null
  );
}

export function TopicTab() {
  const t = useT(messages);
  const draft = useLocalDraft<CreativeForm>({
    key: "creative.form",
    version: DRAFT_VERSION,
    initial: DEFAULT_FORM,
    validate: isCreativeForm,
  });
  const form = draft.value;
  const patch = (next: Partial<CreativeForm>) => draft.set((current) => ({ ...current, ...next }));

  const writers = useWriters();
  const readiness = writers.data;
  const paid = readiness?.paid ?? [];
  const estimate = useCallEstimate(form.count, readiness?.ready === true);

  // Consent is per run: kept in component state, never in the draft or storage.
  const [consent, setConsent] = useState(false);
  const [touched, setTouched] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const start = useStartRequest();

  const errors = validateForm(form, paid, consent);
  const hasErrors = Object.keys(errors).length > 0;
  const estimateText = estimate.data ? callsText(estimate.data.minimum, estimate.data.maximum) : null;

  const submit = () => {
    setTouched(true);
    setNotice(null);
    setProblem(null);
    if (hasErrors || readiness?.ready !== true) return;
    start.mutate(buildRequestBody(form, paid, consent), {
      onSuccess: () => {
        setNotice(t("started"));
        setConsent(false);
      },
      onError: (error) => setProblem(asApiError(error).message || t("startFailed")),
    });
  };

  const disabled = start.isPending || readiness?.ready !== true;

  return (
    <Page width="form" intro={t("intro")}>
      <div className="flex flex-col gap-6">
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="flex flex-col gap-6"
        >
          <FormFields
            form={form}
            errors={touched ? errors : {}}
            patch={patch}
            readiness={readiness}
            estimateText={estimateText}
            consent={consent}
            onConsent={setConsent}
            disabled={disabled}
          />
          {notice ? <InlineAlert tone="success">{notice}</InlineAlert> : null}
          {problem ? <InlineAlert tone="danger">{problem}</InlineAlert> : null}
          <div className="flex justify-end">
            <Button type="submit" icon={<Clapperboard />} loading={start.isPending} disabled={disabled}>
              {form.build ? t("submitBuild") : t("submit")}
            </Button>
          </div>
        </form>
      </div>

      <section aria-labelledby="creative-requests" className="flex flex-col gap-3">
        <h2 id="creative-requests" className="text-sm font-medium">{t("requestsTitle")}</h2>
        <RequestsList />
      </section>
    </Page>
  );
}
