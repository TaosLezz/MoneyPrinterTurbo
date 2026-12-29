"use client";

import { useRef, useState } from "react";
import { Box, Trash2 } from "lucide-react";

import { Button, ConfirmDialog, ErrorState, Field, InlineAlert, Input, NumberField, Select, Skeleton } from "@/components/ui";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { MODEL_MAX_MEGABYTES_DEFAULT, isGlbFile, stemOf } from "../logic";
import { sendModelFile, useAddModel, useDeleteModel, useModelGuide, useModels, type ModelItem } from "./api";
import { modelMessages } from "./messages";

export function ModelsPanel() {
  const t = useT(modelMessages);
  return (
    <div className="flex flex-col gap-6">
      <p className="max-w-prose text-sm leading-6 text-muted-foreground">{t("intro")}</p>
      {/* The library scrolls inside its own column; adding a model stays in view beside it. */}
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 lg:max-h-[calc(100dvh-15rem)] lg:overflow-y-auto lg:pr-2">
          <ModelList />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <AddModel />
          <Guide />
        </div>
      </div>
    </div>
  );
}

function ModelList() {
  const t = useT(modelMessages);
  const models = useModels();
  const [pending, setPending] = useState<ModelItem | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const remove = useDeleteModel();

  if (models.isPending) return <Skeleton className="h-40 w-full" />;
  if (models.isError) {
    return <ErrorState title={t("loadFailed")} cause={asApiError(models.error).message} retryLabel={t("retry")} onRetry={() => void models.refetch()} />;
  }
  if (models.data.length === 0) return <p className="text-sm text-muted-foreground">{t("listEmpty")}</p>;

  return (
    <>
      {problem ? <InlineAlert tone="danger" title={t("deleteFailed")}>{problem.message}</InlineAlert> : null}
      <ul className="flex flex-col divide-y divide-border border-y border-border">
        {models.data.map((model) => (
          <li key={model.id} className="flex items-start gap-4 py-4">
            <span className="flex size-12 shrink-0 items-center justify-center rounded-md border border-border bg-surface">
              <Box aria-hidden className="size-5 text-muted-foreground" />
            </span>
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="truncate text-sm font-medium">{model.name}</span>
              <span className="text-xs text-muted-foreground">{model.licence_label}</span>
              <span className="break-words text-xs text-muted-foreground">
                {t("author")}: {model.author || "—"}
              </span>
              <span className="break-words text-xs text-muted-foreground">
                {t("credit")}: {model.credit || t("noCredit")}
              </span>
              <span className="font-mono text-xs tabular-nums text-muted-foreground">
                {model.height ? `${model.height} ${t("heightUnit")} · ` : ""}
                {(model.bytes / 1024 / 1024).toFixed(1)} MB
              </span>
            </span>
            <Button variant="ghost" size="sm" icon={<Trash2 />} onClick={() => setPending(model)} className="shrink-0 text-danger">
              {t("delete")}
            </Button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        title={t("deleteTitle", { name: pending?.name ?? "" })}
        description={t("deleteDescription")}
        confirmLabel={t("deleteConfirm", { name: pending?.name ?? "" })}
        danger
        loading={remove.isPending}
        onConfirm={() => {
          if (!pending) return;
          remove.mutate(pending.id, {
            onSuccess: () => setPending(null),
            onError: (error) => {
              setProblem(asApiError(error));
              setPending(null);
            },
          });
        }}
      />
    </>
  );
}

function AddModel() {
  const t = useT(modelMessages);
  const guide = useModelGuide();
  const add = useAddModel();
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [author, setAuthor] = useState("");
  const [licence, setLicence] = useState("");
  const [source, setSource] = useState("");
  const [height, setHeight] = useState<number | null>(null);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const megabytes = guide.data?.max_megabytes ?? MODEL_MAX_MEGABYTES_DEFAULT;
  const licences = guide.data?.licences ?? {};
  const licenceCode = licence || Object.keys(licences)[0] || "unknown";

  const choose = (next: File | null) => {
    setNotice(null);
    setProblem(null);
    setFileProblem(null);
    if (!next) return setFile(null);
    if (!isGlbFile(next.name)) {
      setFile(null);
      return setFileProblem(t("fileWrong"));
    }
    if (next.size > megabytes * 1024 * 1024) {
      setFile(null);
      return setFileProblem(t("fileBig", { megabytes }));
    }
    setFile(next);
    if (!name) setName(stemOf(next.name));
  };

  const submit = async () => {
    if (!file) return;
    setNotice(null);
    setProblem(null);
    setUploading(true);
    const controller = new AbortController();
    try {
      const sent = await sendModelFile(file, { signal: controller.signal, onProgress: () => undefined });
      setUploading(false);
      add.mutate(
        { upload_id: sent.id, name, author, licence: licenceCode, source, height },
        {
          onSuccess: () => {
            setNotice(t("added"));
            setFile(null);
            setName("");
            setAuthor("");
            setSource("");
            setHeight(null);
            if (fileInput.current) fileInput.current.value = "";
          },
          onError: (error) => setProblem(asApiError(error)),
        },
      );
    } catch (error) {
      setUploading(false);
      setProblem(asApiError(error));
    }
  };

  const busy = uploading || add.isPending;
  return (
    <section aria-labelledby="add-model" className="flex flex-col gap-4">
      <h2 id="add-model" className="text-sm font-medium">{t("addTitle")}</h2>
      <div className="grid gap-5">
        <Field id="model-file" label={t("file")} hint={t("fileHelp", { megabytes })} error={fileProblem ?? undefined}>
          <input
            id="model-file"
            ref={fileInput}
            type="file"
            accept=".glb,model/gltf-binary"
            disabled={busy}
            onChange={(event) => choose(event.target.files?.[0] ?? null)}
            className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-sm"
          />
        </Field>
        <Field id="model-name" label={t("name")} hint={t("nameHelp")}>
          <Input className="max-sm:h-10" id="model-name" value={name} onChange={(event) => setName(event.target.value)} maxLength={80} disabled={busy} />
        </Field>
        <Field id="model-licence" label={t("licence")} hint={t("licenceHelp")}>
          <Select
            id="model-licence"
            value={licenceCode}
            onValueChange={(value) => setLicence(value)}
            disabled={busy || guide.isPending}
            options={Object.entries(licences).map(([code, label]) => ({ value: code, label }))}
          />
        </Field>
        <Field id="model-author" label={t("authorLabel")} hint={t("credit")}>
          <Input className="max-sm:h-10" id="model-author" value={author} onChange={(event) => setAuthor(event.target.value)} maxLength={120} disabled={busy} />
        </Field>
        <Field id="model-source" label={t("sourceLabel")}>
          <Input className="max-sm:h-10" id="model-source" value={source} onChange={(event) => setSource(event.target.value)} maxLength={500} disabled={busy} />
        </Field>
        <Field id="model-height" label={t("height")}>
          <NumberField id="model-height" value={height} onValueChange={setHeight} min={0.01} max={200} step={0.1} precision={2} unit={t("heightUnit")} disabled={busy} />
        </Field>
      </div>
      {notice ? <InlineAlert tone="success">{notice}</InlineAlert> : null}
      {problem ? <InlineAlert tone="danger">{problem.message}{problem.hint ? ` ${problem.hint}` : ""}</InlineAlert> : null}
      <div className="flex justify-end">
        <Button disabled={!file || busy} loading={busy} onClick={() => void submit()}>
          {busy ? (uploading ? t("uploading") : t("adding")) : t("add")}
        </Button>
      </div>
    </section>
  );
}

function Guide() {
  const t = useT(modelMessages);
  const guide = useModelGuide();
  if (!guide.data) return null;
  const { formats, tips, licences } = guide.data;
  return (
    <details>
      <summary className="cursor-pointer text-sm font-medium">{t("guide")}</summary>
      <div className="mt-3 flex max-w-prose flex-col gap-3 text-sm leading-6 text-muted-foreground">
        <p>{t("guideFormats", { formats: formats.join(", ") })}</p>
        <p>
          {t("guideLimits", {
            megabytes: guide.data.max_megabytes,
            triangles: guide.data.max_triangles.toLocaleString("vi-VN"),
            pixels: guide.data.max_texture_pixels.toLocaleString("vi-VN"),
          })}
        </p>
        <ul className="list-disc pl-5">
          {tips.map((tip) => (
            <li key={tip}>{tip}</li>
          ))}
        </ul>
        <p className="font-medium text-foreground">{t("licencesTitle")}</p>
        <ul className="list-disc pl-5">
          {Object.entries(licences).map(([code, label]) => (
            <li key={code}>{label}</li>
          ))}
        </ul>
      </div>
    </details>
  );
}
