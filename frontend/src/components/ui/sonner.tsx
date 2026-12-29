"use client";
import { Toaster as SonnerToaster } from "sonner";

/** Themed toaster. Mount once in the app providers. Messages are short Vietnamese sentences. */
export function Toaster() {
  return (
    <SonnerToaster
      position="bottom-right"
      closeButton
      toastOptions={{
        classNames: {
          toast: "!bg-elevated !text-foreground !border-border !shadow-popover !rounded-lg !font-sans !text-sm",
          description: "!text-muted-foreground",
          closeButton: "!bg-elevated !border-border !text-muted-foreground",
        },
      }}
    />
  );
}
