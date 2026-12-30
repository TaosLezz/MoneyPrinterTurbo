"use client";
import * as React from "react";
import { SlidersHorizontal, Plus, X } from "lucide-react";
import { Button, Disclosure, Input, Textarea, Sheet, SheetContent, SheetTrigger, Skeleton, ErrorState, EmptyState, InlineAlert, Badge, Dialog, DialogContent } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { cn } from "@/lib/utils/cn";
import { useAllVoices, useProviders, useVoicePrefs, useSetFavourite, useRememberVoice, type VoiceOut } from "./api";
import { VoiceList } from "./voice-list";
import { VoiceDetails } from "./details-pane";
import { CompareTray } from "./compare-tray";
import { CloneFlow, type SavedProfile } from "./clone-flow";
import { ConsentPrompt } from "./consent";
import { useNewVideoVoice } from "./new-video-voice";
import { useVoicePreview } from "./preview";
import { languageFacets, providerFacets, tabCounts, tabFilter, voiceMatches, type TabKey } from "./facets";
import { defaultSentence, languageName } from "./names";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

const SAMPLE_KEY = "voices.sample";
const SAMPLE_VERSION = 2;
const COMPARE_MAX = 4;

const TABS: { key: TabKey; label: keyof typeof messages.vi }[] = [
  { key: "all", label: "tabAll" },
  { key: "favourite", label: "tabFavourite" },
  { key: "recent", label: "tabRecent" },
  { key: "local", label: "tabLocal" },
  { key: "service", label: "tabService" },
  { key: "profile", label: "tabProfile" },
  { key: "reference", label: "tabReference" },
];

