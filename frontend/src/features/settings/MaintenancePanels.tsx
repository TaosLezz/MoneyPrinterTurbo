"use client";
import * as React from "react";

import { Button, Checkbox, EmptyState, Skeleton } from "@/components/ui";
import { useT } from "@/i18n";

import type { components } from "@/lib/api/schema";

import { useCaches, useClearCache, useDiskStatus, useStudioStatus } from "./api";
import { messages } from "./messages";
import { actionMessages } from "./messages-actions";
import { formatBytes } from "./model";

const RANGE_KEYS: Record<string, "range7" | "range30" | "range90" | "rangeAll"> = { "7": "range7", "30": "range30", "90": "range90", all: "rangeAll" };

export function CachesPanel() {
  const t = useT(actionMessages);
  const caches = useCaches();
  const data = caches.data as components["schemas"]["CachesOut"] | undefined;
  const clear = useClearCache();
  const [range, setRange] = React.useState<string>("all");
  const [confirmed, setConfirmed] = React.useState(false);
  const [result, setResult] = React.useState<{ tone: "success" | "warning"; text: string } | null>(null);
  if (caches.isPending) return <Skeleton className="h-40 w-full" />;
  if (!data) return <p role="alert" className="text-sm text-danger">{t("cachesLoadFailed")}</p>;
  const names: Record<string, string> = { video: t("cachesVideo"), material_search: t("cachesSearch") };
  return (
    <section aria-labelledby="caches-title" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h3 id="caches-title" className="text-sm font-medium">{t("cachesTitle")}</h3>
        <p className="text-sm text-muted-foreground">{t("cachesHelp")}</p>
      </div>
      <ul className="divide-y divide-border border-y border-border">
        {data.caches.map((c) => (
          <li key={c.cache} className="flex items-center justify-between gap-3 py-2.5 text-sm">
            <span>{names[c.cache] ?? c.cache}</span>
            <span className="tabular-nums text-muted-foreground">
              {c.file_count === 0 ? t("cachesNone") : `${t("cachesCount", { count: c.file_count })} · ${formatBytes(c.total_size)}`}
            </span>
          </li>
        ))}
      </ul>
      <div role="radiogroup" aria-label={t("cachesRange")} className="flex flex-wrap gap-2">
        {Object.entries(RANGE_KEYS).map(([value, key]) => (
          <button key={value} type="button" role="radio" aria-checked={range === value} onClick={() => { setRange(value); setConfirmed(false); }}
            className={`min-h-9 rounded-md border px-3 text-sm transition-colors duration-150 ${range === value ? "border-accent bg-accent-soft text-foreground" : "border-border text-muted-foreground hover:text-foreground"}`}>
            {t(key)}
          </button>
        ))}
      </div>
      <label className="flex items-start gap-2 text-sm text-secondary-foreground">
        <Checkbox checked={confirmed} onCheckedChange={(v) => setConfirmed(v === true)} />
        <span>{t("cachesConfirm")}</span>
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="danger" disabled={!confirmed} loading={clear.isPending}
          onClick={async () => {
            setResult(null);
            const days = range === "all" ? null : Number(range);
            const outcome = await Promise.all(data.caches.map((c) => clear.mutateAsync({ cache: c.cache, maxAgeDays: days })));
            const removed = outcome.reduce((n, o) => n + o.deleted_count, 0);
            const bytes = outcome.reduce((n, o) => n + o.deleted_size, 0);
            const failed = outcome.reduce((n, o) => n + o.failed_count, 0);
            setConfirmed(false);
            setResult(failed > 0 ? { tone: "warning", text: t("cachesFailed", { count: failed }) } : { tone: "success", text: t("cachesDone", { count: removed, size: formatBytes(bytes) }) });
          }}>
          {t("cachesClear")}
        </Button>
        <Button variant="ghost" onClick={() => void caches.refetch()}>{t("cachesRefresh")}</Button>
      </div>
      {result ? <p role="status" aria-live="polite" className={`text-sm ${result.tone === "success" ? "text-success" : "text-warning"}`}>{result.text}</p> : null}
    </section>
  );
}

type Gpu = { name: string; load_percent: number | null; vram_used_mb: number; vram_total_mb: number };
type Cap = { id: string; label: string; state: string; detail: string; hint: string };
type Folder = { key: string; label: string; where: string; exists: boolean };
type StudioView = Omit<components["schemas"]["StudioStatusOut"], "gpu" | "capabilities" | "vn_folders" | "comfyui" | "desktop"> & {
  gpu: Gpu | null;
  capabilities: Cap[];
  vn_folders: Folder[];
  comfyui: { note: string };
  desktop: { available: boolean; note: string };
};

