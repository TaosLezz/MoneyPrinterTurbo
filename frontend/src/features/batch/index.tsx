"use client";
import { useRouter } from "next/navigation";

import { Page } from "@/components/layout/page";
import { useT } from "@/i18n";
import { BatchView } from "./detail";
import { BatchForm, EarlierBatches } from "./form";
import { messages } from "./messages";

/** /create/batch: the form and earlier batches; /create/batch?id=… one batch, video by video. */
export function BatchPage({ id }: { id?: string }) {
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
    <Page width="form" intro={t("intro")}>
      <BatchForm onCreated={(batchId) => router.push(`/create/batch?id=${batchId}`)} />
      <section className="flex flex-col gap-3 pt-4">
        <h2 className="text-sm font-medium">{t("earlier")}</h2>
        <EarlierBatches />
      </section>
    </Page>
  );
}
