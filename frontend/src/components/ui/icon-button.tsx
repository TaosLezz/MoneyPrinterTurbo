"use client";
import * as React from "react";
import { cn } from "@/lib/utils/cn";
import { Tooltip } from "./tooltip";
import { buttonVariants, type ButtonProps } from "./button";

export type IconButtonProps = Omit<ButtonProps, "children" | "icon"> & {
  /** Required: the accessible name, also shown as tooltip. Vietnamese text. */
  label: string;
  children: React.ReactNode;
  tooltip?: boolean;
};

/** Square at every size: an icon has no text that could give the button its width. */
const SQUARE: Record<string, string> = { sm: "size-8", md: "size-9", lg: "size-10", icon: "size-9" };

export function IconButton({ label, children, tooltip = true, className, variant = "ghost", size = "icon", ref, ...props }: IconButtonProps) {
  const button = (
    <button
      ref={ref}
      type={props.type ?? "button"}
      aria-label={label}
      disabled={props.disabled || props.loading}
      className={cn(buttonVariants({ variant, size: size ?? "icon" }), "px-0", SQUARE[size ?? "icon"], className)}
      {...props}
    >
      {children}
    </button>
  );
  if (!tooltip) return button;
  return <Tooltip content={label}>{button}</Tooltip>;
}
