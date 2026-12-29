"use client";

import * as React from "react";
import { Captions, Download, Maximize, Minimize, Pause, PictureInPicture2, Play, RotateCcw, SkipBack, SkipForward, StepBack, StepForward, Volume2, VolumeX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { cn } from "@/lib/utils/cn";
import { isEditableTarget, videoKeyAction } from "./keys";
import { usePlaybackRegistration } from "./hooks";
import { aspectLabel, clamp, formatDuration, percentOf, snapToFrame } from "./time";
import type { Marker, MediaRef } from "./types";

function noopSubscribe() {
  return () => undefined;
}

export interface VideoTrack {
  src: string;
  label: string;
  srcLang: string;
  default?: boolean;
}

export interface VideoPlayerHandle {
  seek: (seconds: number) => void;
  play: () => Promise<void>;
  pause: () => void;
  readonly currentTime: number;
}

export interface VideoPlayerProps {
  media: MediaRef;
  poster?: string | null;
  tracks?: VideoTrack[];
  markers?: Marker[];
  /** Called on every time update, in seconds. */
  onTime?: (seconds: number) => void;
  /** Frames per second, for frame stepping. Default 30. */
  fps?: number;
  /** Unloads the source when scrolled off screen (use inside long lists). */
  unloadOffscreen?: boolean;
  /** Synchronised group: players in the same group do not pause each other. */
  group?: string | null;
  ref?: React.Ref<VideoPlayerHandle>;
  className?: string;
  /** Muted by default: the video never starts with sound on its own. */
  label?: string;
}

const TONE_CLASS: Record<NonNullable<Marker["tone"]>, string> = {
  neutral: "bg-secondary-foreground",
  accent: "bg-accent",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
};

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];

/**
 * Video with our own controls. `preload="metadata"`, correct box for the media's aspect ratio,
 * fits the viewport height, and shows a cause and a retry button on error.
 */
