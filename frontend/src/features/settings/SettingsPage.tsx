"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Search } from "lucide-react";

import { Button, Checkbox, EmptyState, ErrorState, Field, Input, Select, Skeleton } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { useT } from "@/i18n";
import { ApiError } from "@/lib/api/errors";
import { usePreferences } from "@/stores/preferences";

import { useSaveSettings, useSettingsCatalogue, useSettingsValues } from "./api";
import { CachesPanel, StudioPanel } from "./MaintenancePanels";
import { LlmConnectionTest, LoginPanel, ModelPicker, MusicConnectionCheck } from "./ProviderExtras";
import { BackupPanel } from "./BackupPanel";
import { PublishGuide } from "./PublishGuide";
import { GeneralPanel } from "./GeneralPanel";
import { messages } from "./messages";
import { actionMessages } from "./messages-actions";
import { SettingsField } from "./SettingsField";
import {
  EMPTY_DRAFT,
  clearDraftValue,
  currentValue,
  type Draft,
  dirtyCount as countDirty,
  isDirty,
  isFieldVisible,
  listOf,
  matchesQuery,
  providerStatus,
  type ProviderStatus,
  secretOf,
  setDraftValue,
  sortProviders,
  toggleRemovedItem,
} from "./model";
import { LOGIN_FOR_PROVIDER } from "./model";
import type { FieldOut, ProviderEntryOut, SectionOut, SettingsOut } from "./types";

/** Free checks of background-music services, shown next to their key (old bgm_panel.py). */
const MUSIC_CHECK_FOR: Record<string, string> = { sonilo: "sonilo", elevenlabs: "elevenlabs_music", useapi: "useapi_music" };

type Notice = { tone: "success" | "warning" | "danger"; text: string };

/** Sections that exist only in the browser (theme, language, backup). Server sections come from the catalogue. */
const LOCAL_SECTIONS = [
  { id: "general", titleKey: "general" },
  { id: "backup", titleKey: "backupTitle" },
] as const;

const LAST_SECTION_KEY = "mpt.settings.section";

/** Sections in the order people use them (not by name). Ids not listed sort last, in catalogue order. */
const SECTION_ORDER = ["general", "llm", "material", "tts", "studio", "performance", "publish", "privacy", "backup", "advanced"];
const sectionRank = (id: string) => {
  const i = SECTION_ORDER.indexOf(id);
  return i === -1 ? SECTION_ORDER.length : i;
};

const isLocalId = (id: string) => LOCAL_SECTIONS.some((s) => s.id === id);

