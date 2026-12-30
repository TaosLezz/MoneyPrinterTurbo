"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "@/components/ui/button";
import { messages as homeMessages } from "@/features/create/messages";
import { useT } from "@/i18n";
import { messages } from "./messages";

const steps = [
  { path: "/settings/llm", text: "writer" },
  { path: "/settings/material", text: "pictures" },
  { path: "/settings/tts", text: "voice" },
  { path: "/", text: "create" },
] as const;
const seen = "mpt.tour.seen";

export function Tour() {
  const t = useT(messages);
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  const replay = params.get("guide") === "1";
  const index = Number(params.get("tour")) - 1;
  const step = steps[index];
  const [guide, setGuide] = useState<HTMLElement | null>(null);

  useEffect(() => {
    if (path !== "/" || step) return;
    try {
      if (!replay && localStorage.getItem(seen)) return;
    } catch { /* Storage is optional. */ }
    const find = () => setGuide(document.getElementById("guide")?.closest("section") ?? null);
    const observer = new MutationObserver(find);
    observer.observe(document.body, { childList: true, subtree: true });
    find();
    return () => observer.disconnect();
  }, [path, replay, step]);

  function go(n: number) {
    router.replace(`${steps[n].path}?tour=${n + 1}`);
  }

  if (step?.path === path) return <Step key={index} index={index} go={go} />;
  if (path !== "/" || !guide?.isConnected) return null;
  return createPortal(
    <Button variant="secondary" onClick={() => {
      try { localStorage.setItem(seen, "1"); } catch { /* Private browsing. */ }
      setGuide(null);
      go(0);
    }}>{t("start")}</Button>,
    guide,
  );
}

function Step({ index, go }: { index: number; go: (n: number) => void }) {
  const t = useT(messages);
  const create = useT(homeMessages)("create");
  const step = steps[index];
  const panel = useRef<HTMLElement>(null);
  const [target, setTarget] = useState<HTMLElement | null>(null);

  useEffect(() => {
    const selector = step.text === "create"
      ? "#main button"
      : `#main a[href^="${step.path}?provider="]`;
    const find = () => {
      const options = [...document.querySelectorAll<HTMLElement>(selector)].filter(el =>
        el.getClientRects().length && (step.text !== "create" || el.textContent?.trim() === create));
      setTarget(options.find(el => el.getAttribute("aria-current") === "true") ?? options[0] ?? null);
    };
    const observer = new MutationObserver(find);
    observer.observe(document.body, { childList: true, subtree: true });
    find();
    panel.current?.focus();
    return () => observer.disconnect();
  }, [step, create]);

  useEffect(() => {
    if (!target) return;
    target.classList.add("outline-2", "outline-accent", "outline-offset-2");
    target.scrollIntoView({ block: "center" });
    return () => target.classList.remove("outline-2", "outline-accent", "outline-offset-2");
  }, [target]);

  function finish() {
    window.history.replaceState(null, "", step.path);
    (target && !target.matches(":disabled") ? target : document.getElementById("main"))?.focus();
  }

  return (
    <aside ref={panel} tabIndex={-1} aria-labelledby="tour-step"
      onKeyDown={event => { if (event.key === "Escape") finish(); }}
      className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-md space-y-3 rounded-lg border border-border bg-elevated p-4 shadow-popover focus-visible:outline-accent">
      <p id="tour-step" aria-live="polite" className="text-sm">
        <span className="font-mono tabular-nums">{index + 1}/{steps.length}</span> · {t(step.text)}
      </p>
      <div className="flex flex-wrap gap-2">
        {target && !target.matches(":disabled") && <Button variant="ghost" size="sm" onClick={finish}>{t("target")}</Button>}
        <Button variant="ghost" size="sm" onClick={finish}>{t("skip")}</Button>
        {index > 0 && <Button variant="secondary" size="sm" onClick={() => go(index - 1)}>{t("back")}</Button>}
        {index === steps.length - 1
          ? <Button size="sm" onClick={finish}>{t("end")}</Button>
          : <Button size="sm" onClick={() => go(index + 1)}>{t("next")}</Button>}
      </div>
    </aside>
  );
}
