import { useT } from "@/i18n";
import { scenesMessages } from "./messages";

type Claim = {
  claim?: unknown;
  check?: unknown;
  sources?: unknown;
  verified?: unknown;
  unverified?: unknown;
  kind?: unknown;
};

export function Research({ facts, credits = [] }: { facts: Claim[]; credits?: string[] }) {
  const t = useT(scenesMessages);
  return (
    <div className="space-y-3 break-words text-sm">
      {facts.length > 0 && (
        <section aria-label={t("facts")}>
          <h3 className="font-medium">{t("facts")}</h3>
          <ul className="divide-y divide-border">
            {facts.map((fact, index) => (
              <li key={index} className="space-y-1 py-2">
                <p>{String(fact.claim ?? "")}</p>
                {(fact.verified === false || fact.unverified === true) && fact.kind !== "fiction"
                  ? <p className="text-warning">{t("factUnverified")}</p>
                  : typeof fact.check === "string" && fact.check && <p>{t("checks")} · {fact.check}</p>}
                {Array.isArray(fact.sources) && fact.sources.map((source, i) => {
                  if (typeof source?.url !== "string" || !/^https?:\/\/[^\s/]/i.test(source.url)) return null;
                  return (
                    <div key={i} className="text-xs text-muted-foreground">
                      <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
                        {String(source.title || source.url)}
                      </a>{" "}{String(source.accessed ?? "")}
                      {typeof source.quote === "string" && source.quote && <blockquote>{source.quote}</blockquote>}
                    </div>
                  );
                })}
              </li>
            ))}
          </ul>
        </section>
      )}
      {credits.length > 0 && (
        <section aria-label={t("credits")}>
          <h3 className="font-medium">{t("credits")}</h3>
          <ul>{credits.map((line, index) => <li key={index}>{line}</li>)}</ul>
        </section>
      )}
    </div>
  );
}
