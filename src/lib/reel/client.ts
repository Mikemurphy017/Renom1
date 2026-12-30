"use client";

import * as React from "react";
import { toast } from "sonner";
import { persistTake } from "@/lib/video/client";
import type { Take } from "@/lib/media/takes";
import type { AdvisorProfile, ReelOptions, RenderedVideo, StoredTake, Video } from "@/lib/types";
import type { ReelView } from "./server";
export type { ReelView } from "./server";

/**
 * The automatic finish, from the browser: save the take, start the job, and
 * follow it until the finished video is the video's output. No Edit step.
 */

export const DEFAULT_REEL: ReelOptions = { edit: "ai", captionsStyle: "auto", trimPauses: true, effects: [] };

export function newReelOptions(profile: Pick<AdvisorProfile, "motion19">): ReelOptions {
  return profile.motion19 ? { ...DEFAULT_REEL, motion19: true } : DEFAULT_REEL;
}

export function useReelConfigured() {
  const [configured, setConfigured] = React.useState<boolean | null>(null);
  React.useEffect(() => {
    fetch("/api/reel", { cache: "no-store" }).then((r) => r.json()).then((j) => setConfigured(!!j?.configured)).catch(() => setConfigured(null));
  }, []);
  return configured;
}

type Update = (id: string, patch: Partial<Video>) => void;

/** Saves the take if needed and starts finishing it. The video moves to Review, which shows the progress. */
export async function finishTake(video: Pick<Video, "id"> & Partial<Pick<Video, "clipOf" | "format">>, take: Take | StoredTake, update: Update, chosen: ReelOptions = DEFAULT_REEL): Promise<void> {
  const options = reelOptionsFor(video, chosen);
  update(video.id, { reel: { jobId: "", status: "working", stage: take && "sourceId" in take ? "queued" : "uploading", options, startedAt: new Date().toISOString() }, output: undefined });
  try {
    const stored: StoredTake = "sourceId" in take ? take : await persistTake(video.id, take);
    if (!("sourceId" in take)) update(video.id, { take: stored });
    const r = await fetch("/api/reel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ videoId: video.id, sourceId: stored.sourceId, options }) });
    const j = await r.json().catch(() => null);
    if (!r.ok || !j?.ok) throw new Error(j?.error ?? "Couldn’t start finishing the video.");
    applyReel(video.id, j.job as ReelView, update, stored);
  } catch (e) {
    update(video.id, { reel: { jobId: "", status: "failed", error: (e as Error).message, options, startedAt: new Date().toISOString() } });
    toast.error("Couldn’t finish the video", { description: (e as Error).message });
  }
}

/** A clip of a long recording edits only its own range, as a vertical short. */
export function reelOptionsFor(video: Partial<Pick<Video, "clipOf" | "format">>, options: ReelOptions): ReelOptions {
  if (!video.clipOf) return options;
  return { ...options, clip: { start: video.clipOf.start, end: video.clipOf.end }, vertical: video.format !== "long" };
}

/** Mirrors a job onto the video: its status, and when ready, the finished file as the output. */
export function applyReel(videoId: string, job: ReelView, update: Update, take?: Pick<StoredTake, "width" | "height">) {
  const reel = { jobId: job.id, status: job.status, stage: job.stage, error: job.error, options: job.options, motion19Count: job.motion19Count, startedAt: new Date().toISOString() };
  if (job.status !== "ready" || !job.output) return update(videoId, { reel });
  const o = job.output;
  const tall = (o.height ?? take?.height ?? 1920) >= (o.width ?? take?.width ?? 1080);
  const output: RenderedVideo = {
    id: o.id, url: o.url, durationSec: o.durationSec, sizeBytes: o.sizeBytes,
    width: o.width, height: o.height, aspect: tall ? "9:16" : "16:9", renderedAt: new Date().toISOString(),
  };
  update(videoId, { reel, output, runtimeSec: Math.round(o.durationSec) || undefined });
}

/** Follows a working job (every few seconds while it's open). */
export function useReelFollow(video: Video, update: Update) {
  const id = video.reel?.status === "working" ? video.reel.jobId : "";
  const [stageText, setStageText] = React.useState<string>("");
  React.useEffect(() => {
    if (!id) return;
    let alive = true;
    const tick = async () => {
      const j = await fetch(`/api/reel/${id}`, { cache: "no-store" }).then((r) => r.json()).catch(() => null);
      if (!alive || !j?.ok) return;
      const job = j.job as ReelView;
      setStageText(job.stageText);
      if (job.status === "ready") toast.success("Your video is ready", { description: job.skipped || job.options.motion19 ? undefined : "Edited for you: cuts, captions, motion graphics and sound." });
      if (job.status === "failed") toast.error("The video couldn’t be finished", { description: job.error });
      if (job.status !== "working" || job.stage !== video.reel?.stage) applyReel(video.id, job, update, video.take);
    };
    void tick();
    const t = window.setInterval(tick, 4000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  return stageText;
}
