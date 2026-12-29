import { cn } from "@/lib/utils/cn";

/** The "you are here" mark: a thin accent line with a small cap. Used for the active item. */
export function Playhead({ active, className }: { active: boolean; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "pointer-events-none absolute inset-y-1.5 -left-2 w-[2px] rounded-full bg-accent transition-opacity",
        "after:absolute after:-left-[3px] after:-top-1 after:h-1.5 after:w-2 after:rounded-b-sm after:bg-accent",
        active ? "opacity-100" : "opacity-0",
        className,
      )}
    />
  );
}