export function VoicesPage() {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const all = useAllVoices();
  const providers = useProviders();
  const prefs = useVoicePrefs();
  const favourite = useSetFavourite();
  const remember = useRememberVoice();
  const items = React.useMemo<VoiceOut[]>(() => all.data?.items ?? [], [all.data]);

  const draft = useLocalDraft<string>({ key: SAMPLE_KEY, version: SAMPLE_VERSION, initial: "", validate: (v): v is string => typeof v === "string" });

  const [tab, setTab] = React.useState<TabKey>("all");
  const [q, setQ] = React.useState("");
  const [languageChoice, setLanguageChoice] = React.useState<string | null>(null);
  const [provider, setProvider] = React.useState<string | null>(null);
  const [activeId, setActiveId] = React.useState<string | null>(null);
  const [chosenId, setChosenId] = useNewVideoVoice();
  const [compareIds, setCompareIds] = React.useState<string[]>([]);
  const [cloneOpen, setCloneOpen] = React.useState(false);
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const [detailsOpen, setDetailsOpen] = React.useState(false);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [sampleFocus, setSampleFocus] = React.useState(false);

  const langs = React.useMemo(() => languageFacets(items, locale), [items, locale]);
  const defaultLanguage = langs.find((l) => l.code.startsWith("vi"))?.code ?? "all";
  const language = languageChoice ?? defaultLanguage;

  const filtered = React.useMemo(
    () => items.filter((v) => tabFilter(tab, v) && (language === "all" || v.language === language) && (!provider || v.provider === provider) && voiceMatches(v, q)),
    [items, tab, language, provider, q],
  );
  const counts = React.useMemo(() => tabCounts(items), [items]);
  const active = items.find((v) => v.id === activeId) ?? filtered[0] ?? null;
  const sentence = draft.value.trim() || defaultSentence(active?.language);

  const preview = useVoicePreview(sentence);
  const { playingId, state: previewState, media: previewMedia, error: previewError, play, gate } = preview;

  const choose = (v: VoiceOut) => {
    setChosenId(v.id);
    remember.mutate(v.id);
  };
  const toggleCompare = (v: VoiceOut) => {
    setCompareIds((ids) => {
      if (ids.includes(v.id)) return ids.filter((x) => x !== v.id);
      if (ids.length >= COMPARE_MAX) {
        setNotice(t("compareLimit", { count: COMPARE_MAX }));
        return ids;
      }
      return [...ids, v.id];
    });
  };
  const compareVoices = compareIds.map((id) => items.find((v) => v.id === id)).filter((v): v is VoiceOut => Boolean(v));

  // After a profile is saved the list is refreshed at once; the buttons on the done screen use it.
  const afterSave = (saved: SavedProfile) => {
    setNotice(t("profileSaved", { name: saved.name }));
    setTab("profile");
    void all.refetch();
  };
  const withSaved = (ids: string[], run: (v: VoiceOut) => void) => {
    const v = items.find((x) => ids.includes(x.id));
    if (v) {
      setActiveId(v.id);
      run(v);
    } else {
      setNotice(t("profileMissing"));
    }
  };

  const activeFilters: { key: string; label: string; clear: () => void }[] = [];
  if (language !== "all") activeFilters.push({ key: "lang", label: languageName(language, locale), clear: () => setLanguageChoice("all") });
  if (provider) activeFilters.push({ key: "prov", label: provider, clear: () => setProvider(null) });
  if (tab !== "all") activeFilters.push({ key: "tab", label: t(TABS.find((x) => x.key === tab)?.label ?? "tabAll"), clear: () => setTab("all") });

  const filterPanel = (
    <FilterColumn
      tab={tab} setTab={setTab} counts={counts}
      langs={langs} language={language} setLanguage={setLanguageChoice}
      providerRows={providerFacets(items)} provider={provider} setProvider={setProvider}
      providers={providers.data ?? []}
    />
  );

  const details = active ? (
    <VoiceDetails
      voice={active}
      providers={providers.data}
      chosen={chosenId === active.id}
      inCompare={compareIds.includes(active.id)}
      canCompare={compareIds.length < COMPARE_MAX}
      onChoose={() => choose(active)}
      onAddCompare={() => toggleCompare(active)}
      onPlay={() => play(active)}
      onToggleFavourite={() => favourite.mutate({ voiceId: active.id, favourite: !active.favourite })}
    />
  ) : null;

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col lg:h-[calc(100dvh-3.5rem)]">
        <div className="flex flex-col gap-2 border-b border-border px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3 sm:px-6">
          <div className="flex min-w-0 basis-full flex-col gap-1 sm:flex-row sm:items-start sm:gap-2 md:basis-auto md:flex-1">
            <label htmlFor="voice-sample" className="shrink-0 text-xs font-medium text-muted-foreground sm:pt-2">{t("sample")}</label>
            <div className="min-w-0 flex-1">
              {/* One line at rest; it grows with the sentence while it has the focus. */}
              <Textarea
                id="voice-sample"
                rows={1}
                autoGrow={sampleFocus}
                onFocus={() => setSampleFocus(true)}
                onBlur={() => setSampleFocus(false)}
                className={cn("w-full resize-none text-sm", sampleFocus ? "" : "h-10 min-h-0 overflow-hidden py-2 whitespace-nowrap")}
                value={draft.value}
                onChange={(e) => draft.set(e.target.value.slice(0, 200))}
                placeholder={defaultSentence(active?.language)}
              />
            </div>
          </div>
          <div className="flex items-center justify-between gap-2 sm:justify-end">
            <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
              <SheetTrigger asChild>
                <Button variant="secondary" size="sm" className="lg:hidden" icon={<SlidersHorizontal aria-hidden />}>{t("filter")}</Button>
              </SheetTrigger>
              <SheetContent title={t("filterVoices")}>{filterPanel}</SheetContent>
            </Sheet>
            <Button variant="secondary" size="sm" icon={<Plus aria-hidden />} onClick={() => setCloneOpen(true)}>{t("newProfile")}</Button>
          </div>
        </div>

        {activeFilters.length > 0 ? (
          <div className="flex flex-wrap gap-2 px-4 pt-3 sm:px-6 lg:hidden">
            {activeFilters.map((f) => (
              <button key={f.key} type="button" onClick={f.clear} className="inline-flex min-h-10 items-center gap-1 rounded-full sm:min-h-8 border border-border bg-surface px-3 text-xs text-secondary-foreground">
                {f.label}<X aria-hidden className="size-3" /><span className="sr-only">{t("removeFilter")}</span>
              </button>
            ))}
          </div>
        ) : null}

        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)_24rem]">
          <aside className="hidden min-h-0 overflow-y-auto border-r border-border px-3 py-4 lg:block" aria-label={t("filters")}>
            {filterPanel}
          </aside>

          <section className="flex min-h-0 min-w-0 flex-col gap-3 px-4 py-4 sm:px-6" aria-labelledby="voice-list-title">
            <div className="flex items-center gap-3">
              <h2 id="voice-list-title" className="sr-only">{t("listLabel")}</h2>
              <Input
                size="md"
                className="min-w-0 flex-1"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={t("searchByName")}
                aria-label={t("searchVoice")}
              />
              <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{t("count", { count: filtered.length })}</span>
            </div>
            {notice ? <InlineAlert tone="info">{notice}</InlineAlert> : null}
            {gate.request ? <ConsentPrompt request={gate.request} onConfirm={gate.confirm} onCancel={gate.cancel} /> : null}
            {all.isPending ? (
              <div className="flex flex-col gap-2" aria-label={t("loading")}>
                {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-14 w-full" />)}
              </div>
            ) : all.isError ? (
              <ErrorState title={t("errorTitle")} cause={t("serverNoAnswer")} hint={t("errorHint")} onRetry={() => void all.refetch()} />
            ) : filtered.length === 0 ? (
              <EmptyState title={t("emptyFiltered")} description={t("emptyFilteredHint")} action={<Button size="sm" variant="secondary" onClick={() => { setQ(""); setTab("all"); setLanguageChoice("all"); setProvider(null); }}>{t("clearFilters")}</Button>} />
            ) : (
              <VoiceList
                items={filtered}
                activeId={active?.id ?? null}
                onActiveChange={(id) => {
                  setActiveId(id);
                  if (typeof window !== "undefined" && window.matchMedia("(max-width: 1279px)").matches) setDetailsOpen(true);
                }}
                playingId={playingId}
                previewState={previewState}
                previewMedia={previewMedia}
                previewError={previewError}
                onPlay={play}
                onToggleFavourite={(v) => favourite.mutate({ voiceId: v.id, favourite: !v.favourite })}
                onChoose={choose}
                onCompare={toggleCompare}
                chosenId={chosenId}
                labelledBy="voice-list-title"
              />
            )}
            <p className="hidden text-xs text-muted-foreground sm:block">{t("keys")}</p>
            {prefs.isError ? <Badge tone="warning">{t("prefsError")}</Badge> : null}
          </section>

          <aside className="hidden min-h-0 overflow-y-auto border-l border-border xl:block" aria-label={t("detailsLabel")}>
            {details}
          </aside>
        </div>

        <CompareTray
          voices={compareVoices}
          onRemove={(id) => setCompareIds((ids) => ids.filter((x) => x !== id))}
          onClear={() => setCompareIds([])}
          sample={draft.value || sentence}
          onSampleChange={(text) => draft.set(text)}
        />
      </div>

      {active ? (
        <Dialog open={detailsOpen} onOpenChange={setDetailsOpen}>
          <DialogContent title={active.name} className={cn("xl:hidden max-w-md p-0")}>
            {details}
          </DialogContent>
        </Dialog>
      ) : null}

      <CloneFlow
        open={cloneOpen}
        onOpenChange={setCloneOpen}
        onSaved={afterSave}
        onPreview={(ids) => withSaved(ids, play)}
        onCompare={(ids) => withSaved(ids, toggleCompare)}
      />
    </PageWorkspace>
  );
}

