"use client";
import { useRouter } from "next/navigation";

import { Page } from "@/components/layout/page";
import { useT } from "@/i18n";
import { BatchView } from "./detail";
import { BatchForm, EarlierBatches } from "./form";
import { messages } from "./messages";
import type { BatchPrefill } from "./prefill";

/** /create/batch: the form and earlier batches; /create/batch?id=… one batch, video by video. */
export function BatchPage({ id, prefill }: { id?: string; prefill?: BatchPrefill }) {
  const t = useT(messages);
  const router = useRouter();
  if (id) {
    return (
      <Page width="wide" intro={t("intro")}>
        <BatchView id={id} />
      </Page>
    );
  }
  return (
    <BatchForm
      prefill={prefill}
      onCreated={(batchId) => router.push(`/create/batch?id=${batchId}`)}
      earlier={(
        <section className="flex flex-col gap-3 border-t border-border pt-6">
          <h2 className="text-sm font-medium">{t("earlier")}</h2>
          <EarlierBatches />
        </section>
      )}
    />
  );
}