export function VideoPlayer({
  media,
  poster,
  tracks = [],
  markers = [],
  onTime,
  fps = 30,
  unloadOffscreen = false,
  group = null,
  ref,
  className,
  label = "Video",
}: VideoPlayerProps) {
  const video = React.useRef<HTMLVideoElement>(null);
  const wrap = React.useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = React.useState(false);
  const [time, setTime] = React.useState(0);
  const [duration, setDuration] = React.useState<number | null>(media.duration ?? null);
  const [rate, setRate] = React.useState(1);
  const [volume, setVolume] = React.useState(1);
  const [muted, setMuted] = React.useState(false);
  const [captions, setCaptions] = React.useState(false);
  const [fullscreen, setFullscreen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [attempt, setAttempt] = React.useState(0);
  const [onScreen, setOnScreen] = React.useState(true);
  const [pip, setPip] = React.useState(false);
  // Server and first client render must match, so PiP is only offered after hydration.
  const pipSupported = React.useSyncExternalStore(
    noopSubscribe,
    () => Boolean(document.pictureInPictureEnabled),
    () => false,
  );

  const registration = usePlaybackRegistration(() => video.current?.pause(), group);
  const loaded = !unloadOffscreen || onScreen;
  const ratio = media.width && media.height ? media.width / media.height : 16 / 9;

  // Remove the source on unmount. Restoring it below covers React StrictMode's second mount.
  React.useEffect(() => {
    const el = video.current;
    return () => {
      if (el) {
        el.pause();
        el.removeAttribute("src");
        el.load();
      }
    };
  }, []);
  React.useEffect(() => {
    const el = video.current;
    if (el && loaded && !el.getAttribute("src")) el.src = media.url;
  }, [loaded, media.url]);

  React.useEffect(() => {
    if (!unloadOffscreen || !wrap.current || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([entry]) => {
      setOnScreen(Boolean(entry?.isIntersecting));
      if (!entry?.isIntersecting) video.current?.pause();
    });
    io.observe(wrap.current);
    return () => io.disconnect();
  }, [unloadOffscreen]);

  React.useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === wrap.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  React.useEffect(() => {
    const el = video.current;
    if (!el || !el.textTracks) return;
    for (const t of Array.from(el.textTracks)) t.mode = captions ? "showing" : "hidden";
  }, [captions, loaded, attempt]);

  React.useEffect(() => {
    if (video.current) video.current.playbackRate = rate;
  }, [rate]);

  React.useImperativeHandle(
    ref,
    () => ({
      seek: (seconds: number) => {
        const el = video.current;
        if (el) el.currentTime = clamp(seconds, 0, el.duration || seconds);
      },
      play: async () => {
        await video.current?.play();
      },
      pause: () => video.current?.pause(),
      get currentTime() {
        return video.current?.currentTime ?? 0;
      },
    }),
    [],
  );

  const seekTo = (seconds: number) => {
    const el = video.current;
    if (!el) return;
    const max = Number.isFinite(el.duration) ? el.duration : seconds;
    el.currentTime = clamp(seconds, 0, max);
    setTime(el.currentTime);
    onTime?.(el.currentTime);
  };

  const togglePlay = async () => {
    const el = video.current;
    if (!el) return;
    if (el.paused) {
      try {
        await el.play();
      } catch {
        setError("Không phát được video. Thử lại hoặc tải về để xem.");
      }
    } else {
      el.pause();
    }
  };

  const step = (direction: 1 | -1) => {
    const el = video.current;
    if (!el) return;
    el.pause();
    seekTo(snapToFrame(el.currentTime + direction / fps, fps));
  };

  const setVol = (v: number) => {
    const el = video.current;
    const next = clamp(v, 0, 1);
    setVolume(next);
    if (el) {
      el.volume = next;
      el.muted = next === 0;
    }
    setMuted(next === 0);
  };

  const toggleMute = () => {
    const el = video.current;
    const next = !muted;
    setMuted(next);
    if (el) el.muted = next;
  };

  const toggleFullscreen = async () => {
    if (document.fullscreenElement) {
      await document.exitFullscreen().catch(() => undefined);
    } else {
      await wrap.current?.requestFullscreen?.().catch(() => undefined);
    }
  };

  const togglePip = async () => {
    const el = video.current;
    if (!el || !document.pictureInPictureEnabled) return;
    try {
      if (document.pictureInPictureElement) {
        await document.exitPictureInPicture();
        setPip(false);
      } else {
        await el.requestPictureInPicture();
        setPip(true);
      }
    } catch {
      setPip(false);
    }
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (isEditableTarget(event.target)) return;
    const action = videoKeyAction(event.key, event.shiftKey);
    if (!action) return;
    const el = video.current;
    if (!el) return;
    event.preventDefault();
    switch (action.type) {
      case "toggle":
        void togglePlay();
        break;
      case "seekBy":
        seekTo(el.currentTime + action.seconds);
        break;
      case "frame":
        step(action.direction);
        break;
      case "volumeBy":
        setVol(volume + action.delta);
        break;
      case "mute":
        toggleMute();
        break;
      case "fullscreen":
        void toggleFullscreen();
        break;
      case "captions":
        setCaptions((c) => !c);
        break;
      case "seekFraction":
        seekTo(action.fraction * (duration ?? 0));
        break;
      case "rateBy":
        setRate((r) => clamp(Math.round((r + action.delta) * 4) / 4, 0.5, 2));
        break;
    }
  };

  const fraction = duration && duration > 0 ? clamp(time / duration, 0, 1) : 0;
  const hasCaptions = tracks.length > 0;

  return (
    <div
      role="group"
      aria-label={label}
      tabIndex={0}
      onKeyDown={onKeyDown}
      className={cn("flex flex-col gap-2", className)}
    >
      <div
        ref={wrap}
        className="relative mx-auto w-full overflow-hidden rounded-md bg-black"
        style={{
          aspectRatio: String(ratio),
          // Fits the viewport height without shifting the layout.
          maxWidth: `min(100%, calc((100dvh - 16rem) * ${ratio}))`,
        }}
      >
        {error ? (
          <div role="alert" className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-background p-4 text-center text-sm">
            <p className="text-danger">{error}</p>
            <Button
              variant="secondary"
              size="sm"
              icon={<RotateCcw />}
              onClick={() => {
                setError(null);
                setAttempt((a) => a + 1);
              }}
            >
              Thử lại
            </Button>
          </div>
        ) : null}
        <video
          key={attempt}
          ref={video}
          src={loaded ? media.url : undefined}
          poster={poster ?? media.poster ?? undefined}
          preload="metadata"
          playsInline
          muted={muted}
          className="absolute inset-0 size-full object-contain"
          onPlay={(e) => {
            setPlaying(true);
            if (!e.currentTarget.muted) registration.onPlaying();
          }}
          onPause={() => {
            setPlaying(false);
            registration.onStopped();
          }}
          onEnded={() => {
            setPlaying(false);
            registration.onStopped();
          }}
          onTimeUpdate={(e) => {
            setTime(e.currentTarget.currentTime);
            onTime?.(e.currentTarget.currentTime);
          }}
          onLoadedMetadata={(e) => {
            const d = e.currentTarget.duration;
            setDuration(Number.isFinite(d) ? d : null);
          }}
          onError={() => setError("Không mở được video. File có thể đã bị xóa hoặc hỏng.")}
          onClick={() => void togglePlay()}
        >
          {tracks.map((t) => (
            <track key={t.src} kind="captions" src={t.src} label={t.label} srcLang={t.srcLang} default={t.default} />
          ))}
        </video>
      </div>

      {/* Scrubber with playhead and marker ticks. */}
      <div className="relative mx-auto w-full pt-3">
        <div className="relative h-5">
          {markers.map((m) => (
            <span
              key={`${m.start}-${m.label}`}
              title={m.label}
              className={cn("absolute top-0 h-2 w-0.5", TONE_CLASS[m.tone ?? "neutral"])}
              style={{ left: `${percentOf(m.start, duration)}%`, width: m.end != null ? `${percentOf(m.end - m.start, duration)}%` : undefined }}
            />
          ))}
          <input
            type="range"
            min={0}
            max={duration ?? 0}
            step={1 / fps}
            value={time}
            aria-label="Vị trí"
            aria-valuetext={`${formatDuration(time)} trên ${formatDuration(duration)}`}
            onChange={(e) => seekTo(Number(e.target.value))}
            className="absolute inset-x-0 top-2 w-full accent-[var(--accent)]"
            style={{ ["--progress" as string]: `${fraction * 100}%` }}
          />
        </div>
        {markers.length > 0 ? (
          <ul className="mt-1 flex flex-wrap gap-x-3 text-xs text-secondary-foreground">
            {markers.map((m) => (
              <li key={`${m.start}-${m.label}`}>
                <button type="button" className="font-mono tabular-nums hover:underline" onClick={() => seekTo(m.start)}>
                  {formatDuration(m.start)}
                </button>{" "}
                {m.label}
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-1">
        <IconButton label="Lùi một khung hình" variant="ghost" size="sm" onClick={() => step(-1)}>
          <StepBack />
        </IconButton>
        <IconButton label={playing ? "Tạm dừng" : "Phát"} variant="secondary" size="md" onClick={() => void togglePlay()}>
          {playing ? <Pause /> : <Play />}
        </IconButton>
        <IconButton label="Tiến một khung hình" variant="ghost" size="sm" onClick={() => step(1)}>
          <StepForward />
        </IconButton>
        <IconButton label="Lùi 5 giây" variant="ghost" size="sm" onClick={() => seekTo(time - 5)}>
          <SkipBack />
        </IconButton>
        <IconButton label="Tiến 5 giây" variant="ghost" size="sm" onClick={() => seekTo(time + 5)}>
          <SkipForward />
        </IconButton>
        <span className="font-mono text-sm tabular-nums" aria-live="off">
          {formatDuration(time)} / {formatDuration(duration)}
        </span>
        {media.width && media.height ? (
          <span className="font-mono text-xs tabular-nums text-muted-foreground">
            {media.height}p · {aspectLabel(media.width, media.height)}
          </span>
        ) : null}
        <div className="ml-auto flex flex-wrap items-center gap-1">
          <label className="flex items-center gap-1 text-sm">
            <span className="sr-only">Tốc độ</span>
            <select
              value={rate}
              onChange={(e) => setRate(Number(e.target.value))}
              className="h-8 rounded-sm border border-input-border bg-elevated px-2 font-mono text-sm"
            >
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s}×
                </option>
              ))}
            </select>
          </label>
          <IconButton label={muted ? "Bật tiếng" : "Tắt tiếng"} variant="ghost" size="sm" onClick={toggleMute}>
            {muted ? <VolumeX /> : <Volume2 />}
          </IconButton>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={muted ? 0 : volume}
            aria-label="Âm lượng"
            onChange={(e) => setVol(Number(e.target.value))}
            className="w-20 accent-[var(--accent)]"
          />
          {hasCaptions ? (
            <IconButton label={captions ? "Tắt phụ đề" : "Bật phụ đề"} variant="ghost" size="sm" onClick={() => setCaptions((c) => !c)} aria-pressed={captions}>
              <Captions />
            </IconButton>
          ) : null}
          {pipSupported ? (
            <IconButton label={pip ? "Thoát cửa sổ nổi" : "Cửa sổ nổi"} variant="ghost" size="sm" onClick={() => void togglePip()}>
              <PictureInPicture2 />
            </IconButton>
          ) : null}
          <IconButton label={fullscreen ? "Thoát toàn màn hình" : "Toàn màn hình"} variant="ghost" size="sm" onClick={() => void toggleFullscreen()}>
            {fullscreen ? <Minimize /> : <Maximize />}
          </IconButton>
          <a
            href={media.download}
            download={media.name}
            className="inline-flex h-8 items-center gap-2 rounded-md border border-border bg-elevated px-3 text-sm hover:border-border-strong"
          >
            <Download className="size-4" aria-hidden />
            Tải về
          </a>
        </div>
      </div>
    </div>
  );
}
