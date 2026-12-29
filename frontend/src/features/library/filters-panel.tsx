"use client";
import { Field, Input, Select, SegmentedControl, Button } from "@/components/ui";
import type { SelectOption } from "@/components/ui/select";
import { useT } from "@/i18n";
import { messages } from "./messages";
import type { Facets, FacetOption } from "./api";
import {
  LENGTH_PRESETS,
  lengthPresetOf,
  type LibraryFilters,
  type LibraryOrientation,
  type LibraryState,
} from "./url-state";

/** Placeholder for the tag picker: it adds a tag and stays on this entry. */
const PICK = "pick";

const STATE_KEYS = {
  done: "stateDone",
  unknown: "stateUnknown",
  error: "stateError",
  pending: "statePending",
  processing: "stateProcessing",
  missing: "stateMissing",
} as const;

const ORIENTATION_KEYS = {
  landscape: "orientationLandscape",
  portrait: "orientationPortrait",
  square: "orientationSquare",
} as const;

/** Radix selects cannot use an empty value, so "all" stands for "no filter". */
export const ANY = "all";

export function optionsOf(list: FacetOption[] | undefined, anyLabel: string): SelectOption[] {
  return [
    { value: ANY, label: anyLabel },
    ...(list ?? []).map((o) => ({ value: o.value, label: `${o.label} · ${o.count}` })),
  ];
}

export interface FiltersPanelProps {
  filters: LibraryFilters;
  facets: Facets | undefined;
  onChange: (next: LibraryFilters) => void;
  onClear: () => void;
  /** Hides the heading when the panel is inside a sheet that already has one. */
  inSheet?: boolean;
  /** The type filter sits in the toolbar, so the panel leaves it out. */
  hideKind?: boolean;
}

/** The side column (desktop) or the sheet (small screens). Each control writes the URL through `onChange`. */
export function FiltersPanel({ filters: f, facets, onChange, onClear, inSheet = false, hideKind = false }: FiltersPanelProps) {
  const t = useT(messages);
  const set = (patch: Partial<LibraryFilters>) => onChange({ ...f, ...patch });
  const anyLabel = t("any");

  const stateOptions: SelectOption[] = [
    { value: ANY, label: anyLabel },
    ...(Object.keys(STATE_KEYS) as LibraryState[]).map((key) => ({ value: key, label: t(STATE_KEYS[key]) })),
  ];
  const orientationOptions: SelectOption[] = [
    { value: ANY, label: anyLabel },
    ...(Object.keys(ORIENTATION_KEYS) as LibraryOrientation[]).map((key) => ({ value: key, label: t(ORIENTATION_KEYS[key]) })),
  ];
  const tagOptions: SelectOption[] = [
    { value: PICK, label: t("tags") },
    ...(facets?.tags ?? [])
      .filter((o) => !f.tags.includes(o.value))
      .map((o) => ({ value: o.value, label: `${o.label} · ${o.count}` })),
  ];

  return (
    <div className="flex flex-col gap-5">
      {inSheet ? null : (
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-medium text-foreground">{t("filters")}</h2>
          <Button size="sm" variant="ghost" onClick={onClear}>
            {t("clearFilters")}
          </Button>
        </div>
      )}

      {hideKind ? null : (
        <Field id="lib-kind" label={t("kind")}>
          <Select
            id="lib-kind"
            size="sm"
            value={f.kind ?? ANY}
            onValueChange={(value) => set({ kind: value === ANY ? null : value })}
            options={optionsOf(facets?.kinds, anyLabel)}
          />
        </Field>
      )}

      <Field id="lib-topic" label={t("topic")}>
        <Select id="lib-topic" size="sm" value={f.topic ?? ANY} onValueChange={(value) => set({ topic: value === ANY ? null : value })} options={optionsOf(facets?.topics, anyLabel)} />
      </Field>

      <Field id="lib-voice" label={t("voice")}>
        <Select id="lib-voice" size="sm" value={f.voice ?? ANY} onValueChange={(value) => set({ voice: value === ANY ? null : value })} options={optionsOf(facets?.voices, anyLabel)} />
      </Field>

      <Field id="lib-source" label={t("source")}>
        <Select id="lib-source" size="sm" value={f.source ?? ANY} onValueChange={(value) => set({ source: value === ANY ? null : value })} options={optionsOf(facets?.sources, anyLabel)} />
      </Field>

      <Field id="lib-style" label={t("style")}>
        <Select id="lib-style" size="sm" value={f.style ?? ANY} onValueChange={(value) => set({ style: value === ANY ? null : value })} options={optionsOf(facets?.styles, anyLabel)} />
      </Field>

      <Field id="lib-state" label={t("state")}>
        <Select id="lib-state" size="sm" value={f.state ?? ANY} onValueChange={(value) => set({ state: (value === ANY ? null : value) as LibraryState | null })} options={stateOptions} />
      </Field>

      <Field id="lib-orientation" label={t("orientation")}>
        <Select
          id="lib-orientation"
          size="sm"
          value={f.orientation ?? ANY}
          onValueChange={(value) => set({ orientation: (value === ANY ? null : value) as LibraryOrientation | null })}
          options={orientationOptions}
        />
      </Field>

      <Field id="lib-length" label={t("length")}>
        <Select
          id="lib-length"
          size="sm"
          value={lengthPresetOf(f.durationMin, f.durationMax)}
          onValueChange={(value) => {
            const preset = LENGTH_PRESETS.find((p) => p.value === value) ?? LENGTH_PRESETS[0];
            set({ durationMin: preset.min, durationMax: preset.max });
          }}
          options={LENGTH_PRESETS.map((p) => ({ value: p.value, label: t(p.label) }))}
        />
      </Field>

      <div className="grid grid-cols-2 gap-2">
        <Field id="lib-from" label={t("dateFrom")}>
          <Input id="lib-from" type="date" size="sm" mono value={f.dateFrom ?? ""} onChange={(e) => set({ dateFrom: e.target.value || null })} />
        </Field>
        <Field id="lib-to" label={t("dateTo")}>
          <Input id="lib-to" type="date" size="sm" mono value={f.dateTo ?? ""} onChange={(e) => set({ dateTo: e.target.value || null })} />
        </Field>
      </div>

      <Field id="lib-tag" label={t("tags")}>
        <Select
          id="lib-tag"
          size="sm"
          value={PICK}
          onValueChange={(value) => {
            if (value !== PICK && f.tags.length < 20) set({ tags: [...f.tags, value] });
          }}
          options={tagOptions}
        />
      </Field>
      {f.tags.length > 1 ? (
        <SegmentedControl
          label={t("tagMode")}
          size="sm"
          fullWidth
          value={f.tagMode}
          onValueChange={(value) => set({ tagMode: value as "any" | "all" })}
          options={[
            { value: "all", label: t("tagAll") },
            { value: "any", label: t("tagAny") },
          ]}
        />
      ) : null}
    </div>
  );
}
