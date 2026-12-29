"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import { useT } from "@/i18n";
import type { Job, MediaRef } from "@/types/job";
import { messages } from "./messages";

type ProjectPage = { projects: Job[] };

/** The sample film the old page showed when no film exists yet. */
const SAMPLE_URL = "/api/v1/studio/media/vn-outputs/JuniorAI-01.mp4";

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

/** Whether the sample file is on this machine: a HEAD request, no new route. */
function useSample(enabled: boolean) {
  return useQuery({
    queryKey: ["local", "sample"],
    enabled,
    queryFn: async ({ signal }) => {
      const response = await fetch(SAMPLE_URL, { method: "HEAD", signal });
      return response.ok;
    },
    staleTime: 60_000,
    retry: false,
  });
}

function firstVideo(job: Job): MediaRef | null {
  return job.outputs.find((item) => item.kind === "video") ?? null;
}

/** Shown in the summary column. Renders nothing when neither a film nor the sample exists. */
export function LatestVideo() {
  const t = useT(messages);
  const newest = useNewest();
  const job = newest.data?.projects[0] ?? null;
  const video = job ? firstVideo(job) : null;
  const sample = useSample(newest.isSuccess && !video);

  if (video && job) {
    return (
      <span className="mt-4 block">
        <span className="block text-sm font-medium text-foreground">{t("latestTitle")}</span>
        <video className="mt-2 w-full rounded-md" controls preload="none" src={video.url} />
        <span className="mt-2 flex flex-wrap gap-3 text-sm">
          {job.project_id ? (
            <Link className="text-accent underline underline-offset-4" href={`/projects/${job.project_id}`}>{t("latestOpen")}</Link>
          ) : null}
          <a className="text-accent underline underline-offset-4" href={video.download} download>{t("latestDownload")}</a>
        </span>
      </span>
    );
  }

  if (sample.data) {
    return (
      <span className="mt-4 block">
        <span className="block text-sm font-medium text-foreground">{t("sampleTitle")}</span>
        <video className="mt-2 w-full rounded-md" controls preload="none" src={SAMPLE_URL} />
      </span>
    );
  }
  return null;
}
