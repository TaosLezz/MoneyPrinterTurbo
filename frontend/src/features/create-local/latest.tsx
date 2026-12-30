"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import { useT } from "@/i18n";
import type { Job, MediaRef } from "@/types/job";
import { FinishedVideo } from "./finished-video";
import { messages } from "./messages";

type ProjectPage = { projects: Job[] };

/** Newest finished film of this engine, from the projects API. Read only. */
function useNewest() {
  return useQuery({
    queryKey: ["local", "newest"],
    queryFn: ({ signal }) =>
      studioFetch<ProjectPage>("/api/v1/studio/projects?engine=vietnamese&state=done&sort=newest&limit=1", { signal }),
    staleTime: 15_000,
    retry: false,
  });
}

function firstVideo(job: Job): MediaRef | null {
  return job.outputs.find((item) => item.kind === "video") ?? null;
}

/** Shown in the summary column. Renders nothing when neither a film nor the sample exists. */
export function LatestVideo({ sampleUrl }: { sampleUrl?: string | null }) {
  const t = useT(messages);
  const newest = useNewest();
  const job = newest.data?.projects[0] ?? null;
  const video = job ? firstVideo(job) : null;

  if (video && job) {
    return (
      <span className="mt-4 block">
        <span className="block text-sm font-medium text-foreground">{t("latestTitle")}</span>
        <FinishedVideo video={video} runId={job.id.replace(/^vietnamese:/, "")} />
        <span className="mt-2 flex flex-wrap gap-3 text-sm">
          {job.project_id ? (
            <Link className="text-accent underline underline-offset-4" href={`/projects/${job.project_id}`}>{t("latestOpen")}</Link>
          ) : null}
          <a className="text-accent underline underline-offset-4" href={video.download} download>{t("latestDownload")}</a>
        </span>
      </span>
    );
  }

  if (newest.isSuccess && sampleUrl) {
    return (
      <span className="mt-4 block">
        <span className="block text-sm font-medium text-foreground">{t("sampleTitle")}</span>
        <video className="mt-2 w-full rounded-md" controls preload="none" src={sampleUrl} />
      </span>
    );
  }
  return null;
}
