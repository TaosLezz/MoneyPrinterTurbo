"use client";
import * as React from "react";
import { SlidersHorizontal, Plus, X } from "lucide-react";
import { Button, Input, Sheet, SheetContent, SheetTrigger, Skeleton, ErrorState, EmptyState, InlineAlert, Badge, Dialog, DialogContent } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { cn } from "@/lib/utils/cn";
import { useAllVoices, useProviders, usePreview, useVoiceJob, useVoicePrefs, useSetFavourite, useRememberVoice, type VoiceOut } from "./api";
import { VoiceList } from "./voice-list";
import { VoiceDetails } from "./details-pane";
import { CompareTray } from "./compare-tray";
import { CloneFlow } from "./clone-flow";
import { languageFacets, providerFacets, tabCounts, tabFilter, voiceMatches, type TabKey } from "./facets";
import { defaultSentence, languageName } from "./names";

const SAMPLE_KEY = "voices.sample";
const SAMPLE_VERSION = 2;
const COMPARE_MAX = 4;

const TABS: { key: TabKey; label: string }[] = [
  { key: "all", label: "Tất cả" },
  { key: "favourite", label: "Yêu thích" },
  { key: "recent", label: "Gần đây" },
  { key: "local", label: "Trên máy" },
  { key: "service", label: "Dịch vụ" },
  { key: "profile", label: "Hồ sơ của tôi" },
  { key: "reference", label: "Mẫu tham chiếu" },
];