export function SettingsPage({ sectionId }: { sectionId: string }) {
  const t = useT(messages);
  const router = useRouter();
  const params = useSearchParams();
  const catalogue = useSettingsCatalogue(usePreferences.getState().locale === "en" ? "en" : "vi");
  const values = useSettingsValues();
  const save = useSaveSettings();
  const [draft, setDraft] = React.useState<Draft>(EMPTY_DRAFT);
  const [query, setQuery] = React.useState("");
  const [notice, setNotice] = React.useState<Notice | null>(null);
  const [pendingHost, setPendingHost] = React.useState<string | null>(null);
  const [hostOk, setHostOk] = React.useState(false);
  const dirty = isDirty(draft);
  const dirtyCount = countDirty(draft);
  const detailOnPhone = Boolean(params.get("provider"));

  React.useEffect(() => {
    if (!dirty) return;
    const handler = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  // C-181: the last tab is remembered in this browser (no key, no data). /settings opens it again.
  const pathname = usePathname();
  React.useLayoutEffect(() => {
    // During navigation the previous section can still be mounted under the new URL.
    if (pathname !== window.location.pathname) return;
    try {
      if (pathname === "/settings") {
        const last = localStorage.getItem(LAST_SECTION_KEY);
        if (last && SECTION_ORDER.includes(last)) router.replace(`/settings/${last}`);
      } else if (pathname === `/settings/${sectionId}` && SECTION_ORDER.includes(sectionId)) {
        localStorage.setItem(LAST_SECTION_KEY, sectionId);
      }
    } catch {
      /* storage blocked: nothing is remembered */
    }
  }, [pathname, sectionId, router]);

  const aliasTarget = catalogue.data?.aliases?.[sectionId];
  const qsNow = params.toString();
  React.useEffect(() => {
    if (aliasTarget) router.replace(`/settings/${aliasTarget}${qsNow ? `?${qsNow}` : ""}`);
  }, [aliasTarget, qsNow, router]);

  if (catalogue.isPending || values.isPending) return <SettingsSkeleton label={t("loading")} />;
  if (catalogue.isError || values.isError) {
    const err = (catalogue.error ?? values.error) as ApiError | Error;
    return (
      <ErrorState title={t("loadFailed")} cause={err instanceof ApiError ? err.message : undefined} hint={t("loadHint")}
        onRetry={() => { void catalogue.refetch(); void values.refetch(); }} retryLabel={t("retry")} />
    );
  }

  const sections: SectionOut[] = catalogue.data.sections;
  const allFields: FieldOut[] = sections.flatMap((s) => s.fields);
  const settings: SettingsOut = values.data;
  const activeProvider = String(settings.values["app.llm_provider"] ?? "");
  const section = sections.find((s) => s.id === sectionId);
  const current = section?.id ?? sectionId;
  const isLocal = LOCAL_SECTIONS.some((s) => s.id === current);

  const onSave = async () => {
    setNotice(null);
    try {
      const confirmHosts = pendingHost && hostOk ? [pendingHost] : [];
      const result = await save.mutateAsync({ draft, revision: settings.revision, confirmHosts });
      setDraft(EMPTY_DRAFT);
      setPendingHost(null);
      setHostOk(false);
      if (result.status === "pending") {
        setNotice({ tone: "warning", text: t("pendingNotice") });
      } else {
        const kept = result.merged?.length ?? 0;
        setNotice({ tone: "success", text: kept > 0 ? t("savedMerged", { count: kept }) : t("saved") });
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === "key_to_new_host") {
        // The address changed while a stored key stays: the person confirms the new host inline (no dialog).
        const host = err.message.replace(/^.*tới\s*/u, "").replace(/\?$/u, "").trim();
        setPendingHost(host);
        setHostOk(false);
        setNotice({ tone: "warning", text: t("keyHostNotice") });
        return;
      }
      setNotice({ tone: "danger", text: mutationErrorText(err) });
    }
  };
  const discard = () => {
    setDraft(EMPTY_DRAFT);
    setNotice(null);
  };
  // Search and general settings have no section notice. Keep errors beside Save in every view.
  const saveError = save.isError ? notice : null;
  const sectionNotice = saveError ? null : notice;

  const platforms = draft.values["app.upload_post_platforms"] ?? settings.values["app.upload_post_platforms"];
  const fieldsOf = (s: SectionOut) => s.fields
    .filter((f) => isFieldVisible(f.path, platforms))
    .filter((f) => matchesQuery(`${f.label} ${f.path} ${f.group_label} ${f.help}`, query));
  const searching = query.trim().length > 0;

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
        {/* From 1280 px: a vertical list at the left, search on top. Below: one scrolling row, active tab kept in view. */}
        <aside className={`flex shrink-0 flex-col gap-3 border-b border-border px-4 pb-3 pt-4 sm:px-6 lg:px-8 xl:w-56 xl:border-b-0 xl:border-r xl:px-3 xl:pb-4 ${detailOnPhone ? "hidden lg:flex" : ""}`}>
          <div className="relative max-w-sm xl:max-w-none">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <Input aria-label={t("search")} placeholder={t("search")} value={query} onChange={(e) => setQuery(e.target.value)} className="pl-8" />
          </div>
          <div className="relative">
          <nav aria-label={t("sections")} className="flex gap-1 overflow-x-auto xl:flex-col xl:overflow-visible">
            {[...LOCAL_SECTIONS.map((s) => ({ id: s.id, title: t(s.titleKey) })), ...sections.filter((s) => !isLocalId(s.id)).map((s) => ({ id: s.id, title: s.title }))]
              .sort((a, b) => sectionRank(a.id) - sectionRank(b.id))
              .map((s) => (
              <Link key={s.id} href={`/settings/${s.id}`} aria-current={s.id === current ? "page" : undefined}
                ref={(el) => { if (el && s.id === current) el.scrollIntoView({ block: "nearest", inline: "nearest" }); }}
                className={`flex min-h-10 items-center whitespace-nowrap rounded-md px-3 text-sm transition-colors xl:min-h-9 ${s.id === current ? "bg-accent-soft text-foreground" : "text-muted-foreground hover:bg-hover hover:text-foreground"}`}>
                {s.title}
              </Link>
            ))}
          </nav>
          <span aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-background to-transparent xl:hidden" />
          </div>
        </aside>

        <div className="flex min-h-0 min-w-0 flex-1 flex-col lg:flex-row">
        {searching ? (
          <SearchResults sections={sections} query={query} draft={draft} settings={settings} setDraft={setDraft} fieldsOf={fieldsOf} />
        ) : section && (hasProviders(section) || (catalogue.data.providers ?? []).some((p) => p.section === section.id)) ? (
          <ProviderArea section={section} allFields={allFields} providers={catalogue.data.providers ?? []} settings={settings} activeId={activeProvider} draft={draft} canActivate={section.id === "llm"}
            setDraft={setDraft} notice={sectionNotice} hasDetail={detailOnPhone} onBack={() => router.push("/settings/llm")} />
        ) : isLocal && current === "general" ? (
          <section aria-label={t("regionLabel")} tabIndex={0} className="min-w-0 flex-1 overflow-y-auto px-4 pb-24 pt-5 sm:px-6 lg:px-8 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
            <div className="flex max-w-[640px] flex-col gap-6">
              <h2 className="text-base font-semibold">{t("general")}</h2>
              <GeneralPanel />
              {/* Server fields of this section. The language is chosen in GeneralPanel above. */}
              {section ? fieldsOf(section).filter((f) => f.path !== "ui.language").map((f) => (
                <FieldRowFor key={f.path} field={f} settings={settings} draft={draft} setDraft={setDraft} />
              )) : null}
            </div>
          </section>
        ) : isLocal && current === "backup" ? (
          <section aria-label={t("regionLabel")} tabIndex={0} className="min-w-0 flex-1 overflow-y-auto px-4 pb-24 pt-5 sm:px-6 lg:px-8 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
            <div className="max-w-[640px]"><BackupPanel /></div>
          </section>
        ) : section ? (
          <section aria-label={t("regionLabel")} tabIndex={0} className="min-w-0 flex-1 overflow-y-auto px-4 pb-24 pt-5 sm:px-6 lg:px-8 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
            <div className="flex max-w-[640px] flex-col gap-6">
              <h2 className="text-base font-semibold">{section.title}</h2>
              {current === "publish" ? <PublishGuide /> : null}
              {sectionNotice ? <p role="status" className={`text-sm ${sectionNotice.tone === "warning" ? "text-warning" : "text-success"}`}>{sectionNotice.text}</p> : null}
              {pendingHost ? (
                <label className="flex min-h-9 items-center gap-2 text-sm">
                  <Checkbox checked={hostOk} onCheckedChange={(v) => setHostOk(v === true)} />
                  <span>{t("keyHostCheck", { host: pendingHost })}</span>
                </label>
              ) : null}
              {fieldsOf(section).length === 0 && current !== "studio" && current !== "performance" ? <EmptyState title={t("empty")} /> : null}
              {fieldsOf(section).map((f) => (
                <FieldRowFor key={f.path} field={f} settings={settings} draft={draft} setDraft={setDraft} />
              ))}
              {current === "performance" ? <CachesPanel /> : null}
              {current === "studio" ? <StudioPanel /> : null}
            </div>
          </section>
        ) : (
          <EmptyState title={t("empty")} className="flex-1" />
        )}
        </div>
      </div>

      {dirty ? (
        <div role="region" aria-label={t("saveBar", { count: dirtyCount })}
          className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-between gap-3 border-t border-border bg-elevated px-4 py-3 sm:px-6">
          {saveError ? (
            <span role="alert" className={`min-w-0 text-sm [overflow-wrap:anywhere] ${saveError.tone === "warning" ? "text-warning" : "text-danger"}`}>{saveError.text}</span>
          ) : (
            <span className="text-sm text-secondary-foreground">{t("saveBar", { count: dirtyCount })}</span>
          )}
          <div className="flex gap-2">
            <Button variant="ghost" onClick={discard}>{t("cancel")}</Button>
            <Button variant="primary" loading={save.isPending} onClick={onSave}>{t("save")}</Button>
          </div>
        </div>
      ) : null}
    </PageWorkspace>
  );
}

function FieldRowFor({ field, settings, draft, setDraft }: { field: FieldOut; settings: SettingsOut; draft: Draft; setDraft: React.Dispatch<React.SetStateAction<Draft>> }) {
  const t = useT(messages);
  const has = Object.prototype.hasOwnProperty.call(draft.values, field.path);
  const cleared = draft.cleared.includes(field.path);
  return (
    <SettingsField
      field={field.path === "ui.hide_log" ? { ...field, label: t("hideLog"), help: t("hideHint") } : field}
      removed={draft.removed[field.path] ?? []}
      onToggleRemove={field.type === "secret_list" ? (i) => setDraft((d) => toggleRemovedItem(d, field.path, i)) : undefined}
      value={currentValue(field, settings)}
      secret={secretOf(field, settings)}
      list={listOf(field, settings)}
      draft={has ? draft.values[field.path] : undefined}
      dirty={has || cleared}
      onChange={(v) => setDraft((d) => setDraftValue(d, field.path, v))}
      onClear={() => setDraft((d) => clearDraftValue(d, field.path))}
      onRevert={() => setDraft((d) => {
        const { [field.path]: _x, ...rest } = d.values;
        void _x;
        const { [field.path]: _r, ...removed } = d.removed;
        void _r;
        return { ...d, values: rest, cleared: d.cleared.filter((p) => p !== field.path), removed };
      })}
    />
  );
}

function SearchResults({ sections, query, draft, settings, setDraft, fieldsOf }: { sections: SectionOut[]; query: string; draft: Draft; settings: SettingsOut; setDraft: React.Dispatch<React.SetStateAction<Draft>>; fieldsOf: (s: SectionOut) => FieldOut[] }) {
  const t = useT(messages);
  const hits = sections.flatMap((s) => fieldsOf(s).map((f) => ({ f, s })));
  return (
    <section aria-label={t("regionLabel")} tabIndex={0} className="min-w-0 flex-1 overflow-y-auto px-4 pb-24 pt-5 sm:px-6 lg:px-8 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
      <div className="flex max-w-[640px] flex-col gap-6">
        {hits.length === 0 ? <EmptyState title={t("searchEmpty", { query })} /> : null}
        {hits.map(({ f, s }) => (
          <div key={f.path} className="flex flex-col gap-2">
            <Link href={`/settings/${s.id}`} className="text-xs text-muted-foreground underline-offset-2 hover:underline">{s.title}</Link>
            <FieldRowFor field={f} settings={settings} draft={draft} setDraft={setDraft} />
          </div>
        ))}
      </div>
    </section>
  );
}

function inUseIds(rows: { id: string; status: ProviderStatus }[]): string[] {
  return rows.filter((p) => p.status === "active").map((p) => p.id);
}

function hasProviders(section: SectionOut): boolean {
  return section.fields.some((f) => Boolean(f.group) && !f.group.startsWith("__"));
}

function ProviderArea({ section, allFields, providers, settings, activeId, canActivate, draft, setDraft, notice, hasDetail, onBack }: {
  section: SectionOut; allFields: FieldOut[]; providers: ProviderEntryOut[]; settings: SettingsOut; activeId: string; canActivate: boolean; draft: Draft;
  setDraft: React.Dispatch<React.SetStateAction<Draft>>; notice: Notice | null; hasDetail: boolean; onBack: () => void;
}) {
  const t = useT(messages);
  const ta = useT(actionMessages);
  const params = useSearchParams();
  const [q, setQ] = React.useState("");
  const active = canActivate ? activeId : "";
  const readiness = React.useMemo(() => new Map((settings.providers ?? []).map((p) => [p.id, p])), [settings.providers]);
  const sectionProviders = React.useMemo(() => providers.filter((p) => p.section === section.id), [providers, section.id]);
  const rows = React.useMemo(() => {
    const list = sectionProviders.map((p) => ({
      id: p.id,
      label: p.label,
      hasFields: p.has_fields,
      lane: p.lane,
      help: p.help,
      tip: p.tip,
      badge: p.badge,
      needsKey: p.needs_key,
      keyUrl: p.key_url,
      regions: p.regions,
      references: p.references,
      group: p.material_group,
      status: providerStatus(p.id, allFields, settings, active) as ProviderStatus,
    }));
    return sortProviders(list);
  }, [sectionProviders, allFields, settings, active]);
  // Without a search, the full list leaves out the providers already shown above (each one appears once).
  const shownAbove = new Set([...inUseIds(rows), ...rows.filter((p) => p.status !== "active" && (p.lane === "free" || p.lane === "recommended")).map((p) => p.id)]);
  const visible = rows.filter((p) => matchesQuery(`${p.label} ${p.id}`, q) && (q.trim() !== "" || !shownAbove.has(p.id)));
  // No provider in the link: open the one in use, else the first free or suggested one (no empty pane).
  const firstShown = rows.find((p) => p.status === "active") ?? rows.find((p) => p.lane === "free") ?? rows.find((p) => p.lane === "recommended") ?? rows[0];
  const selected = params.get("provider") ?? (active || firstShown?.id || "");
  const current = rows.find((p) => p.id === selected);
  const ownFields = section.fields.filter((f) => f.group === selected);
  const address = ownFields.find((f) => f.path.endsWith("_base_url"));
  const regions = current?.regions ?? [];
  const [manual, setManual] = React.useState("");
  const url = address ? String(draft.values[address.path] ?? currentValue(address, settings) ?? "") : "";
  const region = manual === selected ? undefined : regions.find((r) => r.base_url === (url || address?.default));
  const keyUrl = regions.length ? region?.key_url : current?.references?.key || current?.keyUrl;
  // Short lists first (no search): the one in use, free or on this machine, then the suggested ones.
  // Everything else sits under "Tất cả nhà cung cấp" with the search field above it.
  const inUse = rows.filter((p) => p.status === "active");
  const free = rows.filter((p) => p.status !== "active" && p.lane === "free");
  const suggested = rows.filter((p) => p.status !== "active" && p.lane !== "free" && p.lane === "recommended");
  const shortGroups = [
    { key: "active", title: t("inUse"), items: inUse },
    { key: "free", title: t("freeGroup"), items: free },
    { key: "suggested", title: t("recommendedGroup"), items: suggested },
  ];
  // State words only where the state differs from normal: a missing key, or a key that is ready.
  const stateWord = (status: ProviderStatus) =>
    status === "configured" ? t("stateReady") : status === "missing" ? t("stateMissingKey") : "";
  const renderRow = (p: (typeof rows)[number]) => (
    <li key={p.id}>
      <Link href={`/settings/${section.id}?provider=${encodeURIComponent(p.id)}`} aria-current={p.id === selected ? "true" : undefined}
        className={`flex items-center justify-between gap-2 rounded-md px-2 py-2 text-sm ${p.id === selected ? "bg-accent-soft" : "hover:bg-hover"}`}>
        <span className="truncate">{p.label}</span>
        {stateWord(p.status) ? <span className={`shrink-0 text-xs ${p.status === "missing" ? "text-warning" : "text-muted-foreground"}`}>{stateWord(p.status)}</span> : null}
      </Link>
    </li>
  );
  const incompleteActive = current?.status === "active" && readiness.get(current.id)?.ready === false;

  return (
    <>
      <div className={`flex min-h-0 w-full flex-col border-border lg:w-72 lg:shrink-0 lg:border-r ${hasDetail ? "hidden lg:flex" : "flex"}`}>
        <ul className="flex flex-none flex-col px-2 pb-2 pt-3">
          {shortGroups.map((g) => g.items.length > 0 && (
            <li key={g.key} className="flex flex-col">
              <span className="px-2 pb-1 pt-3 text-xs text-muted-foreground">{g.title}</span>
              <ul>{g.items.map(renderRow)}</ul>
            </li>
          ))}
        </ul>
        <div className="border-t border-border px-4 pb-2 pt-3 sm:px-6 lg:px-4">
          <span className="px-2 pb-1 text-xs text-muted-foreground">{t("allProviders")}</span>
          <div className="pt-1">
            <Input aria-label={t("providerSearch")} placeholder={t("providerSearch")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </div>
        <ul className="flex max-h-[40vh] min-h-0 flex-col overflow-y-auto px-2 pb-4 lg:flex-1">
          {visible.map(renderRow)}
        </ul>
      </div>

      <section aria-label={t("regionLabel")} tabIndex={0} className={`min-w-0 flex-1 overflow-y-auto px-4 pb-24 pt-5 sm:px-6 lg:px-8 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40 ${hasDetail ? "" : "hidden lg:block"}`}>
        <div className="flex max-w-[640px] flex-col gap-6">
          <button type="button" onClick={onBack} className="flex items-center gap-1 text-sm text-muted-foreground lg:hidden">
            <ArrowLeft className="size-4" aria-hidden />{t("back")}
          </button>
          {!current ? <EmptyState title={t("selectProvider")} /> : (
            <>
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-base font-semibold">{current.label}</h2>
                  {canActivate && current.status !== "active" ? (
                    <Button size="sm" variant="secondary" onClick={() => setDraft((d) => setDraftValue(d, "app.llm_provider", current.id))}>
                      {t("useThisProvider")}
                    </Button>
                  ) : current.status === "active" ? <span className="text-xs font-medium text-foreground">{t("inUse")}</span> : null}
                </div>
                {incompleteActive ? <p className="text-sm text-warning">{t("setupNeeded")}</p> : null}
              </div>
              {address && regions.length > 0 && (
                <Field id="service-region" label={t("region")}>
                  {({ id }) => <Select id={id} value={region?.id ?? "custom"}
                    options={[
                      ...regions.map((r) => ({ value: r.id, label: r.id === "china" ? t("china") : t("globalRegion") })),
                      ...(address.type === "url" ? [{ value: "custom", label: t("custom") }] : []),
                    ]}
                    onValueChange={(value) => {
                      const next = regions.find((r) => r.id === value);
                      setManual(next ? "" : selected);
                      if (next) setDraft((d) => setDraftValue(d, address.path, next.base_url));
                    }} />}
                </Field>
              )}
              {region?.docs_url && <a className="text-sm text-accent underline" target="_blank" rel="noreferrer" href={region.docs_url}>{t("docs")}</a>}
              {ownFields.filter((f) => f !== address || !regions.length || (!region && address.type === "url")).map((f) => (
                <FieldRowFor key={f.path} field={f} settings={settings} draft={draft} setDraft={setDraft} />
              ))}
              {current.hasFields === false && !current.badge ? <p className="text-sm text-muted-foreground">{ta("noKeyProvider")}</p> : null}
              {current.group && current.id !== "local" ? <MaterialGuide key={current.id} provider={current.id} group={current.group} links={current.references} /> : null}
              {current.help ? <p className="text-sm text-muted-foreground">{current.help}</p> : null}
              {current.tip ? <p className="text-sm text-muted-foreground">{current.tip}</p> : null}
              {current.badge ? (
                <p className="text-sm text-muted-foreground">
                  {current.badge === "local" ? t("badgeLocal")
                    : current.badge === "free" ? t(current.needsKey ? "badgeFreeKey" : "badgeFree")
                    : current.badge === "paid" ? t(current.needsKey ? "badgePaidKey" : "badgePaid")
                    : t("badgePriceUnknown")}
                </p>
              ) : null}
              {keyUrl ? (
                <a href={keyUrl} target="_blank" rel="noopener noreferrer" className="self-start text-sm text-accent underline underline-offset-2">
                  {t(current.id === "kimi_code" ? "subscription" : "getKeyLink")}
                </a>
              ) : null}
              {section.id === "llm" && current.id ? (
                <ModelPicker provider={current.id} enabled
                  value={String(draft.values["app." + current.id + "_model_name"] ?? "")}
                  onChange={(v) => setDraft((d) => setDraftValue(d, "app." + current.id + "_model_name", v))} />
              ) : null}
              {section.id === "llm" && current.id ? <LlmConnectionTest key={current.id} provider={current.id} /> : null}
              {current.id === "codex_image" ? (
                <ModelPicker provider="codex_image" kind="image" enabled
                  value={String(draft.values["app.codex_image_model_name"] ?? "")}
                  onChange={(v) => setDraft((d) => setDraftValue(d, "app.codex_image_model_name", v))} />
              ) : null}
              {MUSIC_CHECK_FOR[current.id] ? <MusicConnectionCheck key={current.id} check={MUSIC_CHECK_FOR[current.id]} /> : null}
              {section.id === "llm" && LOGIN_FOR_PROVIDER[current.id] ? <LoginPanel region={region?.id} provider={LOGIN_FOR_PROVIDER[current.id]} /> : null}
            </>
          )}
          {notice ? <p role="status" className="text-sm text-secondary-foreground">{notice.text}</p> : null}
        </div>
      </section>
    </>
  );
}

function SettingsSkeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-3 px-6 pt-6">
      <Skeleton className="h-8 w-48" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

const setupGuides = {
  jalapeno: "sharedGuide", hiapi: "sharedGuide", hotapi: "sharedGuide", beatapi: "sharedGuide",
  useapi: "useGuide", useapi_image: "useGuide", clipcloud_image: "clipGuide", openai_image: "openaiGuide",
  modelflare: "mediaGuide", codex_image: "codexGuide", volcengine_seedance: "arkGuide", metaso_minimax: "metasoGuide",
} as const;

function MaterialGuide({ provider, group, links }: { provider: string; group: string; links: Record<string, string> }) {
  const t = useT(messages);
  const guide = setupGuides[provider as keyof typeof setupGuides];
  return (
    <details className="space-y-2 text-sm text-muted-foreground">
      <summary className="cursor-pointer text-foreground">{t("setup")}</summary>
      <p>{t(group === "stock_video" ? "stockGuide" : group === "ai_image" ? "imageGuide" : "videoGuide")}</p>
      {group !== "stock_video" && <p>{t(guide ?? (links.docs ? "savedKeyGuide" : "keyGuide"))}</p>}
      {provider === "jalapeno" && <p>{t("jalapenoGuide")}</p>}
      {Object.entries(links).map(([name, url]) => name === "key" ? null :
        provider === "jalapeno" ? <p key={name} className="break-all">{name} · {url}</p> :
        <a key={name} className="block text-accent underline" href={url} target="_blank" rel="noreferrer">{t(name === "assets" ? "assets" : "docs")}</a>)}
    </details>
  );
}
