"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { shellMessages } from "./messages";
import { usePreferences } from "@/stores/preferences";

/**
 * One independent section of a page. If it fails, only this section shows a plain
 * message with a retry; the rest of the page keeps working.
 */
export class SectionBoundary extends Component<
  { title: string; children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // The person sees a plain message; details stay in the console.
    console.error(`[${this.props.title}]`, error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <Failed title={this.props.title} onRetry={() => this.setState({ failed: false })} />;
  }
}

function Failed({ title, onRetry }: { title: string; onRetry: () => void }) {
  const t = useT(shellMessages);
  const locale = usePreferences((state) => state.locale);
  return (
    <section aria-label={title} className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2.5 text-sm">
      <span className="text-muted-foreground">{t("sectionFailed", { title: locale === "vi" ? title.toLowerCase() : title })}</span>
      <Button size="sm" variant="ghost" onClick={onRetry}>{t("retry")}</Button>
    </section>
  );
}
