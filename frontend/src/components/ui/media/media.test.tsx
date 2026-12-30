import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { claimPlayback, registerPlayer, releasePlayback, resetPlaybackForTests, getActivePlayback } from "./playback";
import { videoKeyAction, isEditableTarget } from "./keys";
import { formatDuration, parseTime, aspectLabel, percentOf } from "./time";
import { peaksUrl } from "./peaks";
import { validateFile, FileDrop } from "./FileDrop";
import { StageList } from "./StageList";
import { JobProgress, elapsedSeconds } from "./JobProgress";
import { MediaCard, PREVIEW_DELAY_MS } from "./MediaCard";
import { normalizeRegion } from "./WaveformRegion";
import { sceneIndexAt, sceneStarts, SceneStrip } from "./SceneStrip";
import type { JobStage, Job, MediaRef } from "./types";

const videoRef: MediaRef = {
  url: "/api/v1/studio/media/creative-videos/a/film.mp4",
  download: "/api/v1/studio/media/creative-videos/a/film.mp4?download=1",
  kind: "video",
  name: "film.mp4",
  mime: "video/mp4",
};

beforeEach(() => resetPlaybackForTests());

describe("playback controller", () => {
  it("pauses every other player when one claims playback", () => {
    const pauseA = vi.fn();
    const pauseB = vi.fn();
    const a = registerPlayer({ pause: pauseA });
    const b = registerPlayer({ pause: pauseB });
    claimPlayback(a.id);
    expect(pauseA).not.toHaveBeenCalled();
    expect(pauseB).toHaveBeenCalledTimes(1);
    expect(getActivePlayback()).toBe(a.id);
    claimPlayback(b.id);
    expect(pauseA).toHaveBeenCalledTimes(1);
  });

  it("keeps players in the same group playing together", () => {
    const pauseA = vi.fn();
    const pauseB = vi.fn();
    const a = registerPlayer({ pause: pauseA }, "compare-1");
    registerPlayer({ pause: pauseB }, "compare-1");
    claimPlayback(a.id);
    expect(pauseB).not.toHaveBeenCalled();
  });

  it("clears the active player on release and on unregister", () => {
    const a = registerPlayer({ pause: vi.fn() });
    claimPlayback(a.id);
    releasePlayback(a.id);
    expect(getActivePlayback()).toBeNull();
    claimPlayback(a.id);
    a.unregister();
    expect(getActivePlayback()).toBeNull();
  });
});

describe("keyboard mapping", () => {
  it("maps the documented keys", () => {
    expect(videoKeyAction(" ")).toEqual({ type: "toggle" });
    expect(videoKeyAction("k")).toEqual({ type: "toggle" });
    expect(videoKeyAction("j")).toEqual({ type: "seekBy", seconds: -10 });
    expect(videoKeyAction("L")).toEqual({ type: "seekBy", seconds: 10 });
    expect(videoKeyAction("ArrowLeft")).toEqual({ type: "seekBy", seconds: -5 });
    expect(videoKeyAction("ArrowRight", true)).toEqual({ type: "seekBy", seconds: 1 });
    expect(videoKeyAction(",")).toEqual({ type: "frame", direction: -1 });
    expect(videoKeyAction(".")).toEqual({ type: "frame", direction: 1 });
    expect(videoKeyAction("5")).toEqual({ type: "seekFraction", fraction: 0.5 });
    expect(videoKeyAction("x")).toBeNull();
  });

  it("ignores keys typed into text fields", () => {
    const input = document.createElement("input");
    expect(isEditableTarget(input)).toBe(true);
    expect(isEditableTarget(document.createElement("div"))).toBe(false);
  });
});

describe("time maths", () => {
  it("formats and parses times", () => {
    expect(formatDuration(32.4)).toBe("00:32");
    expect(formatDuration(3725)).toBe("1:02:05");
    expect(formatDuration(null)).toBe("--:--");
    expect(parseTime("00:32")).toBe(32);
    expect(parseTime("1:02:05")).toBe(3725);
    expect(parseTime("32,5")).toBe(32.5);
    expect(parseTime("abc")).toBeNull();
  });

  it("computes aspect labels and percentages", () => {
    expect(aspectLabel(1080, 1920)).toBe("9:16");
    expect(aspectLabel(1920, 1080)).toBe("16:9");
    expect(aspectLabel(320, 568)).toBe("9:16");
    expect(aspectLabel(1000, 700)).toBe("10:7");
    expect(aspectLabel(null, 1080)).toBeNull();
    expect(percentOf(5, 10)).toBe(50);
    expect(percentOf(5, 0)).toBe(0);
  });

  it("builds the peaks URL from the media URL", () => {
    expect(peaksUrl(videoRef, 200)).toBe("/api/v1/studio/media/peaks/creative-videos/a/film.mp4?n=200");
    expect(peaksUrl({ url: "https://example.com/x.mp4" })).toBeNull();
  });

  it("sizes scenes and finds the current one", () => {
    const scenes = [
      { id: "1", label: "A", duration: 2 },
      { id: "2", label: "B", duration: 3 },
    ];
    expect(sceneStarts(scenes)).toEqual([0, 2]);
    expect(sceneIndexAt(scenes, 2.5)).toBe(1);
    expect(sceneIndexAt([], 1)).toBe(-1);
  });

  it("keeps a region inside the clip and within limits", () => {
    expect(normalizeRegion({ start: 9, length: 20 }, 10, 3, 12)).toEqual({ start: 0, length: 10 });
    expect(normalizeRegion({ start: 1, length: 1 }, 10, 3, 12)).toEqual({ start: 1, length: 3 });
  });

  it("ticks elapsed from started_at only while running", () => {
    const job = { state: "running", started_at: 100, finished_at: null, elapsed: null } as const;
    expect(elapsedSeconds(job, 130)).toBe(30);
    expect(elapsedSeconds({ ...job, state: "done", finished_at: 150 }, 999)).toBe(50);
  });
});

