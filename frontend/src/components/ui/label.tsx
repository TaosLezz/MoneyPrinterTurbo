import * as React from "react";
import { cn } from "@/lib/utils/cn";

export function Label({ className, ref, ...props }: React.ComponentProps<"label"> & { ref?: React.Ref<HTMLLabelElement> }) {
  return <label ref={ref} className={cn("text-sm font-medium leading-5 text-secondary-foreground", className)} {...props} />;
}
