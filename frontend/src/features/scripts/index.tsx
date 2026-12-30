"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Copy, EllipsisVertical, FileText, Plus, RotateCcw, Sparkles, Trash2 } from "lucide-react";

import { Page, PageWorkspace } from "@/components/layout/page";
import { Button, ConfirmDialog, EmptyState, ErrorState, IconButton, InlineAlert, Panel, SegmentedControl, Skeleton, Input } from "@/components/ui";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useDeleteScript, useDuplicateScript, useRestoreScript, useSaveScript, useScript, useScriptList, useScriptOptions, useTrash, type ScriptSummary, type TrashItem, type ScriptOptions } from "./api";
import { ScriptEditor, type ScriptPanel } from "./editor";
import { EMPTY_DOC } from "./editor-model";
import { messages } from "./messages";

export function ScriptsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <ScriptsScreen />
    </Suspense>
  );
}

function ScriptsScreen() {
  const t = useT(messages);
  const router = useRouter();
  const params = useSearchParams();
  const selected = params.get("id");
  const [tab, setTab] = useState<"scripts" | "trash">("scripts");
  const [query, setQuery] = useState("");
  const debounced = useDebouncedValue(query, 250);
  const list = useScriptList(debounced.trim());
  const trash = useTrash();
  const options = useScriptOptions();
  const create = useSaveScript();
  const [problem, setProblem] = useState<string | null>(null);

  const openPanel = params.get("panel");
  const initialPanel: ScriptPanel = openPanel === "import" || openPanel === "ai" ? openPanel : null;
  const open = (id: string, panel?: ScriptPanel) =>
    router.replace(`/scripts?id=${encodeURIComponent(id)}${panel ? `&panel=${panel}` : ""}`, { scroll: false });

  const newest = list.data?.items[0]?.id;
  useEffect(() => {
    // On wide screens the editor is never empty: open the newest script once when nothing is selected.
    if (selected || !newest || tab !== "scripts") return;
    if (!window.matchMedia("(min-width: 1024px)").matches) return;
    router.replace(`/scripts?id=${encodeURIComponent(newest)}`, { scroll: false });
  }, [selected, newest, tab, router]);

  const newScript = async (panel?: ScriptPanel) => {
    setProblem(null);
    try {
      const record = await create.mutateAsync({ id: null, doc: { ...EMPTY_DOC, title: t("untitled") }, baseRevision: null });
      open(record.id, panel);
    } catch (error) {
      setProblem(mutationErrorText(error));
    }
  };

  // Nothing written yet: the ways to begin are the page, also on a phone where the list normally stands alone.
  const nothingYet = !selected && !debounced.trim() && list.data?.items.length === 0;

  return (
    <PageWorkspace>
      <Page width="full" className="lg:min-h-0 lg:overflow-hidden">
        {problem ? <InlineAlert tone="danger">{problem}</InlineAlert> : null}
        <div className="grid min-h-0 flex-1 content-start gap-6 lg:grid-cols-[260px_minmax(0,1fr)] lg:content-stretch">
          <aside className={`${selected ? "hidden" : "flex"} min-h-0 flex-col gap-3 lg:flex lg:overflow-y-auto`} aria-label={t("tabScripts")}>
            <Button variant={selected ? "secondary" : "primary"} size="sm" className={`self-start lg:w-full ${selected ? "" : nothingYet ? "hidden" : "lg:hidden"}`} icon={<Plus aria-hidden className="size-4" />} loading={create.isPending} onClick={() => void newScript()}>
              {t("newScript")}
            </Button>
            <SegmentedControl
              label={t("tabScripts")}
              value={tab}
              onValueChange={(value) => setTab(value as "scripts" | "trash")}
              options={[
                { value: "scripts", label: t("tabScripts") },
                { value: "trash", label: t("tabTrash") },
              ]}
              fullWidth
            />
            {tab === "scripts" ? (
              <>
                <Input aria-label={t("search")} placeholder={t("search")} value={query} onChange={(event) => setQuery(event.target.value)} type="search" />
                <ScriptList
                  summaries={list.data?.items}
                  loading={list.isPending}
                  error={list.isError ? asApiError(list.error) : null}
                  retry={() => void list.refetch()}
                  searching={debounced.trim() !== ""}
                  selected={selected}
                  onOpen={(id) => open(id)}
                />
              </>
            ) : (
              <TrashList items={trash.data?.items} loading={trash.isPending} error={trash.isError ? asApiError(trash.error) : null} retry={() => void trash.refetch()} />
            )}
          </aside>
          <section className={`${selected ? "flex" : nothingYet ? "order-first flex lg:order-none" : "hidden"} min-h-0 min-w-0 flex-col lg:flex`} aria-label={t("title")}>
            {selected ? (
              <Opened key={selected} id={selected} options={options.data} initialPanel={initialPanel} onBack={() => router.replace("/scripts", { scroll: false })} />
            ) : (
              <StartChoices title={nothingYet ? t("startHint") : t("chooseOne")} onNew={(panel) => void newScript(panel)} busy={create.isPending} />
            )}
          </section>
        </div>
      </Page>
    </PageWorkspace>
  );
}

