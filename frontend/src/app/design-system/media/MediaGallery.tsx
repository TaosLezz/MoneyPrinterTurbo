"use client";

import * as React from "react";
import { Panel, PanelHeader } from "@/components/ui/panel";
import {
  AudioPlayer,
  CompareVideos,
  FileDrop,
  JobProgress,
  MediaCard,
  SceneStrip,
  StageList,
  Thumbnail,
  VideoPlayer,
  WaveformRegion,
  fetchPeaks,
  type Job,
  type MediaRef,
  type Region,
  type Scene,
} from "@/components/ui/media";
import { useEffect, useState } from "react";

const ROOT = "/api/v1/studio/media/creative-videos/drained-ocean";

const film: MediaRef = {
  url: `${ROOT}/drained-ocean.mp4`,
  download: `${ROOT}/drained-ocean.mp4?download=1`,
  kind: "video",
  name: "drained-ocean.mp4",
  mime: "video/mp4",
  width: 1920,
  height: 1080,
  duration: null,
};

const filmSmall: MediaRef = { ...film, url: `${ROOT}/drained-ocean-50.mp4`, download: `${ROOT}/drained-ocean-50.mp4?download=1`, name: "drained-ocean-50.mp4" };

const mix: MediaRef = {
  url: `${ROOT}/sound/mix.wav`,
  download: `${ROOT}/sound/mix.wav?download=1`,
  kind: "audio",
  name: "mix.wav",
  mime: "audio/wav",
};

const sampleJob: Job = {
  id: "classic:demo",
  engine: "classic",
  title: "Đại dương đang cạn",
  state: "running",
  stage: "Đang dựng cảnh 3 trên 5",
  stages: [
    { key: "script", label: "Viết kịch bản", state: "done", seconds: 12 },
    { key: "voice", label: "Đọc lời thoại", state: "done", seconds: 34 },
    { key: "scenes", label: "Dựng cảnh", state: "running", progress: 0.6 },
    { key: "subtitle", label: "Tạo phụ đề", state: "pending" },
    { key: "render", label: "Xuất video", state: "pending" },
  ],
  progress: 0.42,
  started_at: Date.now() / 1000 - 75,
  elapsed: null,
};

const scenes: Scene[] = Array.from({ length: 64 }, (_, i) => ({
  id: `s${i + 1}`,
  label: `Cảnh ${i + 1}`,
  duration: 2 + ((i * 7) % 5),
}));

export function MediaGallery() {
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [region, setRegion] = useState<Region>({ start: 2, length: 6 });
  const [sceneTime, setSceneTime] = useState<number | null>(null);
  const [selected, setSelected] = useState<string[]>([]);

  useEffect(() => {
    const ac = new AbortController();
    void fetchPeaks(mix, 160, ac.signal).then(setPeaks);
    return () => ac.abort();
  }, []);

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <div className="flex flex-col gap-6">
      <Panel className="gap-4 p-4">
        <PanelHeader title="Thẻ video" description="Di chuột hoặc focus vào thẻ 250 ms để xem trước. Video chỉ tải khi cần." />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <MediaCard
            title="Đại dương đang cạn: bản đầy đủ có tên dài để kiểm tra dấu tiếng Việt và xuống dòng hai dòng"
            kind="video"
            poster={null}
            previewSrc={film.url}
            duration={32}
            aspectLabel="16:9"
            state={{ label: "Xong", tone: "success" }}
            selectable
            selected={selected.includes("a")}
            onSelectedChange={() => toggle("a")}
            selectLabel="Chọn video"
            onOpen={() => undefined}
            actions={<span className="text-xs text-muted-foreground">Xem trước khi di chuột</span>}
          />
          <MediaCard title="Bản thu nhỏ rỗng không có ảnh" kind="video" previewSrc={null} duration={null} state={{ label: "Đang chạy", tone: "accent" }} />
          <MediaCard title="Âm thanh lời đọc" kind="audio" duration={10} aspectLabel={null} state={{ label: "Sẵn sàng" }} />
        </div>
        <div className="flex flex-col gap-2">
          <MediaCard variant="row" title="Danh sách: một dòng gọn cho danh sách dài" kind="video" duration={32} aspectLabel="9:16" state={{ label: "Lỗi", tone: "danger" }} />
          <MediaCard variant="row" title="Danh sách chọn nhiều" kind="video" duration={75} aspectLabel="1:1" selectable selected={selected.includes("b")} onSelectedChange={() => toggle("b")} selectLabel="Chọn" />
        </div>
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Trình phát âm thanh" description="Dòng gọn và đầy đủ. Chỉ một âm thanh phát tại một thời điểm." />
        <AudioPlayer media={mix} variant="row" />
        <AudioPlayer media={mix} variant="full" />
        <div className="flex flex-col gap-2">
          <p className="text-sm text-muted-foreground">Chọn đoạn (giọng mẫu, 3 đến 12 giây)</p>
          <WaveformRegion
            peaks={peaks}
            duration={10}
            value={region}
            onChange={setRegion}
            minLength={3}
            maxLength={12}
            onPreview={() => () => undefined}
          />
        </div>
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Trình phát video" description="Điều khiển riêng, khung hình, đánh dấu cảnh, phụ đề." />
        <VideoPlayer media={film} markers={[{ start: 4, end: 10, label: "Cảnh mở đầu", tone: "accent" }, { start: 20, label: "Lỗi hình", tone: "danger" }]} />
        <CompareVideos
          items={[
            { id: "a", label: "Bản 1", media: film, facts: "1920 × 1080 · 00:32" },
            { id: "b", label: "Bản 2", media: filmSmall, facts: "Bản nhỏ" },
          ]}
        />
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Ảnh xem trước" description="Khung tỉ lệ cố định. Không có ảnh thì hiện biểu tượng theo loại." />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Thumbnail kind="video" alt="Video không có ảnh" aspect={9 / 16} />
          <Thumbnail kind="audio" alt="Âm thanh" aspect={1} />
          <Thumbnail kind="image" alt="Ảnh lỗi" src="/does-not-exist.png" />
        </div>
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Tải tệp lên" description="Kiểm tra định dạng và dung lượng trước khi tải." />
        <FileDrop
          label="Giọng mẫu"
          rules={{ accept: [".wav", ".mp3"], maxBytes: 20 * 1024 * 1024 }}
          hint="WAV hoặc MP3, tối đa 20 MB"
          upload={async () => {
            throw new Error("Trang xem thử không gửi file lên máy chủ.");
          }}
        />
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Tiến trình công việc" description="Dữ liệu mẫu để xem bố cục. Không phải công việc thật." />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <JobProgress job={sampleJob} variant="compact" />
          <JobProgress job={sampleJob} variant="full" />
        </div>
        <StageList stages={sampleJob.stages} />
      </Panel>

      <Panel className="gap-4 p-4">
        <PanelHeader title="Dải cảnh" description="64 cảnh. Bấm để tua, dùng ← → để đổi cảnh." />
        <SceneStrip scenes={scenes} currentTime={sceneTime} onSeek={setSceneTime} />
      </Panel>
    </div>
  );
}
