import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { promises as fs } from "node:fs";
import os from "node:os";
import path from "node:path";
import { getJSON, putJSON } from "@/lib/storage/objects";
import { baseUrl } from "@/lib/email";
import { getUpload, isStorageId, saveUpload } from "@/lib/video/storage";
import { probe } from "@/lib/video/local/ffmpeg";
import { listUsers, type User } from "@/lib/auth/server";
import type { ReelOptions } from "@/lib/types";

/**
 * The automatic finish for every take, run by the reel worker
 * (services/reel-worker, built on vendor/reel-effects): pauses cut, captions,
 * and any chosen effects, placed from the words. Renom starts a job, the
 * worker downloads the take from a signed link, and when it's done the
 * finished MP4 is copied into Renom's storage and becomes the video's output.
 *
 * REEL_WORKER_URL + REEL_WORKER_KEY switch it on. Without them, the take is
 * used as it is (nothing is lost; it just isn't trimmed or captioned).
 */

const URL_ = () => (process.env.REEL_WORKER_URL?.trim() ?? "").replace(/\/+$/, "");
const KEY = () => process.env.REEL_WORKER_KEY?.trim() ?? "";
export const reelConfigured = () => !!URL_() && !!KEY();

export const CAPTION_STYLES = ["auto", "shadow", "clean", "bold", "pill", "grey", "none"] as const;
export const EDIT_LEVELS = ["ai", "light", "captions"] as const;
export const AUTO_EFFECTS = ["pop-word", "lean-in", "slow-push", "spotlight"] as const;
export const GRADES = ["warm", "cool", "pop", "bw", "moody", "film", "bright", "natural"] as const;
export const DEFAULT_REEL: ReelOptions = { edit: "ai", captionsStyle: "auto", trimPauses: true, effects: [] };

/** Only what the worker allows: never logo-link. */
export function cleanOptions(raw: unknown): ReelOptions {
  const r = (raw ?? {}) as Partial<ReelOptions>;
  const style = (CAPTION_STYLES as readonly string[]).includes(r.captionsStyle ?? "") ? (r.captionsStyle as ReelOptions["captionsStyle"]) : "auto";
  const edit = (EDIT_LEVELS as readonly string[]).includes(r.edit ?? "") ? (r.edit as NonNullable<ReelOptions["edit"]>) : "ai";
  const effects = (Array.isArray(r.effects) ? r.effects : [])
    .map(String)
    .filter((e) => (AUTO_EFFECTS as readonly string[]).includes(e) || (/^grade:/.test(e) && (GRADES as readonly string[]).includes(e.slice(6))))
    .slice(0, 6);
  // One grade at most.
  const grades = effects.filter((e) => e.startsWith("grade:"));
  const c = r.clip;
  const start = Number(c?.start);
  const end = Number(c?.end);
  const clip = c && Number.isFinite(start) && Number.isFinite(end) && start >= 0 && end - start >= 5 && end - start <= 180 ? { start: Math.round(start * 100) / 100, end: Math.round(end * 100) / 100 } : undefined;
  return {
    edit,
    ...(r.motion19 === true && edit !== "captions" && effects.every((e) => e.startsWith("grade:")) ? { motion19: true } : {}),
    captionsStyle: style,
    trimPauses: r.trimPauses !== false,
    effects: [...new Set([...effects.filter((e) => !e.startsWith("grade:")), ...grades.slice(-1)])],
    ...(clip ? { clip } : {}),
    ...(r.vertical === true ? { vertical: true } : {}),
  };
}

export interface ReelJob {
  id: string;
  userId: string;
  videoId?: string;
  sourceId: string;
  options: ReelOptions;
  workerId?: string;
  status: "working" | "ready" | "failed";
  stage?: string;
  /** When the current stage began (a job stuck in one stage too long is failed). */
  stageSince?: string;
  error?: string;
  /** The finished file in Renom's storage. */
  uploadId?: string;
  durationSec?: number;
  width?: number;
  height?: number;
  sizeBytes?: number;
  /** Worker timings and peak memory, for the record. */
  metrics?: Record<string, unknown>;
  /** True when the worker isn't set up and the take was used as it is. */
  skipped?: boolean;
  attempts: number;
  createdAt: string;
  updatedAt: string;
}

export class ReelError extends Error {
  constructor(message: string, readonly status = 400) {
    super(message);
  }
}

const now = () => new Date().toISOString();
const slug = (id: string) => id.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 40);
export const isReelId = (id: unknown): id is string => typeof id === "string" && /^rj[a-f0-9]{18}$/.test(id);
const jobKey = (id: string) => `reeljob/${id}.json`;
const indexKey = (userId: string) => `reelidx/${slug(userId)}.json`;
const getJob = (id: string) => (isReelId(id) ? getJSON<ReelJob>(jobKey(id)).catch(() => null) : Promise.resolve(null));
const saveJob = (j: ReelJob) => putJSON(jobKey(j.id), { ...j, updatedAt: now() });
const readIndex = async (userId: string) => (await getJSON<{ ids: string[] }>(indexKey(userId)).catch(() => null))?.ids ?? [];

