"use client";

import { useT } from "@/i18n";
import { routeMessages } from "./messages";
import { usePreferences } from "@/stores/preferences";

/** Last resort: the root layout itself failed. Must render its own html and body. */
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useT(routeMessages);
  const locale = usePreferences((state) => state.locale);
  return (
    <html lang={locale}>
      <body style={{ fontFamily: "system-ui, sans-serif", padding: 24, background: "#09090B", color: "#FAFAFA" }}>
        <h1 style={{ fontSize: 18 }}>{t("appError")}</h1>
        <p style={{ color: "#A1A1AA" }}>{t("appErrorHint")}</p>
        <button type="button" onClick={() => reset()} style={{ marginTop: 12, padding: "8px 14px" }}>
          {t("retry")}
        </button>
      </body>
    </html>
  );
}
