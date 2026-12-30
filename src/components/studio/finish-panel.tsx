"use client";

import * as React from "react";
import { Check, LoaderCircle, RefreshCw, Sparkles, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { useStore } from "@/lib/store";
import { DEFAULT_REEL, finishTake, newReelOptions, useReelConfigured } from "@/lib/reel/client";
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
  ["planning", "Planning your edit"],
  ["rendering", "Adding captions, motion graphics and sound"],
  ["copying", "Saving the finished video"],
];

export const CAPTION_LOOKS: { id: ReelOptions["captionsStyle"]; label: string; hint: string }[] = [
  { id: "shadow", label: "Shadow", hint: "Plain white words with a soft shadow, key word on red" },
  { id: "clean", label: "Clean", hint: "White words, key words in gold italic" },
  { id: "bold", label: "Bold", hint: "One big word at a time" },
  { id: "pill", label: "Pill", hint: "Short phrases on a dark pill" },
  { id: "grey", label: "Subtle", hint: "Small grey subtitles" },
  { id: "none", label: "None", hint: "No captions" },
];

const GRADES: [string, string][] = [
  ["", "None"],
  ["warm", "Warm"],
  ["cool", "Cool"],
  ["pop", "Vivid"],
  ["moody", "Moody"],
  ["film", "Film"],
  ["bright", "Bright"],
  ["natural", "Natural"],
  ["bw", "Black & white"],
];

function sameOptions(a: ReelOptions, b: ReelOptions) {
  return !!a.motion19 === !!b.motion19 && a.captionsStyle === b.captionsStyle && a.trimPauses === b.trimPauses && [...a.effects].sort().join() === [...b.effects].sort().join();
}