// ── The signed link the worker downloads the take from ──

const sign = (id: string) => createHmac("sha256", KEY() || "unset").update(`reel-source:${id}`).digest("hex").slice(0, 40);
export function sourceTokenOk(id: string, token: string | null) {
  if (!KEY() || !token) return false;
  const a = Buffer.from(sign(id));
  const b = Buffer.from(token);
  return a.length === b.length && timingSafeEqual(a, b);
}
/** The worker reaches Renom here (REEL_SOURCE_BASE when it should use a private address). */
const sourceUrl = (job: ReelJob) => `${(process.env.REEL_SOURCE_BASE?.trim() || baseUrl()).replace(/\/+$/, "")}/api/reel/source/${job.id}?t=${sign(job.id)}`;
export async function sourceUploadFor(id: string) {
  const j = await getJob(id);
  return j && j.status === "working" ? getUpload(j.sourceId) : null;
}

// ── Talking to the worker ──

async function worker<T>(p: string, init: RequestInit & { timeout?: number } = {}): Promise<T> {
  const res = await fetch(`${URL_()}${p}`, { ...init, headers: { Authorization: `Bearer ${KEY()}`, "Content-Type": "application/json", ...((init.headers as Record<string, string>) ?? {}) }, cache: "no-store", signal: AbortSignal.timeout(init.timeout ?? 30_000) });
  const body = (await res.json().catch(() => ({}))) as T & { error?: string };
  if (!res.ok) throw new ReelError(body.error ? `The video finisher said: ${body.error}` : `The video finisher answered ${res.status}.`, res.status >= 500 ? 502 : res.status);
  return body;
}

// ── Jobs ──

/** The looks and effects of the advisor's last few finished edits, newest first, so the next one looks different. */
async function editHistory(userId: string): Promise<{ looks: string[]; effects: string[] }> {
  const ids = (await readIndex(userId)).slice(0, 8);
  const jobs = (await Promise.all(ids.map(getJob))).filter((j): j is ReelJob => !!j && j.status === "ready" && !!j.metrics);
  jobs.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  const looks: string[] = [];
  const effects: string[] = [];
  for (const j of jobs.slice(0, 5)) {
    const m = j.metrics as { look?: unknown; plan?: unknown };
    if (typeof m.look === "string") looks.push(m.look);
    if (Array.isArray(m.plan)) for (const d of m.plan) if (d && typeof (d as { fx?: unknown }).fx === "string") effects.push((d as { fx: string }).fx);
  }
  return { looks: looks.slice(0, 5), effects: effects.slice(0, 60) };
}

export async function startReel(user: User, b: { videoId?: unknown; sourceId?: unknown; options?: unknown }): Promise<ReelJob> {
  const sourceId = String(b.sourceId ?? "");
  if (!isStorageId(sourceId)) throw new ReelError("Save the take first.");
  const rec = await getUpload(sourceId);
  if (!rec) throw new ReelError("That take couldn’t be found. Record or upload it again.", 404);
  const job: ReelJob = {
    id: `rj${randomBytes(9).toString("hex")}`,
    userId: user.id,
    videoId: typeof b.videoId === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(b.videoId) ? b.videoId : undefined,
    sourceId,
    options: cleanOptions(b.options),
    status: "working",
    stage: "queued",
    attempts: 0,
    createdAt: now(),
    updatedAt: now(),
  };
  if (!reelConfigured()) {
    // A clip can't be "the take as it is": the take is the whole long recording.
    if (job.options.clip) throw new ReelError("Finishing clips isn’t switched on yet.", 503);
    // Not switched on: the take is the finished video, untouched.
    Object.assign(job, { status: "ready", stage: "done", skipped: true, uploadId: rec.id, durationSec: rec.durationSec });
  } else {
    await saveJob(job); // the signed link needs the job to exist
    const w = await worker<{ id: string }>("/jobs", {
      method: "POST",
      body: JSON.stringify({
        video_url: sourceUrl(job),
        options: {
          edit: job.options.edit ?? "ai",
          captions_style: job.options.captionsStyle,
          trim_pauses: job.options.trimPauses,
          effects: job.options.effects,
          ...(job.options.motion19 ? { motion19: true } : { name: user.name, history: await editHistory(user.id) }),
          ...(job.options.clip ? { clip: [job.options.clip.start, job.options.clip.end] } : {}),
          ...(job.options.vertical ? { aspect: "9:16" } : {}),
        },
      }),
    });
    job.workerId = w.id;
  }
  await saveJob(job);
  await putJSON(indexKey(user.id), { ids: [job.id, ...(await readIndex(user.id))].slice(0, 300) });
  return job;
}

const STAGE_TEXT: Record<string, string> = { queued: "Waiting its turn", downloading: "Getting your take", trimming: "Cutting the pauses", transcribing: "Listening for every word", planning: "Planning your edit", captioning: "Adding captions", rendering: "Adding captions, motion graphics and sound", copying: "Saving the finished video", done: "Done" };
export const stageText = (s?: string) => STAGE_TEXT[s ?? ""] ?? "Working on it";

