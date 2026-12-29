"use client";
import * as React from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./button";

export function Pagination({ page, pageCount, onPageChange, labels }: { page: number; pageCount: number; onPageChange: (p: number) => void; labels: { previous: string; next: string; summary: (page: number, total: number) => string; navLabel: string } }) {
  return (
    <nav aria-label={labels.navLabel} className="flex items-center justify-between gap-3">
      <span className="font-mono text-sm tabular-nums text-muted-foreground">{labels.summary(page, pageCount)}</span>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => onPageChange(page - 1)} icon={<ChevronLeft aria-hidden />}>
          {labels.previous}
        </Button>
        <Button size="sm" variant="secondary" disabled={page >= pageCount} onClick={() => onPageChange(page + 1)}>
          {labels.next}
          <ChevronRight aria-hidden />
        </Button>
      </div>
    </nav>
  );
}
