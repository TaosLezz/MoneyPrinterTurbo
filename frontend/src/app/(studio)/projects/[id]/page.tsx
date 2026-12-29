import type { Metadata } from "next";

import { ProjectDetailPage } from "@/features/projects";

export const metadata: Metadata = { title: "Dự án" };

export default async function Page({ params }: PageProps<"/projects/[id]">) {
  const { id } = await params;
  return <ProjectDetailPage id={id} />;
}