const busy = new Map<string, Promise<ReelJob | null>>();
/** A job whose stage hasn't moved in this long is treated as stuck (the worker's own limit is 60 minutes a job). */
const STUCK_MS = 75 * 60_000;

/** Looks at one job and, when the worker is done, copies the result into Renom's storage. */
export function advanceReel(id: string): Promise<ReelJob | null> {
  const running = busy.get(id);
  if (running) return running;
  const p = (async () => {
    const job = await getJob(id);
    if (!job || job.status !== "working" || !job.workerId) return job;
    let w: { status: string; stage?: string; error?: string; metrics?: Record<string, unknown> };
    try {
      w = await worker(`/jobs/${job.workerId}`);
    } catch (e) {
      // The worker forgot the job (restart) or is down: give up after a while.
      job.attempts++;
      if ((e as ReelError).status === 404 || job.attempts > 120) Object.assign(job, { status: "failed", error: "The video finisher lost this one. Please try again." });
      await saveJob(job);
      return job;
    }
    if (w.status === "failed") {
      Object.assign(job, { status: "failed", stage: "failed", error: w.error || "This one couldn’t be finished. Please try again." });
      await saveJob(job);
      return job;
    }
    if (w.status !== "done") {
      if (w.stage !== job.stage) {
        Object.assign(job, { stage: w.stage, stageSince: now() });
        await saveJob(job);
      } else if (w.stage !== "queued" && Date.now() - Date.parse(job.stageSince ?? job.createdAt) > STUCK_MS) {
        // The worker has its own time limits; this catches one that stopped reporting progress.
        Object.assign(job, { status: "failed", stage: "failed", error: "The video got stuck while being finished and was stopped. Please try again." });
        await saveJob(job);
      }
      return job;
    }
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "renom-reel-"));
    try {
      job.stage = "copying";
      const file = path.join(dir, "effects.mp4");
      const res = await fetch(`${URL_()}/jobs/${job.workerId}/output`, { headers: { Authorization: `Bearer ${KEY()}` }, signal: AbortSignal.timeout(600_000) });
      if (!res.ok || !res.body) throw new Error(`output ${res.status}`);
      await fs.writeFile(file, new Uint8Array(await res.arrayBuffer()));
      const info = await probe(file);
      const size = (await fs.stat(file)).size;
      const up = await saveUpload({ filename: "video_effects.mp4", mimeType: "video/mp4", size, durationSec: info.durationSec }, file);
      Object.assign(job, { status: "ready", stage: "done", uploadId: up.id, durationSec: Math.round(info.durationSec * 10) / 10, width: info.width || undefined, height: info.height || undefined, sizeBytes: size, metrics: w.metrics });
      await saveJob(job);
      await worker(`/jobs/${job.workerId}`, { method: "DELETE" }).catch(() => {});
      return job;
    } catch (e) {
      job.attempts++;
      if (job.attempts >= 6) Object.assign(job, { status: "failed", error: "The finished video couldn’t be saved. Please try again." });
      await saveJob(job);
      console.warn(`[reel] ${job.id} copy failed:`, (e as Error).message);
      return job;
    } finally {
      await fs.rm(dir, { recursive: true, force: true }).catch(() => {});
    }
  })().finally(() => busy.delete(id));
  busy.set(id, p);
  return p;
}

export async function getOwnReel(user: User, id: string) {
  const j = await getJob(id);
  if (!j || j.userId !== user.id) throw new ReelError("Not found.", 404);
  return j;
}

export interface ReelView {
  id: string;
  status: ReelJob["status"];
  stage?: string;
  stageText: string;
  error?: string;
  skipped?: boolean;
  options: ReelOptions;
  /** Absent when the worker skipped or fell back. Zero means no safe cards fit. */
  motion19Count?: number;
  output?: { id: string; url: string; durationSec: number; sizeBytes?: number; width?: number; height?: number };
}

export function viewReel(j: ReelJob): ReelView {
  return {
    id: j.id,
    status: j.status,
    stage: j.stage,
    stageText: stageText(j.stage),
    error: j.error,
    skipped: j.skipped,
    options: j.options,
    motion19Count: j.options.motion19 && j.metrics?.look === "motion19" && Array.isArray(j.metrics.plan) ? j.metrics.plan.length : undefined,
    output: j.status === "ready" && j.uploadId ? { id: j.uploadId, url: `/api/video/files/${j.uploadId}`, durationSec: j.durationSec ?? 0, sizeBytes: j.sizeBytes, width: j.width, height: j.height } : undefined,
  };
}

/** The background tick: finish jobs nobody has open. */
export async function advanceAllReels() {
  if (!reelConfigured()) return;
  for (const u of await listUsers().catch(() => [])) {
    for (const id of (await readIndex(u.id)).slice(0, 20)) {
      const j = await getJob(id);
      if (j?.status === "working") await advanceReel(id).catch(() => null);
    }
  }
}
