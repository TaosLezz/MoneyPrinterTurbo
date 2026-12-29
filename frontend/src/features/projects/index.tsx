import { FeaturePlaceholder } from "@/components/layout/feature-placeholder";

export function ProjectsPage() {
  return <FeaturePlaceholder title="Dự án" />;
}

export function ProjectDetailPage({ id }: { id: string }) {
  return <FeaturePlaceholder title="Dự án" description={`Mã dự án: ${id}`} />;
}