export function FinishProgress({ video, stageText }: { video: Video; stageText: string }) {
  const { updateVideo, profile } = useStore();
  const reel = video.reel;
  const started = React.useRef(false);
  // A take with no finish yet (recorded before this, or the start was lost): start it now.
  React.useEffect(() => {
    if (started.current || reel || !video.take) return;
    started.current = true;
    void finishTake(video, video.take, updateVideo, newReelOptions(profile));
  }, [reel, video, updateVideo, profile]);
  const failed = reel?.status === "failed";
  const current = STEPS.findIndex(([id]) => id === reel?.stage);
  const steps = STEPS.filter(([id]) => (reel?.options.trimPauses === false ? id !== "trimming" : true) && (id !== "uploading" || reel?.stage === "uploading") && (id !== "planning" || reel?.options.edit !== "captions"));

  return (
    <div className="mx-auto max-w-[560px] py-10">
      <div className="rounded-2xl border border-border bg-card p-6 shadow-soft sm:p-8">
        <div className="flex items-center gap-3">
          <span className={cn("flex size-10 items-center justify-center rounded-full", failed ? "bg-destructive/10 text-destructive" : "bg-brass-soft text-primary")}>
            {failed ? <TriangleAlert className="size-5" /> : <Sparkles className="size-5" />}
          </span>
          <div>
            <h1 className="font-serif text-[26px] leading-tight">{failed ? "That didn’t finish" : "Finishing your video"}</h1>
            <p className="text-[13px] text-muted-foreground">{failed ? reel?.error : reel?.options.motion19 ? "Motion 19 is matching graphics to your words. You can leave this page while it works." : "The AI is editing it for you. This usually takes a few minutes. You can leave this page."}</p>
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

/**
 * The AI edits every video. Here the advisor can ask for a fresh take on it,
 * or (optionally) steer it: caption style, how much is added, pauses, colour.
 */
export function FinishOptions({ video }: { video: Video }) {
  const { updateVideo } = useStore();
  const current = video.reel?.options ?? DEFAULT_REEL;
  const [opts, setOpts] = React.useState<ReelOptions>({ ...DEFAULT_REEL, ...current, edit: current.edit ?? "ai" });
  const [adjust, setAdjust] = React.useState(false);
  const configured = useReelConfigured();
  const count = video.reel?.motion19Count;
  const changed = !sameOptions(opts, current) || (opts.edit ?? "ai") !== (current.edit ?? "ai");
  const sameMotionEdit = current.motion19 && count != null && !changed;
  const grade = opts.effects.find((e) => e.startsWith("grade:"))?.slice(6) ?? "";
  const setGrade = (g: string) => setOpts((o) => ({ ...o, effects: [...o.effects.filter((e) => !e.startsWith("grade:")), ...(g ? [`grade:${g}`] : [])] }));
  const remake = (o: ReelOptions) => video.take && void finishTake(video, video.take, updateVideo, o);

  return (
    <div className="rounded-2xl border border-border bg-card p-5 shadow-soft">
      <div className="flex items-center gap-1.5 text-[13px] font-semibold"><Sparkles className="size-4 text-primary" /> {current.motion19 ? "Motion 19" : "Video edit"}</div>
      {current.motion19 && video.reel?.status === "ready" && configured !== false && (
        <p className="mt-1 text-[12px] text-muted-foreground">
          {count == null ? "Motion 19 was unavailable for this edit." : count === 0 ? "No callouts fit the words and framing of this take." : `${count} graphic${count === 1 ? "" : "s"} timed to your words.`}
        </p>
      )}
      {configured === false && <p className="mt-2 rounded-lg bg-muted/60 p-2 text-[12px] text-muted-foreground">The AI editor isn’t switched on for this studio yet, so your take is used as it is.</p>}
      {video.reel?.status === "failed" && <p className="mt-2 text-[12px] text-destructive">{video.reel.error}</p>}

      <label className="mt-4 flex items-center justify-between gap-3 text-[13px]">
        <span>Motion 19 graphics</span>
        <Switch checked={!!opts.motion19 && opts.edit !== "captions"} disabled={!video.take || !configured || opts.edit === "captions"}
          onCheckedChange={(motion19) => setOpts((o) => ({ ...o, motion19, effects: motion19 ? o.effects.filter((e) => e.startsWith("grade:")) : o.effects }))} />
      </label>
      <p className="mt-1 text-[12px] text-muted-foreground">{opts.edit === "captions" ? "Choose a full or light edit to add graphics." : opts.motion19 ? "Match graphics to spoken questions, steps, topics and figures." : "Let the AI choose the style."}</p>

      <Button className="mt-4 w-full rounded-full" variant={changed ? "default" : "outline"} disabled={!video.take || configured === false || sameMotionEdit} onClick={() => remake(opts)}>
        <RefreshCw /> {changed || sameMotionEdit ? "Apply changes" : "Try another edit"}
      </Button>

      <button type="button" onClick={() => setAdjust((a) => !a)} className="mt-3 w-full cursor-pointer text-center text-[12px] text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">
        {adjust ? "Hide options" : "Adjust the edit"}
      </button>

      {adjust && (
        <div className="mt-3 space-y-4 border-t border-border pt-4">
          <div>
            <div className="text-[12px] font-medium">Editing level</div>
            <div className="mt-1.5 flex flex-wrap gap-1.5" role="radiogroup" aria-label="How much is added">
              {(
                [
                  ["ai", "Full edit"],
                  ["light", "A few touches"],
                  ["captions", "Captions only"],
                ] as const
              ).map(([v, l]) => (
                <button key={v} type="button" role="radio" aria-checked={(opts.edit ?? "ai") === v} onClick={() => setOpts((o) => ({ ...o, edit: v }))} className={cn("cursor-pointer rounded-full border px-3 py-1 text-[12px] transition", (opts.edit ?? "ai") === v ? "border-primary bg-brass-soft/60 font-medium" : "border-border text-muted-foreground hover:text-foreground")}>
                  {l}
                </button>
              ))}
            </div>
          </div>
          <div>
            <div className="text-[12px] font-medium">Captions</div>
            <div className="mt-1.5 flex flex-wrap gap-1.5" role="radiogroup" aria-label="Caption style">
              {[{ id: "auto" as const, label: "Automatic", hint: "Match captions to the edit" }, ...CAPTION_LOOKS].map((c) => (
                <button key={c.id} type="button" role="radio" aria-checked={opts.captionsStyle === c.id} title={c.hint} onClick={() => setOpts((o) => ({ ...o, captionsStyle: c.id }))} className={cn("cursor-pointer rounded-full border px-3 py-1 text-[12px] transition", opts.captionsStyle === c.id ? "border-primary bg-brass-soft/60 font-medium" : "border-border text-muted-foreground hover:text-foreground")}>
                  {c.label}
                </button>
              ))}
            </div>
          </div>
          <label className="flex cursor-pointer items-center justify-between gap-3 text-[13px]">
            <span>Cut the pauses</span>
            <Switch checked={opts.trimPauses} onCheckedChange={(v) => setOpts((o) => ({ ...o, trimPauses: v }))} />
          </label>
          <label className="flex items-center justify-between gap-3 text-[13px]">
            <span>Colour</span>
            <select value={grade} onChange={(e) => setGrade(e.target.value)} className="h-8 cursor-pointer rounded-full border border-border bg-card px-2.5 text-[12px]" aria-label="Colour grade">
              <option value="">{opts.motion19 ? "Original" : "AI picks"}</option>
              {GRADES.filter(([v]) => v).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        </div>
      )}
      {!video.take && <p className="mt-2 text-[11px] text-muted-foreground">The original take isn’t saved, so this one can’t be edited again.</p>}
    </div>
  );
}
