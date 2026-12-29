"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { useT } from "@/i18n";
import { messages } from "./messages";

/** Kits (ready 3D sets) present on this machine. A quiet disclosure; read only. */
export function useKits() {
  return useQuery({
    queryKey: ["creative", "kits"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/kits", { signal })),
    staleTime: 60_000,
    retry: false,
  });
}

export function KitsDisclosure() {
  const t = useT(messages);
  const kits = useKits();
  return (
    <details className="group text-sm">
      <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
        {t("kitsTitle", { count: kits.data?.length ?? 0 })}
      </summary>
      <div className="mt-3 flex flex-col gap-2">
        {kits.isError ? <p className="text-danger">{t("kitsFailed")}</p> : null}
        {kits.data && kits.data.length === 0 ? <p className="text-muted-foreground">{t("kitsEmpty")}</p> : null}
        {kits.data?.map((kit) => (
          <p key={kit.name}>
            <span className="font-mono text-xs">{kit.name}</span>
            {kit.summary ? <span className="text-muted-foreground"> · {kit.summary}</span> : null}
          </p>
        ))}
      </div>
    </details>
  );
}
