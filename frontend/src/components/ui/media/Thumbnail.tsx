"use client";

import * as React from "react";
import { AudioLines, File, FileText, Film, ImageIcon } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import type { MediaKind } from "./types";

const FALLBACK_ICON: Record<MediaKind, React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>> = {
  video: Film,
  audio: AudioLines,
  image: ImageIcon,
  text: FileText,
  file: File,
};

export interface ThumbnailProps {
  src?: string | null;
  kind: MediaKind;
  alt: string;
  /** Width / height, for example 9 / 16. Default 16 / 9. Keeps the box still while loading. */
  aspect?: number;
  className?: string;
  /** Eager loading for the first visible items only. */
  priority?: boolean;
}

/** Poster or still image in a fixed aspect box. Falls back to a kind icon when there is no image or it fails. */
export function Thumbnail({ src, kind, alt, aspect = 16 / 9, className, priority = false }: ThumbnailProps) {
  const [failed, setFailed] = React.useState(false);
  const Icon = FALLBACK_ICON[kind];
  const showImage = Boolean(src) && !failed;
  return (
    <div
      className={cn("relative w-full overflow-hidden rounded-sm bg-surface", className)}
      style={{ aspectRatio: String(aspect) }}
    >
      {showImage ? (
        // eslint-disable-next-line @next/next/no-img-element -- media URLs are relative API routes, not optimisable by next/image
        <img
          src={src ?? undefined}
          alt={alt}
          loading={priority ? "eager" : "lazy"}
          decoding="async"
          onError={() => setFailed(true)}
          className="absolute inset-0 size-full object-cover"
        />
      ) : (
        <div
          role="img"
          aria-label={alt}
          className="absolute inset-0 flex items-center justify-center bg-elevated text-muted-foreground"
        >
          <Icon className="size-6" aria-hidden />
        </div>
      )}
    </div>
  );
}
