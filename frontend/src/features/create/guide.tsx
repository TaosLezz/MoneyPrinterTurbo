"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Check, X } from "lucide-react";

import { IconButton } from "@/components/ui/icon-button";
import { useHasMounted } from "@/hooks/use-has-mounted";
import { useT } from "@/i18n";
import { useCapabilities } from "@/lib/api/capabilities";
import { usePreferences } from "@/stores/preferences";
import { messages } from "./messages";

/**
 * The first three steps, in the page and not in a window over it. Shown until the first project
 * exists or the person closes it; `/?guide=1` (command palette, shortcuts) opens it again.
 */
export function Guide({ firstVisit, stockReady }: { firstVisit: boolean; stockReady: boolean }) {
  const t = useT(messages);
  const mounted = useHasMounted();
  const asked = useSearchParams().get("guide") === "1";
  const closed = usePreferences((state) => state.guideClosed);
  const setClosed = usePreferences((state) => state.setGuideClosed);
  // The saved choice is only known after hydration.
  const shown = mounted && (asked || (firstVisit && !closed));
  const tools = useCapabilities(shown);
  if (!shown) return null;

  const writer = tools.data?.some((item) => item.id === "writer" && item.state === "ready") ?? false;
  const steps = [
    { id: "writer", done: writer, title: t("guideWriter"), text: t(writer ? "guideWriterDone" : "guideWriterText"), href: "/settings/llm", link: t("guideWriterLink") },
    { id: "pictures", done: stockReady, title: t("guidePictures"), text: t(stockReady ? "guidePicturesDone" : "guidePicturesText"), href: "/settings/material", link: t("guidePicturesLink") },
    { id: "voice", done: true, title: t("guideVoice"), text: t("guideVoiceText"), href: "/voices", link: t("guideVoiceLink") },
  ];
  return (
    <section aria-labelledby="guide" className="space-y-3 border-y border-border py-5">
      <div className="flex items-center justify-between gap-3">
        <h3 id="guide" className="text-sm font-medium">{t("guideTitle")}</h3>
        <IconButton
          label={t("guideClose")}
          size="sm"
          onClick={() => {
            setClosed(true);
            if (asked) window.history.replaceState(null, "", window.location.pathname);
          }}
        >
          <X aria-hidden />
        </IconButton>
      </div>
      <ol className="grid gap-x-6 gap-y-4 sm:grid-cols-3">
        {steps.map((step, index) => (
          <li key={step.id} className="flex gap-3 text-sm sm:flex-col sm:gap-2">
            <span
              className="flex size-6 shrink-0 items-center justify-center rounded-full border border-border font-mono text-xs text-muted-foreground"
              aria-label={step.done ? t("guideDone", { step: index + 1 }) : undefined}
              role={step.done ? "img" : undefined}
            >
              {step.done ? <Check aria-hidden className="size-3.5 text-success" /> : index + 1}
            </span>
            <span className="min-w-0 space-y-1">
              <span className="block font-medium">{step.title}</span>
              <span className="block text-muted-foreground">
                {step.text}{" "}
                <Link href={step.href} className="text-accent">{step.link}</Link>
              </span>
            </span>
          </li>
        ))}
      </ol>
      <p className="text-sm text-muted-foreground">{t("guideLast")}</p>
    </section>
  );
}
