"use client";
import * as React from "react";
import { Button, ConfirmDialog, Field, Input, InlineAlert, Sheet, SheetContent } from "@/components/ui";
import { ApiError } from "@/lib/api/errors";
import { formatDateTime } from "@/lib/format";
import { useT } from "@/i18n";
import { useAddSource, useBackup, useLibrarySources, useRemoveSource, useWorkerAction, type SourceOut } from "./api";
import { messages } from "./messages";

export interface SourcesSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Folders the library reads, add and stop, scanner state, pause, rescan and backup. */
export function SourcesSheet({ open, onOpenChange }: SourcesSheetProps) {
  const t = useT(messages);
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent title={t("sourcesTitle")}>
        {open ? <SourcesBody /> : null}
      </SheetContent>
    </Sheet>
  );
}

export function SourcesBody() {
  const t = useT(messages);
  const query = useLibrarySources();
  const add = useAddSource();
  const remove = useRemoveSource();
  const worker = useWorkerAction();
  const backup = useBackup();
  const [path, setPath] = React.useState("");
  const [pendingRemove, setPendingRemove] = React.useState<SourceOut | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const errorText = (err: unknown) => (err instanceof ApiError ? err.message : t("errorHint"));
  const data = query.data;

  return (
    <div className="flex min-h-0 flex-col gap-5 overflow-y-auto">
      <h2 className="sr-only">{t("sourcesTitle")}</h2>
      <p className="text-sm text-muted-foreground">{t("sourcesIntro")}</p>

      <section aria-label={t("scanStatus")} className="flex flex-col gap-1 text-sm">
        <p className="text-foreground" role="status">{data ? data.status : t("loading")}</p>
        <p className="text-xs text-muted-foreground">
          {data?.last_scan_at ? t("lastScan", { time: formatDateTime(new Date(data.last_scan_at)) }) : null}
          {data?.paused ? ` · ${t("paused")}` : ""}
        </p>
        <div className="flex flex-wrap gap-2 pt-2">
          <Button size="sm" variant="secondary" loading={worker.isPending && worker.variables === (data?.paused ? "resume" : "pause")} onClick={() => worker.mutate(data?.paused ? "resume" : "pause")} disabled={!data}>
            {data?.paused ? t("resume") : t("pause")}
          </Button>
          <Button size="sm" variant="secondary" loading={worker.isPending && worker.variables === "rescan"} onClick={() => worker.mutate("rescan")} disabled={!data}>
            {t("rescan")}
          </Button>
          <Button size="sm" variant="secondary" loading={backup.isPending} onClick={() => backup.mutate(undefined, { onSuccess: (b) => setNotice(t("backupDone", { name: b.file_name })) })}>
            {t("backup")}
          </Button>
        </div>
        {notice ? <p className="pt-1 text-xs text-success">{notice}</p> : null}
        {backup.isError ? <p role="alert" className="pt-1 text-xs text-danger">{errorText(backup.error)}</p> : null}
      </section>

      <section aria-label={t("sources")} className="flex flex-col divide-y divide-border border-y border-border">
        {(data?.sources ?? []).map((source) => (
          <div key={source.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-foreground">{source.label}</p>
              <p className="text-xs text-muted-foreground">
                {source.online ? t("online") : t("offline")} · {t("files", { count: source.files })}
                {source.builtin ? ` · ${t("builtin")}` : ""}
              </p>
              {source.error ? <p className="text-xs text-warning">{source.error}</p> : null}
            </div>
            {source.can_remove ? (
              <Button size="sm" variant="ghost" onClick={() => setPendingRemove(source)}>
                {t("stopWatch")}
              </Button>
            ) : null}
          </div>
        ))}
      </section>

      {data?.errors.length ? (
        <InlineAlert tone="warning">
          {data.errors.map((e) => <p key={e}>{e}</p>)}
        </InlineAlert>
      ) : null}

      <form
        className="flex flex-col gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setNotice(null);
          add.mutate(path, { onSuccess: () => setPath("") });
        }}
      >
        <Field id="lib-folder" label={t("addFolder")} hint={t("folderHint")} error={add.isError ? errorText(add.error) : undefined}>
          <div className="flex gap-2">
            <Input id="lib-folder" size="sm" mono value={path} placeholder={t("folderPlaceholder")} onChange={(e) => setPath(e.target.value)} invalid={add.isError} />
            <Button type="submit" size="sm" variant="secondary" disabled={!path.trim()} loading={add.isPending}>
              {t("addFolder")}
            </Button>
          </div>
        </Field>
      </form>

      <ConfirmDialog
        open={pendingRemove !== null}
        onOpenChange={(open) => !open && setPendingRemove(null)}
        title={t("stopWatchTitle")}
        description={t("stopWatchBody")}
        confirmLabel={t("stopWatchConfirm")}
        loading={remove.isPending}
        onConfirm={() => {
          if (!pendingRemove) return;
          remove.mutate(pendingRemove.id, { onSuccess: () => setPendingRemove(null) });
        }}
      />
    </div>
  );
}
