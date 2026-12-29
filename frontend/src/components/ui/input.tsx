import * as React from "react";
import { cva } from "class-variance-authority";
import { cn } from "@/lib/utils/cn";

export const inputVariants = cva(
  "w-full min-w-0 rounded-md border bg-surface text-foreground placeholder:text-muted-foreground transition-[border-color,box-shadow] duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:cursor-not-allowed disabled:opacity-50 aria-[invalid=true]:border-danger aria-[invalid=true]:ring-2 aria-[invalid=true]:ring-danger/25",
  {
    variants: {
      size: {
        sm: "h-8 px-2.5 text-sm",
        md: "h-9 px-3 text-sm",
        lg: "h-11 px-3.5 text-base",
      },
      mono: { true: "font-mono tabular-nums", false: "" },
    },
    defaultVariants: { size: "md", mono: false },
  },
);

export type InputProps = Omit<React.ComponentProps<"input">, "size"> & {
  size?: "sm" | "md" | "lg";
  mono?: boolean;
  /** Marks the field invalid (border, aria-invalid). */
  invalid?: boolean;
  ref?: React.Ref<HTMLInputElement>;
};

export function Input({ className, size, mono, invalid, ref, ...props }: InputProps) {
  return (
    <input
      ref={ref}
      aria-invalid={invalid || undefined}
      className={cn(inputVariants({ size, mono }), "border-input-border", className)}
      {...props}
    />
  );
}
