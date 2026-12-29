"use client";

import { useT } from "@/i18n";
import { messages } from "../messages";
import { Advanced, FieldFrom, type StepCommon } from "./shared";

export function StepExport({ common }: { common: StepCommon }) {
  const t = useT(messages);
  const { form } = common;
  const targets = Array.isArray(form.upload_post_platforms) ? (form.upload_post_platforms as string[]) : [];
  const youtube = targets.includes("youtube");
  return (
    <div className="flex flex-col gap-6">
      <Advanced title={t("uploadPostAuto")}>
        <FieldFrom common={common} param="upload_post_auto_upload" />
        {form.upload_post_auto_upload ? <FieldFrom common={common} param="upload_post_platforms" /> : null}
      </Advanced>
      {youtube ? (
        // YouTube has two settings of its own: they show as soon as YouTube is a target, not inside the group above.
        <div className="grid gap-5 sm:grid-cols-2">
          <FieldFrom common={common} param="upload_post_youtube_privacy_status" />
          <FieldFrom common={common} param="upload_post_youtube_made_for_kids" />
        </div>
      ) : null}
    </div>
  );
}
