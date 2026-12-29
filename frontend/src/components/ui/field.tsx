"use client";
import * as React from "react";
import { cn } from "@/lib/utils/cn";
import { Label } from "./label";

export type FieldRenderProps = { id: string; describedBy?: string; invalid: boolean };

export type FieldProps = {
  id: string;
  label: string;
  hint?: string;
  /** Error text. When set the field is invalid and the error is announced. */
  error?: string;
  required?: boolean;
  /** Label visually hidden, still announced. */
  hideLabel?: boolean;
  className?: string;
  /** Child element or render prop receiving the wiring (works with React Hook Form `register`). */
  children: React.ReactNode | ((props: FieldRenderProps) => React.ReactNode);
};

export function Field({ id, label, hint, error, required, hideLabel, className, children }: FieldProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  const invalid = Boolean(error);
  const content = typeof children === "function" ? children({ id, describedBy, invalid }) : children;
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <Label htmlFor={id} className={cn(hideLabel && "sr-only")}>
        {label}
        {required ? <span className="ml-1 text-danger" aria-hidden>*</span> : null}
      </Label>
      {content}
      {hint && !error ? (
        <p id={hintId} className="text-xs leading-5 text-muted-foreground">{hint}</p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="text-xs leading-5 text-danger">{error}</p>
      ) : null}
    </div>
  );
}
