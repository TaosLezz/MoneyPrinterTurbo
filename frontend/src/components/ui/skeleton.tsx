import * as React from "react";
import { cn } from "@/lib/utils/cn";

/** Placeholder shaped like the content it replaces. Motion is off under reduced-motion. */
export function Skeleton({ className, ...props }: React.ComponentProps<"div">) {
  return <div aria-hidden className={cn("animate-pulse rounded-md bg-elevated motion-reduce:animate-none", className)} {...props} />;
}
