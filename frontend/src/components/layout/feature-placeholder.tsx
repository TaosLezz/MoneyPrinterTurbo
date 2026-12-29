import { Construction } from "lucide-react";

/**
 * Stand-in for a feature that is not built yet. Honest: it says so, and gives no fake data.
 * Feature owners replace their route's component with the real one.
 */
export function FeaturePlaceholder({ title, description }: { title: string; description?: string }) {
  return (
    <section className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      <Construction aria-hidden className="size-8 text-muted-foreground" />
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="text-sm text-muted-foreground">Đang được xây dựng.</p>
      {description ? <p className="max-w-md text-sm text-muted-foreground">{description}</p> : null}
    </section>
  );
}
