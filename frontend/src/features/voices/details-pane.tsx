"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import Link from "next/link";
import { Button, Badge, Disclosure, InlineAlert, Select, Separator } from "@/components/ui";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils/cn";
import { useCharacters, useSaveCharacter } from "@/features/characters/api";
import type { ProviderRow, VoiceOut } from "./api";
import { displayName, languageName, shortLine, voiceKind } from "./names";
import { settingsHref } from "./settings-link";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

export type DetailsProps = {
  voice: VoiceOut;
  providers: ProviderRow[] | undefined;
  chosen: boolean;
  inCompare: boolean;
  canCompare: boolean;
  onChoose: () => void;
  onAddCompare: () => void;
  onPlay: () => void;
  onToggleFavourite: () => void;
};

/** Right pane: what this voice is, what it needs, what it can be used for. Actions live here, not in rows. */
export function VoiceDetails({ voice, providers, chosen, inCompare, canCompare, onChoose, onAddCompare, onPlay, onToggleFavourite }: DetailsProps) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const ready = voice.state === "ready";
  const kind = voiceKind(voice, locale);
  const provider = providers?.find((p) => p.provider === voice.provider);
  const params = voice.adjustable ?? [];
  const href = settingsHref(provider?.settings_link);
  return (
    <div className="flex flex-col gap-5 p-5">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-semibold text-foreground">{displayName(voice)}</h2>
        <p className="text-sm text-muted-foreground">{shortLine(voice, locale) || t("noLangInfo")}</p>
        <p className="text-xs text-muted-foreground">{kind.label}</p>
      </div>

      {!ready ? (
        <InlineAlert tone="warning" title={voice.reason || t("notUsable")}>
          {voice.action ? <span>{voice.action}</span> : null}
          {href ? (
            <a href={href} className="mt-1 block text-accent underline-offset-4 hover:underline">
              {provider?.action || t("openSettingsEnable")}
            </a>
          ) : null}
        </InlineAlert>
      ) : null}

      <div className="flex flex-col gap-3">
        {chosen && ready ? (
          <>
            <Link href="/" className={cn(buttonVariants({ variant: "primary" }), "w-full")}>{t("openCreate")}</Link>
            <p role="status" className="text-xs text-muted-foreground">{t("inUse")}</p>
          </>
        ) : (
          <Button variant="primary" className="w-full" disabled={!ready} onClick={onChoose}>{t("useNew")}</Button>
        )}
        <div className="flex flex-wrap items-center gap-1">
          <Button variant="secondary" size="sm" onClick={onPlay} disabled={!ready}>{t("listen")}</Button>
          <Button variant="ghost" size="sm" onClick={onToggleFavourite}>{voice.favourite ? t("unfav") : t("fav")}</Button>
          <Button variant="ghost" size="sm" onClick={onAddCompare} disabled={!ready || inCompare || !canCompare} title={!canCompare ? t("compareMaxTitle") : undefined}>
            {inCompare ? t("addedCompare") : t("addCompare")}
          </Button>
        </div>
      </div>

      <AssignCharacter voice={voice} disabled={!ready} title={t("assignHint")} />

      <Separator />

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <dt className="text-muted-foreground">{t("source")}</dt>
        <dd className="text-secondary-foreground">{provider?.label ?? voice.provider}</dd>
        <dt className="text-muted-foreground">{t("language")}</dt>
        <dd className="text-secondary-foreground">{voice.language ? languageName(voice.language, locale) : t("unknown")}</dd>
        {voice.region ? (<><dt className="text-muted-foreground">{t("region")}</dt><dd className="text-secondary-foreground">{voice.region}</dd></>) : null}
        {voice.licence ? (<><dt className="text-muted-foreground">{t("licence")}</dt><dd className="text-secondary-foreground">{voice.licence}</dd></>) : null}
      </dl>

      {voice.kind === "profile" ? (
        <p className="text-xs leading-5 text-muted-foreground">
          {t("profileNote")}
        </p>
      ) : null}

      {params.length > 0 ? (
        <Disclosure title={t("paramsTitle")} description={t("paramsCount", { count: params.length })}>
          <ul className="flex flex-col gap-2">
            {params.map((p) => (
              <li key={p.key} className="flex items-baseline justify-between gap-3 text-sm">
                <span className="text-secondary-foreground">{p.label}</span>
                <span className="font-mono text-xs tabular-nums text-muted-foreground">
                  {t("paramRange", { min: p.min ?? "–", max: p.max ?? "–" })}{p.default !== null && p.default !== undefined ? t("paramDefault", { value: String(p.default) }) : ""}
                </span>
              </li>
            ))}
          </ul>
        </Disclosure>
      ) : null}
    </div>
  );
}

/** Assign this voice to a character. Only characters the server lists; nothing is created here. */
function AssignCharacter({ voice, disabled, title }: { voice: VoiceOut; disabled: boolean; title: string }) {
  const t = useT(messages);
  const list = useCharacters();
  const save = useSaveCharacter();
  const [characterId, setCharacterId] = React.useState<string>("");
  const rows = list.data?.items ?? [];
  if (list.isError) {
    return <p className="text-xs text-muted-foreground">{t("castUnread")}</p>;
  }
  if (rows.length === 0) {
    return <p className="text-xs text-muted-foreground" title={title}>{t("castNone")}</p>;
  }
  const row = rows.find((r) => r.id === characterId);
  return (
    <Disclosure title={t("assignTo")}>
      <div className="flex gap-2">
        <Select
          className="min-w-0 flex-1"
          aria-label={t("pickCharacterLabel")}
          value={characterId || undefined}
          onValueChange={setCharacterId}
          options={rows.map((r) => ({ value: r.id, label: r.name, description: r.locked ? t("charLocked") : r.voice_id ? t("charHasVoice") : undefined }))}
          placeholder={t("pickCharacterLabel")}
          disabled={disabled}
        />
        <Button
          variant="secondary"
          loading={save.isPending}
          disabled={disabled || !row || row.locked}
          onClick={() => {
            if (row) save.mutate({ id: row.id, revision: list.data?.revision ?? 0, fields: { voice_id: voice.id } });
          }}
        >
          {t("assign")}
        </Button>
      </div>
      {row?.locked ? <p className="text-xs text-muted-foreground">{t("charLockedHint")}</p> : null}
      {save.isSuccess ? <Badge tone="success">{t("assigned")}</Badge> : null}
      {save.isError ? <InlineAlert tone="danger">{mutationErrorText(save.error)}</InlineAlert> : null}
    </Disclosure>
  );
}