describe("file checks", () => {
  const rules = { accept: [".mp4", ".wav"], maxBytes: 1000 };

  it("accepts a valid file", () => {
    expect(validateFile({ name: "a.MP4", size: 10 }, rules)).toBeNull();
  });

  it("gives a Vietnamese message for a wrong type, empty or too large file", () => {
    expect(validateFile({ name: "a.gif", size: 10 }, rules)).toMatch(/chưa được hỗ trợ/);
    expect(validateFile({ name: "a.mp4", size: 0 }, rules)).toMatch(/trống/);
    expect(validateFile({ name: "a.mp4", size: 5000 }, rules)).toMatch(/quá lớn/);
  });

  it("rejects a bad file in the component without calling upload", async () => {
    const upload = vi.fn();
    render(<FileDrop label="Tệp" rules={rules} upload={upload} />);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "a.gif", { type: "image/gif" })] } });
    expect(await screen.findByRole("alert")).toHaveTextContent(/chưa được hỗ trợ/);
    expect(upload).not.toHaveBeenCalled();
  });
});

describe("MediaCard", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  function setHover(hover: boolean) {
    window.matchMedia = vi.fn().mockImplementation((q: string) => ({
      matches: hover && q.includes("hover"),
      media: q,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      onchange: null,
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia;
  }

  it("does not load the preview video until hover has lasted 250 ms", () => {
    vi.useFakeTimers();
    setHover(true);
    const { container } = render(<MediaCard title="Phim" kind="video" poster={null} previewSrc={videoRef.url} />);
    expect(container.querySelector("video")).toBeNull();
    const card = container.querySelector("article > div") as HTMLElement;
    fireEvent.mouseEnter(card);
    act(() => {
      vi.advanceTimersByTime(PREVIEW_DELAY_MS - 50);
    });
    expect(container.querySelector("video")).toBeNull();
    act(() => {
      vi.advanceTimersByTime(60);
    });
    const video = container.querySelector("video");
    expect(video).not.toBeNull();
    expect(video?.muted).toBe(true);
    fireEvent.mouseLeave(card);
    expect(container.querySelector("video")).toBeNull();
  });

  it("never previews on touch devices", () => {
    vi.useFakeTimers();
    setHover(false);
    const { container } = render(<MediaCard title="Phim" kind="video" previewSrc={videoRef.url} />);
    fireEvent.mouseEnter(container.querySelector("article > div") as HTMLElement);
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(container.querySelector("video")).toBeNull();
  });

  it("keeps the title and the meta line readable", () => {
    setHover(false);
    render(<MediaCard title="Đại dương đang cạn" kind="video" duration={32} aspectLabel="9:16" state={{ label: "Xong", tone: "success" }} />);
    expect(screen.getByRole("heading", { name: "Đại dương đang cạn" })).toBeInTheDocument();
    expect(screen.getByText("00:32 · 9:16")).toBeInTheDocument();
    expect(screen.getByText("Xong")).toBeInTheDocument();
  });
});

describe("StageList and JobProgress", () => {
  const stages: JobStage[] = [
    { key: "a", label: "Viết kịch bản", state: "done", seconds: 12 },
    { key: "b", label: "Dựng cảnh", state: "running", progress: 0.5 },
    { key: "c", label: "Xuất video", state: "pending" },
  ];

  it("marks the running stage and shows only the measured percent", () => {
    render(<StageList stages={stages} />);
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(document.querySelector('[aria-current="step"]')).toHaveTextContent("Dựng cảnh");
    expect(screen.getByText("1 / 3 bước xong")).toBeInTheDocument();
  });

  it("does not invent a percent for a stage the engine did not measure", () => {
    render(<StageList stages={[{ key: "x", label: "Đang chạy", state: "running", progress: null }]} />);
    expect(screen.queryByText(/%/)).toBeNull();
  });

  it("renders a full job with its stage text and no progress bar when the job is done", () => {
    const job: Job = { id: "x", engine: "e", title: "Video mẫu", state: "done", stage: "Xong", stages, progress: 1, elapsed: 90 };
    render(<JobProgress job={job} variant="full" />);
    expect(screen.getByRole("heading", { name: "Video mẫu" })).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});

describe("SceneStrip", () => {
  it("seeks with a click on the scene start", () => {
    const onSeek = vi.fn();
    render(<SceneStrip scenes={[{ id: "1", label: "Mở đầu", duration: 4 }, { id: "2", label: "Kết", duration: 6 }]} onSeek={onSeek} />);
    fireEvent.click(screen.getByRole("button", { name: /Kết/ }));
    expect(onSeek).toHaveBeenCalledWith(4);
  });
});
