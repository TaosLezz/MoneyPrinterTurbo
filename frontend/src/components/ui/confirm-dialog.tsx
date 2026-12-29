"use client";
import * as React from "react";
import { Button } from "./button";
import { Dialog, DialogContent } from "./dialog";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

export type ConfirmDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Names the object, e.g. "Xóa video «Biển Đông»?". */
  title: string;
  description?: string;
  confirmLabel: string;
  cancelLabel?: string;
  /** Danger actions use the red button and need a clear object name in confirmLabel. */
  danger?: boolean;
  loading?: boolean;
  onConfirm: () => void;
};

export function ConfirmDialog({ open, onOpenChange, title, description, confirmLabel, cancelLabel, danger = false, loading = false, onConfirm }: ConfirmDialogProps) {
  const t = useT(uiMessages);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={title}
        description={description}
        footer={
          <>
            <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={loading}>
              {cancelLabel ?? t("cancel")}
            </Button>
            <Button variant={danger ? "danger" : "primary"} loading={loading} onClick={onConfirm}>
              {confirmLabel}
            </Button>
          </>
        }
      />
    </Dialog>
  );
}
