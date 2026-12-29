"use client";

import * as React from "react";
import { Upload, X, RotateCcw, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { formatFileSize } from "@/lib/format";
import { cn } from "@/lib/utils/cn";
import type { MediaRef } from "./types";
import { translate, useT } from "@/i18n";
import { uiMessages } from "../messages";

export interface FileRules {
  /** Extensions with dot, lower case, for example [".mp4", ".wav"]. */
  accept: string[];
  /** Maximum size in bytes. */
  maxBytes: number;
}

/** Returns a message (Vietnamese unless `t` is given) when the file breaks a rule, otherwise null. */
export function validateFile(
  file: { name: string; size: number },
  rules: FileRules,
  t = translate(uiMessages, "vi"),
): string | null {
  const dot = file.name.lastIndexOf(".");
  const ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!ext || !rules.accept.includes(ext)) {
    return t("fileUnsupported", { ext: ext || t("fileUnknownExt"), accept: rules.accept.join(", ") });
  }
  if (file.size <= 0) return t("fileEmpty");
  if (file.size > rules.maxBytes) {
    return t("fileTooBig", { size: formatFileSize(file.size), max: formatFileSize(rules.maxBytes) });
  }
  return null;
}

export interface UploadProgress {
  /** 0 to 1, or null when the upload cannot tell. */
  fraction: number | null;
}

export type UploadFn = (
  file: File,
  options: { signal: AbortSignal; onProgress: (p: UploadProgress) => void },
) => Promise<MediaRef>;

export interface FileDropProps {
  label: string;
  rules: FileRules;
  upload: UploadFn;
  /** Shown once a file is uploaded. */
  value?: MediaRef | null;
  onUploaded?: (media: MediaRef) => void;
  onCancel?: () => void;
  disabled?: boolean;
  className?: string;
  hint?: string;
}

type Phase =
  | { type: "idle" }
  | { type: "uploading"; name: string; fraction: number | null }
  | { type: "error"; message: string; name: string };

/** Drag and drop, picker and paste. Checks type and size before upload. Shows progress, cancel, and replace. */
export function FileDrop({ label, rules, upload, value, onUploaded, onCancel, disabled = false, className, hint }: FileDropProps) {
  const t = useT(uiMessages);
  const [phase, setPhase] = React.useState<Phase>({ type: "idle" });
  const [dragging, setDragging] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const controller = React.useRef<AbortController | null>(null);
  const [lastFile, setLastFile] = React.useState<File | null>(null);
  const acceptAttr = rules.accept.join(",");

  React.useEffect(() => () => controller.current?.abort(), []);

  const start = React.useCallback(
    async (file: File) => {
      setLastFile(file);
      const problem = validateFile(file, rules, t);
      if (problem) {
        setPhase({ type: "error", message: problem, name: file.name });
        return;
      }
      const ac = new AbortController();
      controller.current?.abort();
      controller.current = ac;
      setPhase({ type: "uploading", name: file.name, fraction: null });
      try {
        const media = await upload(file, {
          signal: ac.signal,
          onProgress: ({ fraction }) => setPhase({ type: "uploading", name: file.name, fraction }),
        });
        if (ac.signal.aborted) return;
        setPhase({ type: "idle" });
        onUploaded?.(media);
      } catch (error) {
        if (ac.signal.aborted) {
          setPhase({ type: "idle" });
          return;
        }
        const message = error instanceof Error && error.message ? error.message : t("uploadFailed");
        setPhase({ type: "error", message, name: file.name });
      }
    },
    [rules, upload, onUploaded, t],
  );

  const cancel = () => {
    controller.current?.abort();
    setPhase({ type: "idle" });
    onCancel?.();
  };

  const onDrop = (event: React.DragEvent) => {
    event.preventDefault();
    setDragging(false);
    if (disabled) return;
    const file = event.dataTransfer.files?.[0];
    if (file) void start(file);
  };

  const onPaste = (event: React.ClipboardEvent) => {
    if (disabled) return;
    const file = Array.from(event.clipboardData.files)[0];
    if (file) {
      event.preventDefault();
      void start(file);
    }
  };

  const busy = phase.type === "uploading";
  const indeterminate = phase.type === "uploading" && phase.fraction === null;

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <span className="text-sm font-medium text-foreground" id={`${label}-label`}>
        {label}
      </span>
      <div
        role="group"
        aria-labelledby={`${label}-label`}
        tabIndex={disabled ? -1 : 0}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onPaste={onPaste}
        className={cn(
          "flex flex-col items-center justify-center gap-2 rounded-md border border-dashed p-6 text-center focus-visible:outline-2",
          dragging ? "border-accent bg-accent-soft" : "border-input-border",
          disabled && "opacity-60",
        )}
      >
        <Upload className="size-5 text-muted-foreground" aria-hidden />
        <p className="text-sm text-secondary-foreground">{t("dropHere")}</p>
        {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
        <input
          ref={inputRef}
          type="file"
          accept={acceptAttr}
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void start(file);
            e.target.value = "";
          }}
          disabled={disabled}
        />
        <Button variant="secondary" size="sm" disabled={disabled || busy} onClick={() => inputRef.current?.click()}>
          {value ? t("replaceFile") : t("chooseFile")}
        </Button>
      </div>

      {phase.type === "uploading" ? (
        <div className="flex flex-col gap-1" role="status">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="min-w-0 truncate">{t("uploading", { name: phase.name })}</span>
            <Button variant="ghost" size="sm" icon={<X />} onClick={cancel}>
              {t("cancel")}
            </Button>
          </div>
          <div
            role="progressbar"
            aria-label={t("uploadProgress")}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={indeterminate ? undefined : Math.round((phase.fraction ?? 0) * 100)}
            className="h-1 w-full overflow-hidden rounded-xs bg-elevated"
          >
            <div
              className={cn("h-full bg-accent transition-[width] duration-150", indeterminate && "w-1/3 animate-pulse motion-reduce:animate-none")}
              style={indeterminate ? undefined : { width: `${Math.round((phase.fraction ?? 0) * 100)}%` }}
            />
          </div>
        </div>
      ) : null}

      {phase.type === "error" ? (
        <div role="alert" className="flex flex-col gap-2 rounded-sm border border-danger/40 bg-danger-soft p-3 text-sm">
          <p className="text-danger">
            {phase.name}: {phase.message}
          </p>
          {lastFile ? (
            <div>
              <Button variant="secondary" size="sm" icon={<RotateCcw />} onClick={() => void start(lastFile)}>
                {t("retry")}
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}

      {value && phase.type !== "uploading" ? (
        <div className="flex items-center gap-2 text-sm">
          <CheckCircle2 className="size-4 text-success" aria-hidden />
          <span className="min-w-0 truncate">{t("uploaded", { name: value.name })}</span>
          {value.size ? <span className="font-mono text-xs tabular-nums text-muted-foreground">{formatFileSize(value.size)}</span> : null}
        </div>
      ) : null}
    </div>
  );
}
