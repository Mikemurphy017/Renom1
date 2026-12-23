"use client";

import { useState } from "react";
import Link from "next/link";
import { Copy, RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useStore } from "@/lib/store";
import { formats, defaultMix, wordCount, reviewNote, type Format } from "@/lib/posts/strategy";
import type { Brief } from "@/lib/ai/strategic";
import type { PostPlatform } from "@/lib/types";
import { cn } from "@/lib/utils";

const keys = Object.keys(formats) as Format[];
const fields = {
  audience: "Target audience",
  topic: "Financial topic",
  angle: "Writing angle",
  tone: "Tone",
  cta: "Call to action",
};
type Draft = { text: string; review: string; id?: string };
type Settings = Omit<Brief, "count" | "avoid">;

export function StrategicPosts() {
  const { profile, updateProfile, addPost, posts } = useStore();
  const mix = profile.weeklyPostMix ?? defaultMix;
  const [settings, setSettings] = useState<Settings>({
    format: "tweet",
    audience: "",
    topic: "",
    angle: "",
    tone: "",
    cta: "",
  });
  const [batch, setBatch] = useState<Settings>(settings);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const format = formats[batch.format];

  async function write(index = -1) {
    const fresh = index === -1;
    const brief = fresh ? settings : batch;
    setBusy(index);
    try {
      const response = await fetch("/api/posts/strategy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...brief, count: fresh ? 5 : 1, avoid: drafts.map((d) => d.text.slice(0, 3000)) }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      if (fresh) {
        setBatch(brief);
        setDrafts(result.posts);
      } else setDrafts((rows) => rows.map((d, i) => (i === index ? result.posts[0] : d)));
    } catch (e) {
      toast.error("Couldn’t write posts", { description: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  function save(d: Draft, index: number) {
    const platforms: PostPlatform[] = ["linkedin", "facebook"];
    const post = addPost({
      kind: "text",
      topic: batch.topic || d.text.split("\n")[0].slice(0, 100),
      platforms,
      copy: platforms.map((platform) => ({
        platform,
        text: d.text.trim(),
        hashtags: [],
        strategy: batch.format,
        review: d.review,
      })),
    });
    setDrafts((rows) => rows.map((row, i) => (i === index ? { ...row, id: post.id } : row)));
    toast.success("Draft saved");
  }

  return (
    <section className="mt-6 space-y-5 rounded-2xl border border-border bg-card p-5 shadow-soft sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-serif text-2xl">Write with a goal</h2>
        <span className="text-sm text-muted-foreground">Attention → Authority → Conversion</span>
      </div>
      <fieldset disabled={busy !== null} className="space-y-4">
        <legend className="sr-only">Post format</legend>
        <div className="grid gap-3 md:grid-cols-3">
          {keys.map((key) => {
            const f = formats[key];
            return (
              <button
                key={key}
                type="button"
                aria-pressed={settings.format === key}
                onClick={() => setSettings({ ...settings, format: key })}
                className={cn(
                  "flex cursor-pointer flex-col gap-2 rounded-xl border p-4 text-left transition-colors",
                  settings.format === key
                    ? "border-primary bg-primary/5 ring-1 ring-primary"
                    : "border-border hover:border-primary/60",
                )}
              >
                <strong>{f.title}</strong>
                <span className="text-xs font-medium">
                  {f.min}–{f.max} words · {f.goal}
                </span>
                <span className="text-sm text-muted-foreground">{f.description}</span>
              </button>
            );
          })}
        </div>
        <details className="text-sm">
          <summary className="cursor-pointer">Weekly targets · {keys.map((k) => mix[k]).join(" / ")}</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            {keys.map((k) => (
              <label key={k}>
                {formats[k].title}
                <Input
                  type="number"
                  min={0}
                  max={99}
                  value={mix[k]}
                  onChange={(e) =>
                    updateProfile({
                      weeklyPostMix: { ...mix, [k]: Math.min(99, Math.max(0, Math.floor(Number(e.target.value)))) },
                    })
                  }
                />
              </label>
            ))}
          </div>
          <p className="mt-2 text-muted-foreground">Targets guide your planning. You choose what to schedule.</p>
        </details>
        <div className="grid gap-3 sm:grid-cols-2">
          {(Object.keys(fields) as (keyof typeof fields)[]).map((k) =>
            k === "cta" && settings.format !== "conversion" ? null : (
              <label key={k} className="space-y-1 text-sm">
                {fields[k]}
                <Input
                  maxLength={500}
                  value={settings[k]}
                  placeholder={
                    (k === "audience" && profile.idealClient) || (k === "topic" && profile.opinions[0]) || "Optional"
                  }
                  onChange={(e) => setSettings({ ...settings, [k]: e.target.value })}
                />
              </label>
            ),
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">Leave fields blank to use your advisor profile.</p>
          <Button className="rounded-full" onClick={() => write()}>
            <Sparkles />
            {busy === -1 ? "Writing and checking…" : drafts.length ? "Replace with 5 new posts" : "Generate 5 posts"}
          </Button>
        </div>
      </fieldset>
      {drafts.length > 0 && (
        <>
          <h3 className="font-serif text-xl">{format.title}</h3>
          <p className="text-sm text-muted-foreground">
            Save drafts before leaving or replacing this set. AI drafts need firm review. Copy includes only the text.
            Use the composer for disclosures and scheduling.
          </p>
          {drafts.map((d, i) => {
            const n = wordCount(d.text);
            const saved = d.id && posts.some((p) => p.id === d.id);
            return (
              <article key={i} className="space-y-3 border-t border-border pt-4">
                <Textarea
                  aria-label={"Post " + (i + 1)}
                  rows={batch.format === "tweet" ? 4 : 10}
                  maxLength={3000}
                  disabled={busy !== null}
                  value={d.text}
                  onChange={(e) =>
                    setDrafts(
                      drafts.map((item, j) =>
                        i === j ? { text: e.target.value, review: reviewNote(e.target.value) } : item,
                      ),
                    )
                  }
                />
                {d.review && <p className="text-sm font-medium">Review needed · {d.review}</p>}
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={cn(
                      "mr-auto text-sm",
                      n < format.min || n > format.max ? "text-destructive" : "text-muted-foreground",
                    )}
                  >
                    {n} words · Target {format.min}–{format.max}
                  </span>
                  <Button variant="outline" disabled={busy !== null} onClick={() => write(i)}>
                    <RefreshCw />
                    {busy === i ? "Rewriting…" : "Regenerate"}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() =>
                      navigator.clipboard.writeText(d.text).then(
                        () => toast.success("Copied"),
                        () => toast.error("Select the text to copy manually."),
                      )
                    }
                  >
                    <Copy /> Copy
                  </Button>
                  {saved ? (
                    <Button asChild>
                      <Link href={"/posts/" + d.id}>Review & schedule</Link>
                    </Button>
                  ) : (
                    <Button disabled={!n || busy !== null} onClick={() => save(d, i)}>
                      Save draft
                    </Button>
                  )}
                </div>
              </article>
            );
          })}
        </>
      )}
    </section>
  );
}
