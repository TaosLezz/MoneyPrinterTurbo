"use client";
import { ExternalLink } from "lucide-react";

import { useT } from "@/i18n";

import { messages } from "./messages";

/** Where to get the Upload-Post key and the publishing user (the old page's help links, same addresses). */
export const UPLOAD_POST_API_KEYS_URL = "https://app.upload-post.com/api-keys";
export const UPLOAD_POST_MANAGE_USERS_URL = "https://app.upload-post.com/manage-users";

export function PublishGuide() {
  const t = useT(messages);
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-secondary-foreground">{t("publishGuide")}</p>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <a href={UPLOAD_POST_API_KEYS_URL} target="_blank" rel="noopener noreferrer"
          className="inline-flex min-h-9 items-center gap-1 text-foreground underline-offset-2 hover:underline">
          <ExternalLink className="size-4" aria-hidden />{t("publishKeysLink")}
        </a>
        <a href={UPLOAD_POST_MANAGE_USERS_URL} target="_blank" rel="noopener noreferrer"
          className="inline-flex min-h-9 items-center gap-1 text-foreground underline-offset-2 hover:underline">
          <ExternalLink className="size-4" aria-hidden />{t("publishUsersLink")}
        </a>
      </div>
      <p className="text-xs text-muted-foreground">{t("publishIrreversible")}</p>
    </div>
  );
}
