"use client";

import { RotateCcw } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { CatalogueField } from "../fields";
import { Switch } from "@/components/ui/switch";
import { useT } from "@/i18n";
import { DEFAULT_PARAMS, type Params } from "../state";
import { messages } from "../messages";
import { Advanced, FieldFrom, fieldOf, type StepCommon } from "./shared";
import { SubtitlePreview } from "./subtitle-preview";

/** The settings "Đặt lại phụ đề" puts back: each field's catalogue default (the old page's defaults). */
const SUBTITLE_KEYS = [
  "subtitle_position",
  "custom_position",
  "font_name",
  "font_size",
  "text_fore_color",
  "stroke_color",
  "stroke_width",
  "subtitle_display_mode",
  "subtitle_animation",
  "text_background_color",
  "rounded_subtitle_background",
] as const;

/** Background colour of the subtitle: off is the default. On puts a box behind the text in a chosen colour. */
const BOX_COLOUR = "#000000";

export function StepSubtitle({ common }: { common: StepCommon }) {
  const t = useT(messages);
  const { form, set, idPrefix } = common;
  const fonts = (common.catalogue?.fonts ?? []).map((f) => ({ value: f.value, label: f.label }));
  const on = form.subtitle_enabled !== false;
  // Blank means the server picks a font that can draw the script. The page shows the default it would take.
  const font = String(form.font_name || fieldOf(common.catalogue, "font_name")?.default || "");
  const position = String(form.subtitle_position ?? "bottom");
  const box = typeof form.text_background_color === "string" && form.text_background_color !== "";
  const [undo, setUndo] = useState<Partial<Params> | null>(null);

  const reset = () => {
    const patch: Partial<Params> = {};
    const previous: Partial<Params> = {};
    for (const key of SUBTITLE_KEYS) {
      const field = fieldOf(common.catalogue, key);
      previous[key] = form[key];
      // A field the catalogue does not describe falls back to the app's own default, if it has one.
      patch[key] = (field?.default ?? DEFAULT_PARAMS[key] ?? null) as Params[string];
    }
    setUndo(previous);
    set(patch);
  };

  return (
    <div className="flex flex-col gap-6">
      <FieldFrom common={common} param="subtitle_enabled" />
      {on ? (
        <div className="flex flex-col gap-8">
          <div className="flex flex-col gap-5">
            <div className="grid gap-5 sm:grid-cols-2">
              <FieldFrom common={common} param="subtitle_position" />
              {position === "custom" ? <FieldFrom common={common} param="custom_position" /> : null}
            </div>
            <div className="grid gap-5 sm:grid-cols-2">
              <FieldFrom common={{ ...common, form: { ...form, font_name: font } }} param="font_name" fonts={fonts} />
              <FieldFrom common={common} param="font_size" />
              <FieldFrom common={common} param="text_fore_color" />
              <FieldFrom common={common} param="stroke_color" />
            </div>
            <div className="flex flex-col gap-3 rounded-lg border border-border/70 px-4 py-3 sm:max-w-md">
              <div className="flex items-center justify-between gap-4">
                <span className="text-sm text-secondary-foreground">{t("subtitleBox")}</span>
                <Switch
                  aria-label={t("subtitleBox")}
                  checked={box}
                  onCheckedChange={(v) => set({ text_background_color: v ? BOX_COLOUR : false })}
                />
              </div>
              {box ? <CatalogueField field={{ ...fieldOf(common.catalogue, "text_background_color")!, type: "color", label: t("subtitleBoxColour") }} value={form.text_background_color} onChange={(v) => set({ text_background_color: v })} idPrefix={idPrefix} /> : null}
            </div>
            <Advanced title={t("advanced")}>
              <FieldFrom common={common} param="stroke_width" />
              <FieldFrom common={common} param="subtitle_display_mode" />
              <FieldFrom common={common} param="subtitle_animation" />
              <FieldFrom common={common} param="rounded_subtitle_background" />
            </Advanced>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="ghost" size="sm" onClick={reset} icon={<RotateCcw aria-hidden className="size-4" />}>
                {t("subtitleReset")}
              </Button>
              {undo ? (
                <Button variant="ghost" size="sm" onClick={() => { set(undo); setUndo(null); }}>
                  {t("undoRestoreDefault")}
                </Button>
              ) : null}
            </div>
          </div>
          <SubtitlePreview
            look={{
              aspect: String(form.video_aspect ?? "9:16"),
              position,
              fontName: font,
              fontUrl: (common.catalogue?.fonts ?? []).find((f) => f.value === font)?.url ?? "",
              size: Number(form.font_size ?? 60),
              color: String(form.text_fore_color ?? "#FFFFFF"),
              stroke: String(form.stroke_color ?? "#000000"),
              strokeWidth: Number(form.stroke_width ?? 1.5),
              background: box ? String(form.text_background_color) : "",
              rounded: form.rounded_subtitle_background === true,
              customTop: Number(form.custom_position ?? fieldOf(common.catalogue, "custom_position")?.default ?? 70),
            }}
          />
        </div>
      ) : null}
    </div>
  );
}
