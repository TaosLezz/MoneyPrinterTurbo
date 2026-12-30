"use client";

import * as React from "react";
import { Download, Pause, Play, RotateCcw, RotateCw, Volume2, VolumeX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { cn } from "@/lib/utils/cn";
import { fetchPeaks } from "./peaks";
import { usePlaybackRegistration } from "./hooks";
import { Waveform } from "./Waveform";
import { formatDuration, clamp } from "./time";
import { MediaRange } from "./MediaRange";
import type { MediaRef } from "./types";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2] as const;

export interface AudioPlayerProps {
  media: MediaRef;
  variant?: "row" | "full";
  /** Synchronised groups: players with the same group do not pause each other. */
  group?: string | null;
  className?: string;
  labels?: Partial<AudioLabels>;
  /** Play once when shown: only for a sound the person just asked for. Give the player a `key` per sound. */
  autoPlay?: boolean;
  onEnded?: () => void;
}

export interface AudioLabels {
  play: string;
  pause: string;
  back: string;
  forward: string;
  speed: string;
  volume: string;
  mute: string;
  unmute: string;
  download: string;
  seek: string;
  noWave: string;
  loadError: string;
  retry: string;
}

function defaultLabels(t: ReturnType<typeof useT<keyof typeof uiMessages.vi>>): AudioLabels {
  return {
    play: t("play"),
    pause: t("pause"),
    back: t("back5"),
    forward: t("forward5"),
    speed: t("speed"),
    volume: t("volume"),
    mute: t("mute"),
    unmute: t("unmute"),
    download: t("download"),
    seek: t("seek"),
    noWave: t("noWave"),
    loadError: t("audioError"),
    retry: t("retry"),
  };
}

/**
 * Audio with native controls drawn in our tokens. `preload="none"`: nothing is fetched until play.
 * The waveform comes from the peaks route; without it a plain progress line is shown.
 */
