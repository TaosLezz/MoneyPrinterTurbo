"use client";

import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useEffect, useState, type ReactNode } from "react";
import { Toaster, toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { makeQueryClient } from "@/lib/query-client";
import { useJobsStream } from "@/hooks/use-jobs-stream";
import { usePreferences } from "@/stores/preferences";
import { TooltipProvider } from "@/components/ui/tooltip";
import { loadPack } from "@/i18n/packs";
import { localizeText } from "@/lib/messages";

/** Shows one toast per failed user action. Background refetches never reach this. */
function reportError(error: ApiError) {
  const { locale } = usePreferences.getState();
  toast.error(localizeText(error.message, locale), error.hint ? { description: localizeText(error.hint, locale) } : undefined);
}

function PreferencesBoot() {
  const locale = usePreferences((state) => state.locale);
  useEffect(() => {
    // Load the saved choices after hydration, so the server HTML matches.
    void usePreferences.persist.rehydrate();
  }, []);
  useEffect(() => {
    document.documentElement.lang = locale;
    void loadPack(locale);
  }, [locale]);
  return null;
}

function JobsStreamBoot() {
  // One connection per window. Its state goes to the connection store.
  useJobsStream(true);
  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState<QueryClient>(() => makeQueryClient(reportError));
  return (
    <ThemeProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem
      disableTransitionOnChange
      storageKey="mpt.theme"
    >
      <QueryClientProvider client={queryClient}>
        <TooltipProvider delayDuration={300}>
          <PreferencesBoot />
          <JobsStreamBoot />
          {children}
          <Toaster position="bottom-right" closeButton richColors={false} />
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