/** Free space per disk: one line with a thin meter, amber when low (the shell notice links here). */
function DiskSpace() {
  const t = useT(actionMessages);
  const disks = useDiskStatus();
  const list = (disks.data?.disks ?? []) as { label: string; free_gb: number; total_gb: number; low: boolean }[];
  if (disks.isPending) return <Skeleton className="h-10 w-full" />;
  if (list.length === 0) return null;
  return (
    <section id="disks" aria-labelledby="disk-title" className="flex flex-col gap-2">
      <h3 id="disk-title" className="text-sm font-medium">{t("diskTitle")}</h3>
      <ul className="flex flex-col gap-2">
        {list.map((disk) => {
          const used = disk.total_gb > 0 ? Math.min(100, Math.max(0, 100 - (disk.free_gb / disk.total_gb) * 100)) : 0;
          return (
            <li key={disk.label} className="flex flex-col gap-1 text-sm">
              <span className="flex justify-between gap-3">
                <span>{disk.label}</span>
                <span className={`tabular-nums ${disk.low ? "text-warning" : "text-muted-foreground"}`}>
                  {t("diskFree", { free: disk.free_gb.toFixed(1), total: disk.total_gb.toFixed(1) })}
                </span>
              </span>
              <span role="meter" aria-label={disk.label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(used)}
                className="h-1 w-full overflow-hidden rounded-full bg-border">
                <span className={`block h-full ${disk.low ? "bg-warning" : "bg-accent"}`} style={{ width: `${used}%` }} />
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function StudioPanel() {
  const t = useT(actionMessages);
  const labels = useT(messages);
  const status = useStudioStatus();
  if (status.isPending) return <Skeleton className="h-40 w-full" />;
  const d = status.data as StudioView | undefined;
  if (!d) return <EmptyState title={t("studioEmpty")} />;
  const stateLabel = (s: string) => (s === "ready" ? t("stateReady") : s === "missing" ? t("stateMissing") : t("stateUnknown"));
  return (
    <section aria-labelledby="studio-title" className="flex flex-col gap-5">
      <DiskSpace />
      {d.web_port ? <p className="text-sm">{labels("serverPort")} <span className="font-mono">{d.web_port}</span></p> : null}
      <div className="flex flex-col gap-1">
        <h3 id="studio-title" className="text-sm font-medium">{t("studioTitle")}</h3>
        <p className="text-sm text-muted-foreground">{t("studioNote")}</p>
      </div>
      <ul className="divide-y divide-border border-y border-border">
        {d.gpu ? (
          <li className="flex flex-col gap-0.5 py-2.5 text-sm">
            <span>{t("studioGpu")}: {d.gpu.name}</span>
            <span className="tabular-nums text-muted-foreground">
              {d.gpu.load_percent != null ? t("studioGpuLoad", { load: d.gpu.load_percent, used: d.gpu.vram_used_mb, total: d.gpu.vram_total_mb }) : `VRAM ${d.gpu.vram_used_mb}/${d.gpu.vram_total_mb} MB`}
            </span>
          </li>
        ) : null}
        {d.capabilities.map((c) => (
          <li key={c.id} className="flex flex-col gap-0.5 py-2.5 text-sm">
            <span className="flex items-center justify-between gap-3">
              <span>{c.label}</span>
              {c.state !== "ready" ? <span className="text-xs text-warning">{stateLabel(c.state)}</span> : null}
            </span>
            <span className="text-muted-foreground">{c.detail}</span>
            {c.state !== "ready" && c.hint ? <span className="text-muted-foreground">{c.hint}</span> : null}
          </li>
        ))}
      </ul>
      <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">{t("studioFolders")}</h4>
        <ul className="flex flex-col gap-1.5 text-sm">
          {d.vn_folders.map((f) => (
            <li key={f.key} className="flex flex-col">
              <span>{f.label}</span>
              <span className="text-xs text-muted-foreground break-all">{f.where}{f.exists ? "" : t("notYetSuffix")}</span>
            </li>
          ))}
        </ul>
      </div>
      <p className="text-sm text-muted-foreground">{t("studioComfy")}: {d.comfyui.note}</p>
      <p className="text-sm text-muted-foreground">{t("studioDesktop")}: {d.desktop.available ? d.desktop.note : "—"}</p>
    </section>
  );
}
