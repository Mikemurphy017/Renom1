"use client";

import * as React from "react";
import { Play } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { useReelConfigured } from "@/lib/reel/client";
import { useStore } from "@/lib/store";

/** Only request the full example after a click. Closing the dialog stops playback. */
export function Motion19Preview() {
  const { profile, updateProfile } = useStore();
  const configured = useReelConfigured();
  const [failed, setFailed] = React.useState(false);

  return (
    <section aria-labelledby="motion19-title" className="mt-5 flex flex-col gap-4 rounded-[22px] border border-border bg-card p-3 shadow-soft sm:flex-row sm:items-center sm:gap-6 sm:pr-6">
      <Dialog onOpenChange={() => setFailed(false)}>
        <DialogTrigger asChild>
          <button type="button" aria-label="Play Motion 19 preview"
            className="group relative aspect-video w-full shrink-0 cursor-pointer overflow-hidden rounded-2xl bg-[#1C3229] bg-[url('/motion19-poster.webp')] bg-cover text-white focus-visible:ring-2 focus-visible:ring-ring sm:w-56 lg:w-64">
            <span className="absolute bottom-2 left-2 flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-medium transition-colors group-hover:bg-black/80">
              <Play className="size-3 fill-current" /> Preview · 0:40
            </span>
          </button>
        </DialogTrigger>
        <DialogContent className="max-h-[94dvh] overflow-y-auto rounded-2xl p-4 sm:max-w-4xl">
          <div>
            <DialogTitle>Motion 19</DialogTitle>
            <DialogDescription>Why LinkedIn messages get ignored</DialogDescription>
          </div>
          {failed ? <p role="alert">The video couldn’t load. Close the preview and try again.</p> : (
            <video className="aspect-video max-h-[72dvh] w-full rounded-xl bg-black" controls autoPlay playsInline
              aria-label="Motion 19 example" src="/motion19.mp4" poster="/motion19-poster.webp" onError={() => setFailed(true)}>
              <track kind="captions" srcLang="en" label="English" src="/motion19.vtt" />
            </video>
          )}
        </DialogContent>
      </Dialog>
      <div className="flex flex-1 flex-col gap-3 px-2 pb-2 sm:px-0 sm:pb-0 xl:flex-row xl:items-center xl:justify-between xl:gap-6">
        <div>
          <h2 id="motion19-title" className="font-serif text-[23px] leading-tight">Motion 19</h2>
          <p className="mt-1 max-w-lg text-[14px] text-muted-foreground">Turn spoken questions, steps and figures into timed graphics. You can change this for each video in Review.</p>
        </div>
        {configured === false ? <p className="text-[13px] text-muted-foreground">Video editing is off for this studio.</p> : (
          <label className="flex shrink-0 cursor-pointer items-center gap-3 text-[14px] font-medium">
            <Switch aria-label="Use Motion 19 for new videos" checked={!!profile.motion19} disabled={!configured} onCheckedChange={(motion19) => updateProfile({ motion19 })} />
            Use for new videos
          </label>
        )}
      </div>
    </section>
  );
}