export function AudioPlayer({ media, variant = "row", group = null, className, labels, autoPlay = false, onEnded }: AudioPlayerProps) {
  const t = useT(uiMessages);
  const L = { ...defaultLabels(t), ...labels };
  const audio = React.useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = React.useState(false);
  const [time, setTime] = React.useState(0);
  const [duration, setDuration] = React.useState<number | null>(media.duration ?? null);
  const [speed, setSpeed] = React.useState<number>(1);
  const [volume, setVolume] = React.useState(1);
  const [muted, setMuted] = React.useState(false);
  const [peaks, setPeaks] = React.useState<number[] | null>(null);
  const [error, setError] = React.useState(false);
  const [loadRequested, setLoadRequested] = React.useState(false);

  const registration = usePlaybackRegistration(() => audio.current?.pause(), group);

  // Peaks load only for the full view, or for the row once the user has played it.
  React.useEffect(() => {
    if (variant !== "full" && !loadRequested) return;
    const ac = new AbortController();
    void fetchPeaks(media, variant === "full" ? 400 : 120, ac.signal).then((p) => setPeaks(p));
    return () => ac.abort();
  }, [media, variant, loadRequested]);

  // Remove the source on unmount. Restoring it below covers React StrictMode's second mount.
  React.useEffect(() => {
    const el = audio.current;
    return () => {
      if (el) {
        el.pause();
        el.removeAttribute("src");
        el.load();
      }
    };
  }, []);
  React.useEffect(() => {
    const el = audio.current;
    if (el && !el.getAttribute("src")) el.src = media.url;
  }, [media.url]);

  React.useEffect(() => {
    if (audio.current) audio.current.playbackRate = speed;
  }, [speed]);

  const start = async () => {
    setLoadRequested(true);
    try {
      await audio.current?.play();
    } catch (reason) {
      // Stopped before it began, or a browser that wants one more click: the play button is still there.
      if (!(reason instanceof DOMException && ["AbortError", "NotAllowedError"].includes(reason.name))) setError(true);
    }
  };
  React.useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- playback is external state, started once
    if (autoPlay) void start();
    // Only on mount: a later render never starts a sound by itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggle = () => (audio.current?.paused ? void start() : audio.current?.pause());

  const seekTo = (seconds: number) => {
    const el = audio.current;
    if (!el) return;
    const max = duration ?? el.duration ?? seconds;
    el.currentTime = clamp(seconds, 0, Number.isFinite(max) ? max : seconds);
    setTime(el.currentTime);
  };

  const progress = duration && duration > 0 ? clamp(time / duration, 0, 1) : 0;

  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget) return;
    if (e.key === " " || e.key === "k") {
      e.preventDefault();
      toggle();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      seekTo(time - (e.shiftKey ? 1 : 5));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      seekTo(time + (e.shiftKey ? 1 : 5));
    }
  };

  const audioEl = (
    <audio
      ref={audio}
      src={media.url}
      preload="none"
      onPlay={() => {
        setPlaying(true);
        registration.onPlaying();
      }}
      onPause={() => {
        setPlaying(false);
        registration.onStopped();
      }}
      onEnded={() => {
        setPlaying(false);
        registration.onStopped();
        onEnded?.();
      }}
      onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
      onLoadedMetadata={(e) => {
        const d = e.currentTarget.duration;
        setDuration(Number.isFinite(d) ? d : null);
      }}
      onError={() => setError(true)}
    />
  );

  if (error) {
    return (
      <div role="alert" className={cn("flex items-center gap-3 rounded-sm border border-danger/40 bg-danger-soft p-2 text-sm", className)}>
        <span className="min-w-0 flex-1 truncate text-danger">{L.loadError}</span>
        <Button
          variant="secondary"
          size="sm"
          icon={<RotateCcw />}
          onClick={() => {
            setError(false);
            audio.current?.load();
          }}
        >
          {L.retry}
        </Button>
      </div>
    );
  }

  if (variant === "row") {
    return (
      <div className={cn("flex min-w-0 items-center gap-3", className)}>
        {audioEl}
        <IconButton
          label={playing ? L.pause : L.play}
          variant="secondary"
          size="sm"
          onClick={toggle}
          aria-pressed={playing}
        >
          {playing ? <Pause /> : <Play />}
        </IconButton>
        <div className="min-w-0 flex-1">
          {peaks ? (
            <Waveform peaks={peaks} progress={progress} onSeek={(f) => seekTo(f * (duration ?? 0))} label={`${L.seek}: ${media.name}`} className="h-6" />
          ) : (
            <div
              role="progressbar"
              aria-label={`${L.seek}: ${media.name}`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(progress * 100)}
              className="relative h-1 w-full rounded-xs bg-border"
            >
              <div className="absolute inset-y-0 left-0 bg-accent" style={{ width: `${progress * 100}%` }} />
            </div>
          )}
        </div>
        <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
          {formatDuration(time)} / {formatDuration(duration)}
        </span>
      </div>
    );
  }

  return (
    <div
      role="group"
      aria-label={media.name}
      tabIndex={0}
      onKeyDown={onKey}
      className={cn("flex flex-col gap-3 rounded-md border border-border bg-surface p-3", className)}
    >
      {audioEl}
      {peaks ? (
        <Waveform peaks={peaks} progress={progress} onSeek={(f) => seekTo(f * (duration ?? 0))} label={`${L.seek}: ${media.name}`} />
      ) : (
        <div className="flex flex-col gap-2">
          <p className="text-xs text-muted-foreground">{L.noWave}</p>
          <MediaRange
            value={time}
            max={duration ?? 0}
            step={0.1}
            label={L.seek}
            valueText={t("timeOf", { time: formatDuration(time), duration: formatDuration(duration) })}
            onValueChange={seekTo}
            className="w-full"
          />
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <IconButton label={L.back} variant="ghost" size="sm" onClick={() => seekTo(time - 5)}>
          <RotateCcw />
        </IconButton>
        <IconButton label={playing ? L.pause : L.play} variant="secondary" size="md" onClick={toggle}>
          {playing ? <Pause /> : <Play />}
        </IconButton>
        <IconButton label={L.forward} variant="ghost" size="sm" onClick={() => seekTo(time + 5)}>
          <RotateCw />
        </IconButton>
        <span className="font-mono text-sm tabular-nums">
          {formatDuration(time)} / {formatDuration(duration)}
        </span>
        <label className="ml-auto flex items-center gap-1 text-sm">
          <span className="sr-only">{L.speed}</span>
          <select
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
            aria-label={L.speed}
            className="h-8 cursor-pointer appearance-none rounded-md bg-transparent px-2 text-center font-mono text-sm text-secondary-foreground hover:bg-hover hover:text-foreground"
          >
            {SPEEDS.map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-1">
          <IconButton
            label={muted ? L.unmute : L.mute}
            variant="ghost"
            size="sm"
            onClick={() => {
              setMuted((m) => {
                if (audio.current) audio.current.muted = !m;
                return !m;
              });
            }}
          >
            {muted || volume === 0 ? <VolumeX /> : <Volume2 />}
          </IconButton>
          <MediaRange
            value={volume}
            max={1}
            step={0.05}
            label={L.volume}
            onValueChange={(v) => {
              setVolume(v);
              if (audio.current) audio.current.volume = v;
            }}
            className="w-20 max-sm:hidden"
          />
        </div>
        <a
          href={media.download}
          download={media.name}
          className="inline-flex h-8 items-center gap-2 rounded-md px-2.5 text-sm text-secondary-foreground hover:bg-hover hover:text-foreground"
        >
          <Download className="size-4" aria-hidden />
          {L.download}
        </a>
      </div>
    </div>
  );
}
