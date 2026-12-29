"use client";
import * as React from "react";
import { Button, Badge, Disclosure, InlineAlert, Select, Separator } from "@/components/ui";
import { useCharacters, useSaveCharacter } from "@/features/characters/api";
import type { ProviderRow, VoiceOut } from "./api";
import { displayName, languageName, shortLine, voiceKind } from "./names";
import { settingsHref } from "./settings-link";

export type DetailsProps = {
  voice: VoiceOut;
  providers: ProviderRow[] | undefined;
  chosen: boolean;
  inCompare: boolean;
  canCompare: boolean;
  onChoose: () => void;
  onAddCompare: () => void;
  onPlay: () => void;
  onToggleFavourite: () => void;
};

const CHARACTER_TOOLTIP = "Gán giọng cho nhân vật trong màn hình Nhân vật";

/** Right pane: what this voice is, what it needs, what it can be used for. Actions live here, not in rows. */
export function VoiceDetails({ voice, providers, chosen, inCompare, canCompare, onChoose, onAddCompare, onPlay, onToggleFavourite }: DetailsProps) {
  const ready = voice.state === "ready";
  const kind = voiceKind(voice);
  const provider = providers?.find((p) => p.provider === voice.provider);
  const params = voice.adjustable ?? [];
  const href = settingsHref(provider?.settings_link);
  return (
    <div className="flex flex-col gap-5 p-5">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-semibold text-foreground">{displayName(voice)}</h2>
        <p className="text-sm text-muted-foreground">{shortLine(voice) || "Chưa có thông tin ngôn ngữ"}</p>
        <p className="text-xs text-muted-foreground">{kind.label}</p>
      </div>

      {!ready ? (
        <InlineAlert tone="warning" title={voice.reason || "Giọng này chưa dùng được."}>
          {voice.action ? <span>{voice.action}</span> : null}
          {href ? (
            <a href={href} className="mt-1 block text-accent underline-offset-4 hover:underline">
              {provider?.action || "Mở cài đặt để bật"}
            </a>
          ) : null}
        </InlineAlert>
      ) : null}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={onPlay} disabled={!ready}>Nghe thử</Button>
          <Button variant="secondary" size="sm" onClick={onToggleFavourite}>{voice.favourite ? "Bỏ yêu thích" : "Yêu thích"}</Button>
          <Button variant="secondary" size="sm" onClick={onAddCompare} disabled={!ready || inCompare || !canCompare} title={!canCompare ? "Tối đa 4 giọng để so sánh" : undefined}>
            {inCompare ? "Đã thêm vào so sánh" : "Thêm vào so sánh"}
          </Button>
        </div>
        <Button variant="primary" disabled={!ready} onClick={onChoose}>
          {chosen ? "Đang dùng cho video mới" : "Dùng trong video mới"}
        </Button>
      </div>

      <AssignCharacter voice={voice} disabled={!ready} title={CHARACTER_TOOLTIP} />

      <Separator />

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <dt className="text-muted-foreground">Nguồn</dt>
        <dd className="text-secondary-foreground">{provider?.label ?? voice.provider}</dd>
        <dt className="text-muted-foreground">Ngôn ngữ</dt>
        <dd className="text-secondary-foreground">{voice.language ? languageName(voice.language) : "Chưa rõ"}</dd>
        {voice.region ? (<><dt className="text-muted-foreground">Vùng</dt><dd className="text-secondary-foreground">{voice.region}</dd></>) : null}
        {voice.licence ? (<><dt className="text-muted-foreground">Quyền sử dụng</dt><dd className="text-secondary-foreground">{voice.licence}</dd></>) : null}
      </dl>

      {voice.kind === "profile" ? (
        <p className="text-xs leading-5 text-muted-foreground">
          Hồ sơ này chỉ lưu trên máy này. Máy chủ hiện chưa hỗ trợ đổi tên hoặc xóa hồ sơ từ màn hình này.
        </p>
      ) : null}

      {params.length > 0 ? (
        <Disclosure title="Thông số của giọng" description={`${params.length} thông số mà công cụ hỗ trợ`}>
          <ul className="flex flex-col gap-2">
            {params.map((p) => (
              <li key={p.key} className="flex items-baseline justify-between gap-3 text-sm">
                <span className="text-secondary-foreground">{p.label}</span>
                <span className="font-mono text-xs tabular-nums text-muted-foreground">
                  {p.min ?? "–"} đến {p.max ?? "–"}{p.default !== null && p.default !== undefined ? `, mặc định ${p.default}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </Disclosure>
      ) : null}
    </div>
  );
}

/** Assign this voice to a character. Only characters the server lists; nothing is created here. */
function AssignCharacter({ voice, disabled, title }: { voice: VoiceOut; disabled: boolean; title: string }) {
  const list = useCharacters();
  const save = useSaveCharacter();
  const [characterId, setCharacterId] = React.useState<string>("");
  const rows = list.data?.items ?? [];
  if (list.isError) {
    return <p className="text-xs text-muted-foreground">Chưa đọc được danh sách nhân vật.</p>;
  }
  if (rows.length === 0) {
    return <p className="text-xs text-muted-foreground" title={title}>Chưa có nhân vật nào để gán giọng này.</p>;
  }
  const row = rows.find((r) => r.id === characterId);
  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs font-medium text-muted-foreground">Gán cho nhân vật</span>
      <div className="flex gap-2">
        <Select
          className="min-w-0 flex-1"
          aria-label="Chọn nhân vật"
          value={characterId || undefined}
          onValueChange={setCharacterId}
          options={rows.map((r) => ({ value: r.id, label: r.name, description: r.locked ? "Đã khóa giọng" : r.voice_id ? "Đã có giọng" : undefined }))}
          placeholder="Chọn nhân vật"
          disabled={disabled}
        />
        <Button
          variant="secondary"
          loading={save.isPending}
          disabled={disabled || !row || row.locked}
          onClick={() => {
            if (row) save.mutate({ id: row.id, revision: list.data?.revision ?? 0, fields: { voice_id: voice.id } });
          }}
        >
          Gán
        </Button>
      </div>
      {row?.locked ? <p className="text-xs text-muted-foreground">Nhân vật này đã khóa giọng. Mở khóa trong màn hình Nhân vật để đổi.</p> : null}
      {save.isSuccess ? <Badge tone="success">Đã gán giọng</Badge> : null}
      {save.isError ? <InlineAlert tone="danger">Không gán được giọng. Tải lại danh sách nhân vật rồi thử lại.</InlineAlert> : null}
    </div>
  );
}
