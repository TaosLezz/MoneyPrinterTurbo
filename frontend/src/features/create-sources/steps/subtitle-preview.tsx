"use client";

import { useT } from "@/i18n";
import { messages } from "../messages";

/** Only a font file the API serves (a relative media path) is loaded; anything else is refused. */
const FONT_URL = /^\/api\/v1\/studio\/media\/fonts\/[A-Za-z0-9_.-]+$/;
/** Frame height the video is rendered at, per ratio: the preview scales the text to it. */
export function referenceHeight(aspect: string): number {
  return aspect === "9:16" ? 1920 : 1080;
}

export type SubtitleLook = {
  aspect: string;
  position: string;
  fontName: string;
  fontUrl: string;
  size: number;
  color: string;
  stroke: string;
  strokeWidth: number;
  background: string;
  rounded: boolean;
  /** Custom position: percent from the top of the frame (0–100). */
  customTop: number;
};

/**
 * The subtitle drawn over a neutral frame in the chosen ratio. The font is the real font file of the video (served by the API),
 * and the size, outline and box scale to the frame the way the video scales them to its own height.
 */
export function SubtitlePreview({ look }: { look: SubtitleLook }) {
  const t = useT(messages);
  const { aspect, position, fontName, fontUrl, size, color, stroke, strokeWidth, background, rounded, customTop } = look;
  // The frame is large on purpose: the text must be read at the size the video will have.
  const frame =
    aspect === "16:9"
      ? "aspect-video w-full max-w-xl"
      : aspect === "1:1"
        ? "aspect-square h-[min(440px,60vh)]"
        : "aspect-[9/16] h-[min(600px,72vh)]";
  const custom = Math.min(100, Math.max(0, customTop));
  const [top, offset] = position === "custom" ? [custom, custom]
    : position === "two_thirds_bottom" ? [100 / 3, 100 / 3]
    : position === "top" ? [5, 0]
    : position === "center" ? [50, 50]
    : [95, 100];
  const family = "MPT subtitle preview";
  const safeUrl = FONT_URL.test(fontUrl) ? fontUrl : "";
  const ref = referenceHeight(aspect);
  const pct = (px: number) => `${(px / ref) * 100}cqh`;
  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-secondary-foreground">{t("subtitlePreview")}</span>
      {safeUrl ? <style>{`@font-face{font-family:"${family}";src:url("${safeUrl}") format("truetype");font-display:block}`}</style> : null}
      <div
        className={`${frame} relative mx-auto flex justify-center overflow-hidden rounded-lg border border-border bg-gradient-to-b from-elevated to-surface`}
        style={{ containerType: "size" }}
        aria-label={t("subtitlePreviewAria")}
        data-font={fontName}
      >
        <span
          className="max-w-[90%] text-center leading-tight"
          style={{
            position: "absolute",
            top: `${top}%`,
            transform: `translateY(-${offset}%)`,
            fontFamily: safeUrl ? `"${family}", sans-serif` : "sans-serif",
            fontWeight: 600,
            color,
            fontSize: pct(size),
            WebkitTextStroke: `${pct(Math.max(0, strokeWidth))} ${stroke}`,
            paintOrder: "stroke fill",
            backgroundColor: background || undefined,
            borderRadius: background && rounded ? "0.6em" : undefined,
            padding: background ? "0.15em 0.5em" : undefined,
          }}
        >
          {t("subtitleSample")}
        </span>
      </div>
      <p className="text-xs text-muted-foreground">{t("subtitlePreviewNote", { aspect })}</p>
    </div>
  );
}
