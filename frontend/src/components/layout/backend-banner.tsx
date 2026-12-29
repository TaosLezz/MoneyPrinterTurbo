"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { useBackendHealth } from "@/lib/api/health";
import { ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { shellMessages } from "./messages";

/**
 * Calm notice when the video engine cannot be reached. Recovery is automatic:
 * the health query polls, and when it answers again the other queries refresh.
 * Cached screens stay on screen underneath.
 */
export function BackendBanner() {
  const { error, isError, isSuccess } = useBackendHealth();
  const queryClient = useQueryClient();
  const t = useT(shellMessages);
  const wasDown = useRef(false);
  const offline = isError && error instanceof ApiError && (error.code === "backend_offline" || error.code === "network");

  useEffect(() => {
    if (offline) wasDown.current = true;
    if (isSuccess && wasDown.current) {
      wasDown.current = false;
      void queryClient.invalidateQueries();
      toast.success("Đã kết nối lại với máy chủ.");
    }
  }, [isSuccess, offline, queryClient]);

  if (!offline) return null;
  return (
    <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-warning/40 bg-warning/10 px-4 py-2 text-sm text-foreground">
      <span className="font-medium">{t("offline")}</span>
      <span className="text-muted-foreground">{t("offlineDetail")}</span>
    </div>
  );
}