/** The ways to begin when no script is open: a blank script, pasted text, or text written by AI. */
function StartChoices({ title, onNew, busy }: { title: string; onNew: (panel?: ScriptPanel) => void; busy: boolean }) {
  const t = useT(messages);
  return (
    <div className="flex flex-col items-start gap-4 rounded-lg border border-dashed border-border p-8">
      <p className="text-sm text-muted-foreground">{title}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" size="sm" icon={<Plus aria-hidden className="size-4" />} loading={busy} onClick={() => onNew()}>{t("newScript")}</Button>
        <Button variant="secondary" size="sm" icon={<FileText aria-hidden className="size-4" />} disabled={busy} onClick={() => onNew("import")}>{t("importText")}</Button>
        <Button variant="secondary" size="sm" icon={<Sparkles aria-hidden className="size-4" />} disabled={busy} onClick={() => onNew("ai")}>{t("writeWithAi")}</Button>
      </div>
    </div>
  );
}

function Opened({ id, options, initialPanel, onBack }: { id: string; options: ScriptOptions | undefined; initialPanel: ScriptPanel; onBack: () => void }) {
  const t = useT(messages);
  const record = useScript(id);
  if (record.isPending) return <Skeleton className="h-96 w-full" />;
  if (record.isError) {
    const error = asApiError(record.error);
    return <ErrorState title={t("loadFailed")} cause={error.message} hint={error.hint} onRetry={() => void record.refetch()} retryLabel={t("tryAgain")} />;
  }
  return (
    <>
      <button type="button" onClick={onBack} className="mb-3 self-start text-sm text-accent underline underline-offset-4 lg:hidden">{t("tabScripts")}</button>
      <ScriptEditor record={record.data} options={options} initialPanel={initialPanel} />
    </>
  );
}

