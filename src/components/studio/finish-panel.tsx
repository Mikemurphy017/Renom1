"use client";

import * as React from "react";
import { Check, LoaderCircle, RefreshCw, Sparkles, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { useStore } from "@/lib/store";
import { DEFAULT_REEL, finishTake } from "@/lib/reel/client";
import type { ReelOptions, Video } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The automatic finish, on Review: its progress while it runs, and the few
 * choices an advisor can change afterwards (caption style, pause trimming,
 * effects). Every effect is placed from the words: nothing to time by hand.
 */

const STEPS: [string, string][] = [
  ["uploading", "Saving your take"],
  ["downloading", "Getting your take"],
  ["trimming", "Cutting the pauses"],
  ["transcribing", "Listening for every word"],
  ["rendering", "Adding captions and effects"],
  ["copying", "Saving the finished video"],
];

export const CAPTION_LOOKS: { id: ReelOptions["captionsStyle"]; label: string; hint: string }[] = [
  { id: "clean", label: "Clean", hint: "White words, key words in gold italic" },
  { id: "bold", label: "Bold", hint: "One big word at a time" },
  { id: "pill", label: "Pill", hint: "Short phrases on a dark pill" },
  { id: "grey", label: "Subtle", hint: "Small grey subtitles" },
  { id: "none", label: "None", hint: "No captions" },
];

export const EFFECT_CHOICES: { id: string; label: string; hint: string }[] = [
  { id: "pop-word", label: "Big word", hint: "Your key word pops in behind you at the start" },
  { id: "lean-in", label: "Punch-in", hint: "A quick zoom on the words you stress" },
  { id: "slow-push", label: "Slow push-in", hint: "A slow cinematic push in the opening seconds" },
  { id: "spotlight", label: "Spotlight ending", hint: "The room dims around you for your last line" },
];

const GRADES: [string, string][] = [
  ["", "None"],
  ["warm", "Warm"],
  ["cool", "Cool"],
  ["pop", "Vivid"],
  ["moody", "Moody"],
  ["bw", "Black & white"],
];

function sameOptions(a: ReelOptions, b: ReelOptions) {
  return a.captionsStyle === b.captionsStyle && a.trimPauses === b.trimPauses && [...a.effects].sort().join() === [...b.effects].sort().join();
}

export function FinishProgress({ video, stageText }: { video: Video; stageText: string }) {
  const { updateVideo } = useStore();
  const reel = video.reel;
  const started = React.useRef(false);
  // A take with no finish yet (recorded before this, or the start was lost): start it now.
  React.useEffect(() => {
    if (started.current || reel || !video.take) return;
    started.current = true;
    void finishTake(video, video.take, updateVideo, DEFAULT_REEL);
  }, [reel, video, updateVideo]);
  const failed = reel?.status === "failed";
  const current = STEPS.findIndex(([id]) => id === reel?.stage);
  const steps = STEPS.filter(([id]) => (reel?.options.trimPauses === false ? id !== "trimming" : true) && (id !== "uploading" || reel?.stage === "uploading"));

  return (
    <div className="mx-auto max-w-[560px] py-10">
      <div className="rounded-2xl border border-border bg-card p-6 shadow-soft sm:p-8">
        <div className="flex items-center gap-3">
          <span className={cn("flex size-10 items-center justify-center rounded-full", failed ? "bg-destructive/10 text-destructive" : "bg-brass-soft text-primary")}>
            {failed ? <TriangleAlert className="size-5" /> : <Sparkles className="size-5" />}
          </span>
          <div>
            <h1 className="font-serif text-[26px] leading-tight">{failed ? "That didn’t finish" : "Finishing your video"}</h1>
            <p className="text-[13px] text-muted-foreground">{failed ? reel?.error : "Pauses cut, captions added, done for you. Usually a few minutes; you can leave this page."}</p>
          </div>
        </div>
        {!failed && (
          <ol className="mt-6 space-y-2.5">
            {steps.map(([id, label]) => {
              const i = STEPS.findIndex(([x]) => x === id);
              const done = current > i;
              const now = reel?.stage === id || (current < 0 && i === 1);
              return (
                <li key={id} className={cn("flex items-center gap-2.5 text-[14px]", done ? "text-foreground" : now ? "font-medium text-foreground" : "text-muted-foreground")}>
                  <span className={cn("flex size-5 items-center justify-center rounded-full border", done ? "border-success bg-success text-white" : now ? "border-primary" : "border-border")}>
                    {done ? <Check className="size-3" /> : now ? <LoaderCircle className="size-3 animate-spin text-primary" /> : null}
                  </span>
                  {now && stageText && stageText !== label ? stageText : label}
                </li>
              );
            })}
          </ol>
        )}
        {failed && video.take && (
          <Button className="mt-5 rounded-full" onClick={() => void finishTake(video, video.take!, updateVideo, reel?.options ?? DEFAULT_REEL)}>
            <RefreshCw /> Try again
          </Button>
        )}
      </div>
    </div>
  );
}

/** The finish's choices, under the video on Review. Changing them makes the video again from the same take. */
export function FinishOptions({ video }: { video: Video }) {
  const { updateVideo } = useStore();
  const current = video.reel?.options ?? DEFAULT_REEL;
  const [opts, setOpts] = React.useState<ReelOptions>(current);
  const [configured, setConfigured] = React.useState<boolean | null>(null);
  React.useEffect(() => {
    fetch("/api/reel", { cache: "no-store" }).then((r) => r.json()).then((j) => setConfigured(!!j?.configured)).catch(() => setConfigured(null));
  }, []);
  const changed = !sameOptions(opts, current);
  const grade = opts.effects.find((e) => e.startsWith("grade:"))?.slice(6) ?? "";
  const toggle = (id: string) => setOpts((o) => ({ ...o, effects: o.effects.includes(id) ? o.effects.filter((e) => e !== id) : [...o.effects, id] }));
  const setGrade = (g: string) => setOpts((o) => ({ ...o, effects: [...o.effects.filter((e) => !e.startsWith("grade:")), ...(g ? [`grade:${g}`] : [])] }));

  return (
    <div className="rounded-2xl border border-border bg-card p-5 shadow-soft">
      <div className="eyebrow">The finish</div>
      {configured === false && <p className="mt-2 rounded-lg bg-muted/60 p-2 text-[12px] text-muted-foreground">Automatic captions and pause cutting aren’t switched on for this studio yet, so your take is used as it is.</p>}
      {video.reel?.status === "failed" && <p className="mt-2 text-[12px] text-destructive">{video.reel.error}</p>}

      <div className="mt-3 text-[12px] font-medium">Captions</div>
      <div className="mt-1.5 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Caption style">
        {CAPTION_LOOKS.map((c) => (
          <button key={c.id} type="button" role="radio" aria-checked={opts.captionsStyle === c.id} title={c.hint} onClick={() => setOpts((o) => ({ ...o, captionsStyle: c.id }))} className={cn("cursor-pointer rounded-full border px-3 py-1 text-[12px] transition", opts.captionsStyle === c.id ? "border-primary bg-brass-soft/60 font-medium" : "border-border text-muted-foreground hover:text-foreground")}>
            {c.label}
          </button>
        ))}
      </div>

      <label className="mt-4 flex cursor-pointer items-center justify-between gap-3 text-[13px]">
        <span>Cut the pauses</span>
        <Switch checked={opts.trimPauses} onCheckedChange={(v) => setOpts((o) => ({ ...o, trimPauses: v }))} />
      </label>

      <div className="mt-4 text-[12px] font-medium">Effects <span className="font-normal text-muted-foreground">(placed for you)</span></div>
      <div className="mt-1.5 space-y-1.5">
        {EFFECT_CHOICES.map((e) => (
          <label key={e.id} className="flex cursor-pointer items-start justify-between gap-3 text-[13px]">
            <span className="min-w-0">
              <span className="block">{e.label}</span>
              <span className="block text-[11px] text-muted-foreground">{e.hint}</span>
            </span>
            <Switch checked={opts.effects.includes(e.id)} onCheckedChange={() => toggle(e.id)} />
          </label>
        ))}
      </div>

      <label className="mt-4 flex items-center justify-between gap-3 text-[13px]">
        <span>Colour</span>
        <select value={grade} onChange={(e) => setGrade(e.target.value)} className="h-8 cursor-pointer rounded-full border border-border bg-card px-2.5 text-[12px]" aria-label="Colour grade">
          {GRADES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>

      <Button className="mt-5 w-full rounded-full" variant={changed ? "default" : "outline"} disabled={!changed || !video.take} onClick={() => video.take && void finishTake(video, video.take, updateVideo, opts)}>
        <RefreshCw /> Make it again with these
      </Button>
      {!video.take && <p className="mt-2 text-[11px] text-muted-foreground">The original take isn’t saved, so this one can’t be made again.</p>}
    </div>
  );
}
