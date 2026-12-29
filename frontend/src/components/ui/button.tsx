import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export const buttonVariants = cva(
  "inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium transition-[background-color,border-color,color,box-shadow] duration-150 ease-(--ease-standard) disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0 max-sm:min-h-10",
  {
    variants: {
      variant: {
        primary: "bg-accent-strong text-accent-foreground shadow-sm hover:bg-accent disabled:bg-foreground/8 disabled:text-muted-foreground disabled:opacity-100 disabled:shadow-none",
        secondary: "border border-border bg-elevated text-foreground hover:border-border-strong hover:bg-surface",
        outline: "border border-input-border text-foreground hover:border-border-strong hover:bg-surface",
        ghost: "text-secondary-foreground hover:bg-surface hover:text-foreground",
        danger: "border border-danger/40 bg-danger-soft text-danger hover:border-danger hover:bg-danger/20",
      },
      size: {
        sm: "h-8 px-3 text-sm",
        md: "h-9 px-4 text-sm",
        lg: "h-11 px-5 text-base",
        icon: "size-9 px-0",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export type ButtonProps = React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    /** Shows a spinner and blocks clicks. The label stays visible. */
    loading?: boolean;
    /** Leading icon (a Lucide element). */
    icon?: React.ReactNode;
    ref?: React.Ref<HTMLButtonElement>;
  };

export function Button({ className, variant, size, loading = false, icon, disabled, children, ref, type = "button", ...props }: ButtonProps) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    >
      {loading ? <Loader2 className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}