function FilterColumn(props: {
  tab: TabKey; setTab: (t: TabKey) => void; counts: Record<TabKey, number>;
  langs: { code: string; name: string; count: number }[]; language: string; setLanguage: (c: string) => void;
  providerRows: { provider: string; count: number }[]; provider: string | null; setProvider: (p: string | null) => void;
  providers: { provider: string; label: string; state: string; reason: string; action: string; settings_link: string }[];
}) {
  const t = useT(messages);
  const [langSearch, setLangSearch] = React.useState("");
  const [allLangs, setAllLangs] = React.useState(false);
  const matching = props.langs.filter((l) => l.name.toLowerCase().includes(langSearch.toLowerCase()));
  // Six languages at rest; the rest behind one quiet button, so the filters never push the list down.
  const shownLangs = allLangs || langSearch.trim() !== "" ? matching : matching.slice(0, 6);
  const hiddenLangs = matching.length - shownLangs.length;
  const notReady = props.providers.filter((p) => p.state !== "ready");
  return (
    <div className="flex flex-col gap-6">
      <nav aria-label={t("groups")} className="flex flex-col">
        {TABS.map((tab) => {
          const on = props.tab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              aria-current={on ? "true" : undefined}
              onClick={() => props.setTab(tab.key)}
              className={cn(
                "relative flex min-h-9 items-center justify-between rounded-md pr-2.5 pl-3 text-left text-sm transition-colors duration-150",
                on ? "bg-surface text-foreground before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-accent" : "text-secondary-foreground hover:bg-hover hover:text-foreground",
              )}
            >
              <span>{t(tab.label)}</span>
              <span className="font-mono text-xs tabular-nums text-muted-foreground">{props.counts[tab.key]}</span>
            </button>
          );
        })}
      </nav>

      <div className="flex flex-col gap-1.5">
        <span className="px-1 text-xs font-medium text-muted-foreground">{t("language")}</span>
        {props.langs.length > 8 ? (
          <input type="search" value={langSearch} onChange={(e) => setLangSearch(e.target.value)} placeholder={t("searchLanguage")} aria-label={t("searchLanguage")} className="h-8 rounded-md border border-input-border bg-surface px-2.5 text-sm text-foreground outline-none placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring/40" />
        ) : null}
        <button type="button" aria-pressed={props.language === "all"} onClick={() => props.setLanguage("all")} className={cn("flex min-h-8 items-center justify-between rounded-md px-2 text-left text-sm", props.language === "all" ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-hover")}>
          {t("allLanguages")}
        </button>
        {shownLangs.map((l) => (
          <button key={l.code} type="button" aria-pressed={props.language === l.code} onClick={() => props.setLanguage(l.code)} className={cn("flex min-h-8 items-center justify-between gap-2 rounded-md px-2 text-left text-sm", props.language === l.code ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-hover")}>
            <span className="truncate">{l.name}</span>
            <span className="font-mono text-xs text-muted-foreground">{l.count}</span>
          </button>
        ))}
        {hiddenLangs > 0 ? (
          <button type="button" onClick={() => setAllLangs(true)} className="flex min-h-8 items-center rounded-md px-2 text-left text-xs text-muted-foreground hover:bg-hover hover:text-foreground">
            {t("moreLanguages", { count: hiddenLangs })}
          </button>
        ) : null}
      </div>

      <div className="flex flex-col gap-1.5">
        <span className="px-1 text-xs font-medium text-muted-foreground">{t("source")}</span>
        {props.providerRows.map((p) => (
          <button key={p.provider} type="button" aria-pressed={props.provider === p.provider} onClick={() => props.setProvider(props.provider === p.provider ? null : p.provider)} className={cn("flex min-h-8 items-center justify-between gap-2 rounded-md px-2 text-left text-sm", props.provider === p.provider ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-hover")}>
            <span className="truncate">{p.provider}</span>
            <span className="font-mono text-xs text-muted-foreground">{p.count}</span>
          </button>
        ))}
      </div>

      {/* Only what is not ready is listed, behind one line: "ready" on every service is noise. */}
      {notReady.length > 0 ? (
        <Disclosure title={t("servicesNotReady", { count: notReady.length })}>
          <div className="flex flex-col gap-3">
            {notReady.map((p) => (
              <div key={p.provider} className="flex flex-col gap-0.5 text-xs">
                <span className="text-secondary-foreground">{p.label}</span>
                <a href={p.settings_link} className="text-warning underline-offset-4 hover:underline">
                  {[p.reason || t("notReadyCap"), p.action].filter(Boolean).map((text) => text.replace(/[.\s]+$/, "")).join(". ")}
                </a>
              </div>
            ))}
          </div>
        </Disclosure>
      ) : null}
    </div>
  );
}