function ScriptList({
  summaries,
  loading,
  error,
  retry,
  searching,
  selected,
  onOpen,
}: {
  summaries: ScriptSummary[] | undefined;
  loading: boolean;
  error: ReturnType<typeof asApiError> | null;
  retry: () => void;
  searching: boolean;
  selected: string | null;
  onOpen: (id: string) => void;
}) {
  const t = useT(messages);
  const duplicate = useDuplicateScript();
  const remove = useDeleteScript();
  const [pendingDelete, setPendingDelete] = useState<ScriptSummary | null>(null);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  if (loading) return <Skeleton className="h-64 w-full" />;
  if (error) return <ErrorState title={error.message} cause={error.hint} onRetry={retry} retryLabel={t("tryAgain")} />;
  if (!summaries || summaries.length === 0) {
    return <p className="px-1 py-2 text-sm text-muted-foreground">{searching ? t("noMatch") : t("empty")}</p>;
  }
  return (
    <>
      <ul className="flex flex-col divide-y divide-border border-y border-border" aria-label={t("tabScripts")}>
        {summaries.map((item) => (
          <li key={item.id} className="group flex items-center gap-2 py-2.5">
            <button type="button" onClick={() => onOpen(item.id)} aria-current={selected === item.id ? "true" : undefined}
              className={`min-w-0 flex-1 rounded-md px-2 py-1 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 ${selected === item.id ? "bg-surface-muted" : "hover:bg-surface-muted"}`}>
              <span className="block truncate text-sm font-medium text-foreground">{item.title || t("untitled")}</span>
              <span className="block truncate text-xs text-muted-foreground">
                {[item.topic || null, t("scenes", { count: item.line_count })].filter(Boolean).join(" · ")}
              </span>
            </button>
            {/* Phones: one menu button; desktop: the two icons appear on hover or keyboard focus. */}
            <div className="relative shrink-0 md:hidden">
              <IconButton label={t("moreActions")} aria-expanded={menuFor === item.id} onClick={() => setMenuFor(menuFor === item.id ? null : item.id)}>
                <EllipsisVertical aria-hidden className="size-4" />
              </IconButton>
              {menuFor === item.id ? (
                <div className="absolute right-0 top-full z-20 mt-1 flex w-40 flex-col rounded-lg border border-border bg-surface p-1 shadow-md">
                  <button type="button" className="rounded-md px-3 py-2 text-left text-sm hover:bg-surface-muted"
                    onClick={() => { setMenuFor(null); duplicate.mutate(item.id, { onSuccess: (copy) => onOpen(copy.id) }); }}>{t("duplicate")}</button>
                  <button type="button" className="rounded-md px-3 py-2 text-left text-sm text-danger hover:bg-surface-muted"
                    onClick={() => { setMenuFor(null); setPendingDelete(item); }}>{t("delete")}</button>
                </div>
              ) : null}
            </div>
            <div className="hidden shrink-0 gap-1 md:flex md:opacity-0 md:transition-opacity md:group-hover:opacity-100 md:group-focus-within:opacity-100">
              <IconButton label={t("duplicate")} onClick={() => duplicate.mutate(item.id, { onSuccess: (copy) => onOpen(copy.id) })}>
                <Copy aria-hidden className="size-4" />
              </IconButton>
              <IconButton label={t("delete")} onClick={() => setPendingDelete(item)}>
                <Trash2 aria-hidden className="size-4" />
              </IconButton>
            </div>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        title={t("deleteTitle")}
        description={t("deleteDescription")}
        confirmLabel={t("confirmDelete")}
        cancelLabel={t("cancel")}
        danger
        loading={remove.isPending}
        onConfirm={() => {
          if (!pendingDelete) return;
          remove.mutate(pendingDelete.id, { onSuccess: () => setPendingDelete(null) });
        }}
      />
    </>
  );
}

function TrashList({ items, loading, error, retry }: { items: TrashItem[] | undefined; loading: boolean; error: ReturnType<typeof asApiError> | null; retry: () => void }) {
  const t = useT(messages);
  const restore = useRestoreScript();
  const [problem, setProblem] = useState<string | null>(null);
  if (loading) return <Skeleton className="h-40 w-full" />;
  if (error) return <ErrorState title={error.message} cause={error.hint} onRetry={retry} retryLabel={t("tryAgain")} />;
  if (!items || items.length === 0) return <EmptyState title={t("trashEmpty")} />;
  return (
    <ul className="flex flex-col gap-1.5">
      {problem ? <li><InlineAlert tone="danger">{problem}</InlineAlert></li> : null}
      {items.map((item) => (
        <li key={item.trash_id}>
          <Panel className="flex items-center gap-2 p-2">
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-foreground">{item.title || t("untitled")}</span>
              <span className="block text-xs text-muted-foreground">{t("scenes", { count: item.line_count })}</span>
            </span>
            <Button variant="secondary" size="sm" icon={<RotateCcw aria-hidden className="size-4" />} loading={restore.isPending}
              onClick={() => restore.mutate(item.trash_id, { onError: (e) => setProblem(mutationErrorText(e)) })}>
              {t("restore")}
            </Button>
          </Panel>
        </li>
      ))}
    </ul>
  );
}
