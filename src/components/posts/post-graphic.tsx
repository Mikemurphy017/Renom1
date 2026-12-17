"use client";

import * as React from "react";
import { Check, LoaderCircle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useStore } from "@/lib/store";
import { uploadImage } from "@/lib/media/upload";
import { GRAPHIC_LAYOUTS, canvasBlob, drawGraphic, graphicPalettes, kickerFor, loadImage, splitHeadline, taglineFor, type GraphicLayout, type GraphicPlace, type GraphicTheme } from "@/lib/posts/graphic";
import type { PostAspect, PostImage } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The headline graphic for a post, with a live preview: over a picture
 * (`base`), or as a card with no picture. "Use" saves it as the post's image.
 */
export function GraphicMaker({ base, aspect, headline, onHeadline, onAdd }: { base?: PostImage; aspect: PostAspect; headline: string; onHeadline: (h: string) => void; onAdd: (img: PostImage) => void }) {
  const { profile } = useStore();
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const palettes = React.useMemo(() => graphicPalettes(profile.brandColors), [profile.brandColors]);
  const [theme, setTheme] = React.useState<GraphicTheme>(palettes[0].id);
  const [kicker, setKicker] = React.useState(() => kickerFor(profile.idealClient, profile.niche));
  const [subline, setSubline] = React.useState("");
  const [place, setPlace] = React.useState<GraphicPlace>("top");
  // The photo stays the centrepiece by default; words over the photo is still there to pick.
  const [layout, setLayout] = React.useState<GraphicLayout>("cover");
  const [showName, setShowName] = React.useState(true);
  const [photo, setPhoto] = React.useState<HTMLImageElement | null>(null);
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    let alive = true;
    setPhoto(null);
    if (base) loadImage(base.url).then((img) => alive && setPhoto(img)).catch((e) => alive && toast.error((e as Error).message));
    return () => {
      alive = false;
    };
  }, [base]);

  // Two sentences in the headline: the second becomes the accent line unless one is typed.
  const split = splitHeadline(headline);
  const input = React.useMemo(
    () => ({
      headline: subline.trim() ? headline : split.headline,
      subline: subline.trim() || split.subline,
      kicker,
      name: showName ? profile.name : "",
      sub: showName ? [profile.credentials, profile.firm].filter(Boolean).join(" · ") : "",
      tagline: showName ? taglineFor(profile.niche) : "",
      photo: base ? photo : null,
      aspect,
      theme,
      place,
      layout,
      brand: profile.brandColors,
    }),
    [headline, subline, split.headline, split.subline, kicker, showName, profile.name, profile.credentials, profile.firm, profile.niche, profile.brandColors, base, photo, aspect, theme, place, layout]
  );
  const waiting = !!base && !photo;
  React.useEffect(() => {
    if (!canvas.current || waiting) return;
    void drawGraphic(canvas.current, input).catch(() => {});
  }, [input, waiting]);

  const save = async () => {
    if (!canvas.current) return;
    setSaving(true);
    try {
      await drawGraphic(canvas.current, input);
      const up = await uploadImage(await canvasBlob(canvas.current), "thumbnail", "post-graphic");
      onAdd({ id: up.id, url: up.url, source: "graphic", aspect: base ? base.aspect : aspect, baseId: base?.id, headline: headline.trim() });
      toast.success(base ? "Graphics added" : "Graphic added", { description: "It’s selected for this post." });
    } catch (e) {
      toast.error("Couldn’t save the graphic", { description: (e as Error).message });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="grid gap-5 sm:grid-cols-[minmax(0,260px)_minmax(0,1fr)]">
      <div className="relative self-start overflow-hidden rounded-xl border border-border bg-muted">
        <canvas ref={canvas} className={cn("block h-auto w-full", waiting && "opacity-0")} aria-label="Preview of the graphic" />
        {waiting && <div className="absolute inset-0 flex items-center justify-center"><LoaderCircle className="size-5 animate-spin text-muted-foreground" /></div>}
      </div>
      <div className="space-y-3">
        <div>
          <label className="mb-1 block text-[12px] font-medium" htmlFor="graphic-headline">Headline on the graphic</label>
          <Input id="graphic-headline" value={headline} onChange={(e) => onHeadline(e.target.value.slice(0, 140))} placeholder="e.g. A Roth conversion isn’t all or nothing" />
          <p className="mt-1 text-[12px] text-muted-foreground">Short reads best: six to ten words.</p>
        </div>
        <div>
          <label className="mb-1 block text-[12px] font-medium" htmlFor="graphic-sub">Accent line <span className="font-normal text-muted-foreground">(optional)</span></label>
          <Input id="graphic-sub" value={subline} onChange={(e) => setSubline(e.target.value.slice(0, 80))} placeholder={split.subline || "e.g. Here’s what to do instead."} />
        </div>
        <div>
          <label className="mb-1 block text-[12px] font-medium" htmlFor="graphic-kicker">Small line on top <span className="font-normal text-muted-foreground">(optional)</span></label>
          <Input id="graphic-kicker" value={kicker} onChange={(e) => setKicker(e.target.value.slice(0, 40))} placeholder="e.g. For business owners" />
        </div>
        <div>
          <div className="mb-1 text-[12px] font-medium">Colours</div>
          <div className="flex flex-wrap gap-1.5">
            {palettes.map((p) => (
              <button key={p.id} type="button" onClick={() => setTheme(p.id)} aria-pressed={theme === p.id} title={p.label} className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border py-1 pr-2.5 pl-1 text-[12px] transition", theme === p.id ? "border-primary" : "border-border hover:border-primary/50")}>
                <span className="size-5 rounded-full" style={{ background: p.bg[0], boxShadow: `inset 0 0 0 4px ${p.bg[0]}, inset 0 0 0 20px ${p.colors[0]}` }} />
                {p.label}
              </button>
            ))}
          </div>
        </div>
        {base && (
          <div>
            <div className="mb-1 text-[12px] font-medium">Layout</div>
            <div className="flex flex-wrap gap-1.5">
              {GRAPHIC_LAYOUTS.map((l) => (
                <button key={l.id} type="button" onClick={() => setLayout(l.id)} aria-pressed={layout === l.id} className={cn("cursor-pointer rounded-full border px-3 py-1 text-[12px] transition", layout === l.id ? "border-primary" : "border-border hover:border-primary/50")}>
                  {l.label}
                </button>
              ))}
            </div>
            {aspect === "16:9" && layout !== "overlay" && <p className="mt-1 text-[12px] text-muted-foreground">On a wide picture the words sit beside the photo.</p>}
          </div>
        )}
        {base && layout === "overlay" && (
          <div>
            <div className="mb-1 text-[12px] font-medium">Where the words sit</div>
            <ToggleGroup type="single" value={place} onValueChange={(v) => v && setPlace(v as GraphicPlace)}>
              <ToggleGroupItem value="top" className="text-[12px]">Top</ToggleGroupItem>
              <ToggleGroupItem value="bottom" className="text-[12px]">Bottom</ToggleGroupItem>
            </ToggleGroup>
          </div>
        )}
        <label className="flex cursor-pointer items-center justify-between gap-3 text-[13px]">
          <span>Show your name, firm and niche</span>
          <Switch checked={showName} onCheckedChange={setShowName} />
        </label>
        <Button className="rounded-full" onClick={save} disabled={saving || waiting || !headline.trim()}>
          {saving ? <LoaderCircle className="animate-spin" /> : <Check />} {base ? "Use this picture with graphics" : "Use this graphic"}
        </Button>
      </div>
    </div>
  );
}
