"use client";

import { useEffect, useState } from "react";
import { Clapperboard } from "lucide-react";

import { Button, Checkbox, InlineAlert } from "@/components/ui";
import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import { asApiError } from "@/lib/api/errors";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useT } from "@/i18n";
import { logicMessages } from "./messages.logic";
import { useCallEstimate, useCharacterChoices, useStartRequest, useWriters } from "./api";
import { FormFields } from "./form";
import { messages } from "./messages";
import { RequestsList } from "./requests";
import { SeriesSection } from "./series";
import { KitsDisclosure } from "./kits";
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
    v.prices !== null &&
    (v.characterId === undefined || typeof v.characterId === "string")
  );
}

export function TopicTab({ presetTopic = null }: { presetTopic?: string | null }) {
  const t = useT(messages);
  const lt = useT(logicMessages);
  const draft = useLocalDraft<CreativeForm>({
    key: "creative.form",
    version: DRAFT_VERSION,
    initial: DEFAULT_FORM,
    validate: isCreativeForm,
  });
  const form = draft.value;
  const patch = (next: Partial<CreativeForm>) => draft.set((current) => ({ ...current, ...next }));

  // A topic in the link replaces the draft's topic each time the link changes (for example from a
  // "Viết phim" button elsewhere); the rest of the draft stays as it was.
  useEffect(() => {
    if (presetTopic && presetTopic.trim()) patch({ topic: presetTopic.trim().slice(0, 300) });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [presetTopic]);

  const writers = useWriters();
  const characters = useCharacterChoices();
  const readiness = writers.data;
  const paid = readiness?.paid ?? [];
  const estimate = useCallEstimate(form.count, readiness?.ready === true);

  // Consent is per run: kept in component state, never in the draft or storage.
  const [consent, setConsent] = useState(false);
  const [touched, setTouched] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const start = useStartRequest();

  const errors = validateForm(form, paid, consent, lt);
  const hasErrors = Object.keys(errors).length > 0;
  const estimateText = estimate.data ? callsText(estimate.data.minimum, estimate.data.maximum, lt) : null;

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

  // Fields stay usable while the writer is missing; only the start button and a running start wait.
  const disabled = start.isPending;
  const canStart = !start.isPending && readiness?.ready === true;
  const voiceName = form.characterId ? characters.data?.find((c) => c.id === form.characterId)?.name : null;
  const ratioLabel = { "9:16": t("ratioVertical"), "16:9": t("ratioHorizontal"), "1:1": t("ratioSquare") }[form.aspectRatio];
  const made = [
    form.topic.trim() ? t("madeTopic", { topic: form.topic.trim() }) : null,
    t("madeCount", { count: form.count }),
    t("madeLength", { seconds: form.seconds }),
    t("madeRatio", { ratio: ratioLabel }),
    t("madeVoice", { voice: voiceName || t("madeVoiceDefault") }),
  ].filter((line): line is string => line !== null);
  const missing: MissingItem[] = [];
  if (!form.topic.trim()) {
    missing.push({ id: "topic", text: t("missingTopic"), onSelect: () => document.getElementById("creative-topic")?.focus() });
  }
  if (readiness && !readiness.ready) {
    missing.push({ id: "writer", text: readiness.missing, href: "/settings/llm" });
  }
  const needsConsent = readiness?.ready === true && paid.length > 0 && form.budgetUsd > 0;
  const consentBox = needsConsent ? (
    <label className="flex items-start gap-3">
      <Checkbox checked={consent} onCheckedChange={(value) => setConsent(value === true)} disabled={disabled} aria-describedby="creative-consent-help" />
      <span className="flex flex-col">
        <span className="text-sm font-medium">{t("consent", { provider: paid.join(", ") })}</span>
        <span id="creative-consent-help" className="text-sm text-muted-foreground">{t("consentHelp")}</span>
        {touched && errors.consent ? <span className="text-sm text-danger">{errors.consent}</span> : null}
      </span>
    </label>
  ) : null;

  return (
    <div className="flex flex-col gap-10">
      <div>
        <CreateFrame
          intro={t("intro")}
          made={made}
          missing={missing}
          consent={consentBox}
          note={estimateText ? <span className="font-mono tabular-nums">{estimateText}</span> : undefined}
          action={
            <Button type="button" icon={<Clapperboard />} loading={start.isPending} disabled={!canStart} onClick={submit}>
              {form.build ? t("submitBuild") : t("submit")}
            </Button>
          }
          alerts={
            <>
              {notice ? <InlineAlert tone="success">{notice}</InlineAlert> : null}
              {problem ? <InlineAlert tone="danger">{problem}</InlineAlert> : null}
            </>
          }
        >
          <FormFields
            form={form}
            errors={touched ? errors : {}}
            patch={patch}
            readiness={readiness}
            characters={characters.data ?? []}
            disabled={disabled}
          />
          <div className="mt-8 border-t border-border pt-6">
        <section aria-labelledby="creative-requests" className="flex flex-col gap-3">
          <h2 id="creative-requests" className="text-sm font-medium">{t("requestsTitle")}</h2>
          <RequestsList />
        </section>
          </div>
          <div className="mt-8 border-t border-border pt-6">
            <SeriesSection />
          </div>
          <div className="mt-8 border-t border-border pt-6">
            <KitsDisclosure />
          </div>
        </CreateFrame>
      </div>

    </div>
  );
}