export function VoicesPage() {
  const all = useAllVoices();
  const providers = useProviders();
  const prefs = useVoicePrefs();
  const favourite = useSetFavourite();
  const remember = useRememberVoice();
  const preview = usePreview();
  const items = React.useMemo<VoiceOut[]>(() => all.data?.items ?? [], [all.data]);

  const draft = useLocalDraft<string>({ key: SAMPLE_KEY, version: SAMPLE_VERSION, initial: "", validate: (v): v is string => typeof v === "string" });

  const [tab, setTab] = React.useState<TabKey>("all");
  const [q, setQ] = React.useState("");
  const [languageChoice, setLanguageChoice] = React.useState<string | null>(null);
  const [provider, setProvider] = React.useState<string | null>(null);
  const [activeId, setActiveId] = React.useState<string | null>(null);
  const [chosenId, setChosenId] = React.useState<string | null>(null);
  const [compareIds, setCompareIds] = React.useState<string[]>([]);
  const [cloneOpen, setCloneOpen] = React.useState(false);
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const [detailsOpen, setDetailsOpen] = React.useState(false);
  const [notice, setNotice] = React.useState<string | null>(null);

  const langs = React.useMemo(() => languageFacets(items), [items]);
  const defaultLanguage = langs.find((l) => l.code.startsWith("vi"))?.code ?? "all";
  const language = languageChoice ?? defaultLanguage;

  const filtered = React.useMemo(
    () => items.filter((v) => tabFilter(tab, v) && (language === "all" || v.language === language) && (!provider || v.provider === provider) && voiceMatches(v, q)),
    [items, tab, language, provider, q],
  );
  const counts = React.useMemo(() => tabCounts(items), [items]);
  const active = items.find((v) => v.id === activeId) ?? filtered[0] ?? null;
  const sentence = draft.value.trim() || defaultSentence(active?.language);

  // Preview: one at a time, job-aware. The server keeps the result, so a reload can pick it up.
  const [playingId, setPlayingId] = React.useState<string | null>(null);
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [previewMedia, setPreviewMedia] = React.useState<import("@/components/ui/media").MediaRef | null>(null);
  const [previewState, setPreviewState] = React.useState<"idle" | "making" | "ready" | "failed">("idle");
  const [previewError, setPreviewError] = React.useState<string | undefined>(undefined);
  const job = useVoiceJob(jobId);
  React.useEffect(() => {
    const d = job.data;
    if (!d) return;
    if (d.state === "done") {
      const r = d.results?.[0];
      if (r?.media) {
        setPreviewMedia(r.media);
        setPreviewState("ready");
      } else {
        setPreviewState("failed");
        setPreviewError(r?.error || "Không tạo được bản nghe thử.");
      }
    } else if (["failed", "cancelled", "interrupted"].includes(d.state)) {
      setPreviewState("failed");
      setPreviewError(d.error || "Không tạo được bản nghe thử.");
    }
  }, [job.data]);

  const play = (v: VoiceOut) => {
    if (playingId === v.id) {
      setPlayingId(null);
      setPreviewState("idle");
      setJobId(null);
      return;
    }
    if (v.state !== "ready") {
      setNotice(`${v.reason || "Giọng này chưa dùng được."}`);
      return;
    }
    setPlayingId(v.id);
    setPreviewMedia(null);
    setPreviewState("making");
    setPreviewError(undefined);
    setJobId(null);
    preview.mutate(
      { voice_id: v.id, text: sentence },
      {
        onSuccess: (out) => {
          if (out.state === "ready" && out.media) {
            setPreviewMedia(out.media);
            setPreviewState("ready");
          } else if (out.job_id) {
            setJobId(out.job_id);
          }
        },
        onError: () => {
          setPreviewState("failed");
          setPreviewError("Không nghe thử được giọng này. Kiểm tra máy chủ rồi thử lại.");
        },
      },
    );
  };

  const choose = (v: VoiceOut) => {
    setChosenId(v.id);
    remember.mutate(v.id);
  };
  const toggleCompare = (v: VoiceOut) => {
    setCompareIds((ids) => {
      if (ids.includes(v.id)) return ids.filter((x) => x !== v.id);
      if (ids.length >= COMPARE_MAX) {
        setNotice(`So sánh tối đa ${COMPARE_MAX} giọng.`);
        return ids;
      }
      return [...ids, v.id];
    });
  };
  const compareVoices = compareIds.map((id) => items.find((v) => v.id === id)).filter((v): v is VoiceOut => Boolean(v));

  const activeFilters: { key: string; label: string; clear: () => void }[] = [];
  if (language !== "all") activeFilters.push({ key: "lang", label: languageName(language), clear: () => setLanguageChoice("all") });
  if (provider) activeFilters.push({ key: "prov", label: provider, clear: () => setProvider(null) });
  if (tab !== "all") activeFilters.push({ key: "tab", label: TABS.find((t) => t.key === tab)?.label ?? "", clear: () => setTab("all") });

  const filterPanel = (
    <FilterColumn
      tab={tab} setTab={setTab} counts={counts}
      langs={langs} language={language} setLanguage={setLanguageChoice}
      providerRows={providerFacets(items)} provider={provider} setProvider={setProvider}
      providers={providers.data ?? []}
      onNewClone={() => setCloneOpen(true)}
    />
  );

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col lg:h-[calc(100dvh-3.5rem)]">
        <div className="flex flex-col gap-2 border-b border-border px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3 sm:px-6">
          <label htmlFor="voice-sample" className="sr-only">Câu nghe thử</label>
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <span className="shrink-0 text-xs font-medium text-muted-foreground">Câu nghe thử</span>
            <Input
              id="voice-sample"
              size="sm"
              className="min-w-0"
              value={draft.value}
              onChange={(e) => draft.set(e.target.value)}
              placeholder={defaultSentence(active?.language)}
              maxLength={200}
            />
          </div>
          <div className="flex items-center justify-between gap-2 sm:justify-end">
            <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
              <SheetTrigger asChild>
                <Button variant="secondary" size="sm" className="lg:hidden" icon={<SlidersHorizontal aria-hidden />}>Lọc</Button>
              </SheetTrigger>
              <SheetContent title="Lọc giọng">{filterPanel}</SheetContent>
            </Sheet>
            <Button variant="secondary" size="sm" icon={<Plus aria-hidden />} onClick={() => setCloneOpen(true)}>Tạo hồ sơ giọng</Button>
          </div>
        </div>

        {activeFilters.length > 0 ? (
          <div className="flex flex-wrap gap-2 px-4 pt-3 sm:px-6 lg:hidden">
            {activeFilters.map((f) => (
              <button key={f.key} type="button" onClick={f.clear} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-border bg-surface px-3 text-xs text-secondary-foreground">
                {f.label}<X aria-hidden className="size-3" /><span className="sr-only">Bỏ lọc</span>
              </button>
            ))}
          </div>
        ) : null}

        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)_24rem]">
          <aside className="hidden min-h-0 overflow-y-auto border-r border-border px-3 py-4 lg:block" aria-label="Bộ lọc">
            {filterPanel}
          </aside>

          <section className="flex min-h-0 min-w-0 flex-col gap-3 px-4 py-4 sm:px-6" aria-labelledby="voice-list-title">
            <div className="flex items-center gap-3">
              <h2 id="voice-list-title" className="sr-only">Danh sách giọng</h2>
              <Input size="md" className="min-w-0 flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm theo tên, ngôn ngữ, nguồn" aria-label="Tìm giọng" />
              <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{filtered.length} giọng</span>
            </div>
            {notice ? <InlineAlert tone="info">{notice}</InlineAlert> : null}
            {all.isPending ? (
              <div className="flex flex-col gap-2" aria-label="Đang tải danh sách giọng">
                {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-14 w-full" />)}
              </div>
            ) : all.isError ? (
              <ErrorState title="Không tải được danh sách giọng" cause="Máy chủ chưa trả lời." hint="Kiểm tra máy chủ rồi thử lại." onRetry={() => void all.refetch()} />
            ) : filtered.length === 0 ? (
              <EmptyState title="Không có giọng nào khớp bộ lọc" description="Thử bỏ bớt bộ lọc hoặc đổi từ khóa." action={<Button size="sm" variant="secondary" onClick={() => { setQ(""); setTab("all"); setLanguageChoice("all"); setProvider(null); }}>Xóa bộ lọc</Button>} />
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
            <p className="hidden text-xs text-muted-foreground sm:block">↑ ↓ chọn · Space nghe thử · F yêu thích · C so sánh · Enter dùng</p>
            {prefs.isError ? <Badge tone="warning">Chưa đọc được yêu thích và gần đây</Badge> : null}
          </section>

          <aside className="hidden min-h-0 overflow-y-auto border-l border-border xl:block" aria-label="Chi tiết giọng">
            {active ? (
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
            ) : null}
          </aside>
        </div>

        <CompareTray
          voices={compareVoices}
          onRemove={(id) => setCompareIds((ids) => ids.filter((x) => x !== id))}
          onClear={() => setCompareIds([])}
          sample={draft.value || sentence}
          onSampleChange={(t) => draft.set(t)}
        />
      </div>

      {active ? (
        <Dialog open={detailsOpen} onOpenChange={setDetailsOpen}>
          <DialogContent title={active.name} className={cn("xl:hidden max-w-md p-0")}>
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
          </DialogContent>
        </Dialog>
      ) : null}

      <CloneFlow open={cloneOpen} onOpenChange={setCloneOpen} onSaved={() => setNotice("Đã lưu hồ sơ giọng. Hồ sơ nằm trong mục Hồ sơ của tôi.")} />
    </PageWorkspace>
  );
}

function FilterColumn(props: {
  tab: TabKey; setTab: (t: TabKey) => void; counts: Record<TabKey, number>;
  langs: { code: string; name: string; count: number }[]; language: string; setLanguage: (c: string) => void;
  providerRows: { provider: string; count: number }[]; provider: string | null; setProvider: (p: string | null) => void;
  providers: { provider: string; label: string; state: string; reason: string; action: string; settings_link: string }[];
  onNewClone: () => void;
}) {
  const [langSearch, setLangSearch] = React.useState("");
  const shownLangs = props.langs.filter((l) => l.name.toLowerCase().includes(langSearch.toLowerCase()));
  return (
    <div className="flex flex-col gap-6">
      <nav aria-label="Nhóm giọng" className="flex flex-col">
        {TABS.map((t) => {
          const on = props.tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              aria-current={on ? "true" : undefined}
              onClick={() => props.setTab(t.key)}
              className={cn(
                "relative flex min-h-9 items-center justify-between rounded-md pr-2.5 pl-3 text-left text-sm transition-colors duration-150",
                on ? "bg-surface text-foreground before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-accent" : "text-secondary-foreground hover:bg-surface hover:text-foreground",
              )}
            >
              <span>{t.label}</span>
              <span className="font-mono text-xs tabular-nums text-muted-foreground">{props.counts[t.key]}</span>
            </button>
          );
        })}
      </nav>

      <div className="flex flex-col gap-1.5">
        <span className="px-1 text-xs font-medium text-muted-foreground">Ngôn ngữ</span>
        {props.langs.length > 8 ? (
          <Input size="sm" value={langSearch} onChange={(e) => setLangSearch(e.target.value)} placeholder="Tìm ngôn ngữ" aria-label="Tìm ngôn ngữ" />
        ) : null}
        <button type="button" aria-pressed={props.language === "all"} onClick={() => props.setLanguage("all")} className={cn("flex min-h-8 items-center justify-between rounded-md px-2 text-left text-sm", props.language === "all" ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-surface")}>
          Tất cả ngôn ngữ
        </button>
        {shownLangs.map((l) => (
          <button key={l.code} type="button" aria-pressed={props.language === l.code} onClick={() => props.setLanguage(l.code)} className={cn("flex min-h-8 items-center justify-between gap-2 rounded-md px-2 text-left text-sm", props.language === l.code ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-surface")}>
            <span className="truncate">{l.name}</span>
            <span className="font-mono text-xs text-muted-foreground">{l.count}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-col gap-1.5">
        <span className="px-1 text-xs font-medium text-muted-foreground">Nguồn</span>
        {props.providerRows.map((p) => (
          <button key={p.provider} type="button" aria-pressed={props.provider === p.provider} onClick={() => props.setProvider(props.provider === p.provider ? null : p.provider)} className={cn("flex min-h-8 items-center justify-between gap-2 rounded-md px-2 text-left text-sm", props.provider === p.provider ? "bg-surface text-foreground" : "text-secondary-foreground hover:bg-surface")}>
            <span className="truncate">{p.provider}</span>
            <span className="font-mono text-xs text-muted-foreground">{p.count}</span>
          </button>
        ))}
      </div>

      {props.providers.length > 0 ? (
        <div className="flex flex-col gap-2">
          <span className="px-1 text-xs font-medium text-muted-foreground">Dịch vụ giọng</span>
          {props.providers.map((p) => (
            <div key={p.provider} className="flex flex-col gap-0.5 px-1 text-xs">
              <span className="text-secondary-foreground">{p.label}</span>
              {p.state !== "ready" ? (
                <a href={p.settings_link} className="text-warning underline-offset-4 hover:underline">{p.reason || "Chưa sẵn sàng"}{p.action ? `. ${p.action}` : ""}</a>
              ) : <span className="text-muted-foreground">Sẵn sàng</span>}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
