"use client";

import { UploadFinishedButton } from "@/components/layout/upload-finished";
import { GettingStarted } from "@/components/guide/guide";
import * as React from "react";
import Link from "next/link";
import { CalendarDays, ChevronRight, Share2, Video as VideoIcon } from "lucide-react";
import { PageContainer } from "@/components/shared/page";
import { VideoThumb } from "@/components/shared/video-thumb";
import { useShell } from "@/components/layout/shell-context";
import { useStore } from "@/lib/store";
import { stageIndex } from "@/lib/stages";
import { inPipeline } from "@/lib/selectors";
import { PLATFORMS } from "@/lib/mock/platforms";
import type { Video } from "@/lib/types";
import { cn, relativeTime } from "@/lib/utils";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

/** Local YYYY-MM-DD, the calendar's date key. */
const dayKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const platformNames = (ids: string[]) => ids.map((id) => PLATFORMS.find((p) => p.id === id)?.short ?? id).filter((v, i, a) => a.indexOf(v) === i).join(", ");

type Mark = "scheduled" | "review" | "planned";
type Upcoming = { id: string; at: Date; timed: boolean; title: string; where: string; mark: Mark; href: string };

const MARK_BAR: Record<Mark, string> = { scheduled: "bg-[#13213f] dark:bg-[#c9d3e2]", review: "bg-[#D8BF94]", planned: "bg-[#E3DED4] dark:bg-white/15" };
const MARK_PILL: Record<Mark, { label: string; cls: string }> = {
  scheduled: { label: "Scheduled", cls: "bg-[#13213f] text-white dark:bg-[#c9d3e2] dark:text-[#0b1f3a]" },
  review: { label: "In review", cls: "bg-brass-soft text-[#7a5b2e] dark:text-primary" },
  planned: { label: "Planned", cls: "border border-border text-muted-foreground" },
};

/** Where a video in progress is, in words, with the pill beside it. */
function videoState(v: Video, withReviewer: boolean): { sub: string; pill: string; cls: string } {
  const when = relativeTime(v.lastEdited);
  if (withReviewer) return { sub: `Sent for approval ${when}`, pill: "In review", cls: "bg-brass-soft text-[#7a5b2e] dark:text-primary" };
  if (v.reel?.status === "working") return { sub: `Recorded · editing`, pill: "Rendering", cls: "bg-brass-soft text-[#7a5b2e] dark:text-primary" };
  if (v.output && (v.stage === "review" || v.stage === "edit" || v.stage === "post")) return { sub: `Finished ${when}`, pill: "Ready", cls: "bg-success-soft text-success" };
  if (v.stage === "record") return { sub: "Script ready · not recorded yet", pill: "Draft", cls: "bg-muted text-foreground/80" };
  if (v.stage === "review" || v.stage === "edit") return { sub: `Recorded ${when}`, pill: "Editing", cls: "bg-brass-soft text-[#7a5b2e] dark:text-primary" };
  return { sub: `Writing the script · ${when}`, pill: "Draft", cls: "bg-muted text-foreground/80" };
}

const Chip = ({ children }: { children: React.ReactNode }) => <span className="rounded-full bg-[#F1EDE5] px-3 py-1 text-[13px] text-foreground/80 dark:bg-white/[0.06]">{children}</span>;

function ActionCard({ art, icon: Icon, eyebrow, title, body, chips, action }: { art: React.ReactNode; icon: React.ElementType; eyebrow: string; title: string; body: string; chips: React.ReactNode; action: React.ReactNode }) {
  return (
    <section className="flex flex-col rounded-[22px] border border-border bg-card p-3 shadow-soft">
      <div className="h-[184px] overflow-hidden rounded-2xl">{art}</div>
      <div className="flex flex-1 flex-col px-3 pt-5 pb-3 sm:px-4">
        <div className="eyebrow flex items-center gap-2"><Icon className="size-[18px]" strokeWidth={1.8} /> {eyebrow}</div>
        <h2 className="mt-3 font-serif text-[24px] leading-tight">{title}</h2>
        <p className="mt-2.5 text-[15px] leading-relaxed text-muted-foreground">{body}</p>
        <div className="mt-4 mb-6 flex flex-wrap gap-2">{chips}</div>
        <div className="mt-auto">{action}</div>
      </div>
    </section>
  );
}

const BTN = "flex h-[52px] w-full cursor-pointer items-center justify-center rounded-full text-[16px] font-semibold transition-colors";

export default function HomePage() {
  const { videos, posts, plan, reviews, profile } = useStore();
  const { openNewVideo } = useShell();

  // Monday to Sunday of this week.
  const now = new Date();
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7));
  const week = Array.from({ length: 7 }, (_, i) => new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i));
  const todayKey = dayKey(now);

  const inReview = new Set(reviews.filter((r) => r.status === "submitted").map((r) => r.videoId));
  const items: Upcoming[] = [
    ...videos.filter((v) => (v.status === "scheduled" || v.status === "published") && v.scheduledFor).map((v) => ({ id: `v${v.id}`, at: new Date(v.scheduledFor!), timed: true, title: v.title, where: platformNames(v.platforms), mark: "scheduled" as Mark, href: `/studio/${v.id}/post` })),
    ...(posts ?? []).filter((p) => (p.status === "scheduled" || p.status === "published") && (p.scheduledFor || p.publishedAt)).map((p) => ({ id: `p${p.id}`, at: new Date((p.scheduledFor || p.publishedAt)!), timed: true, title: p.topic || "Social post", where: platformNames(p.platforms), mark: "scheduled" as Mark, href: `/posts/${p.id}` })),
    // Calendar slots not posted yet: in review when their video is with the reviewer.
    ...plan
      .filter((i) => {
        const v = i.videoId ? videos.find((x) => x.id === i.videoId) : undefined;
        const p = i.postId ? posts?.find((x) => x.id === i.postId) : undefined;
        return !(v && (v.status === "scheduled" || v.status === "published")) && !(p && (p.status === "scheduled" || p.status === "published"));
      })
      .map((i) => {
        const [y, m, d] = i.date.split("-").map(Number);
        return { id: `c${i.id}`, at: new Date(y, m - 1, d), timed: false, title: i.title, where: i.kind === "video" ? "Video" : "Post", mark: (i.videoId && inReview.has(i.videoId) ? "review" : "planned") as Mark, href: `/plan` };
      }),
  ];
  const byDay = new Map<string, Mark[]>();
  for (const it of items) {
    const k = dayKey(it.at);
    byDay.set(k, [...(byDay.get(k) ?? []), it.mark]);
  }
  const thisWeek = week.flatMap((d) => byDay.get(dayKey(d)) ?? []);
  const scheduledCount = thisWeek.filter((m) => m === "scheduled").length;
  const reviewCount = thisWeek.filter((m) => m === "review").length;
  const upcoming = items.filter((i) => dayKey(i.at) >= todayKey && (!i.timed || i.at >= now || dayKey(i.at) === todayKey)).filter((i) => !(i.timed && i.at < now)).sort((a, b) => a.at.getTime() - b.at.getTime()).slice(0, 3);

  const inProgress = videos.filter(inPipeline).filter((v) => v.status === "in_progress").sort((a, b) => b.lastEdited.localeCompare(a.lastEdited) || stageIndex(b.stage) - stageIndex(a.stage)).slice(0, 3);
  const first = profile.name ? profile.name.split(" ")[0] : "";

  return (
    <PageContainer className="max-w-[1400px] pt-8 sm:pt-12 lg:px-10">
      <div className="eyebrow">{greeting()}{first ? `, ${first}` : ""}</div>
      <h1 className="mt-3 font-serif text-[32px] leading-[1.1] sm:text-[44px] lg:text-[52px]">What would you like to do today?</h1>
      <p className="mt-3 text-[16px] text-muted-foreground sm:text-[18px]">Pick one. Everything else lives in the menu.</p>

      <div className="mt-8 grid gap-5 md:grid-cols-2 xl:grid-cols-3 sm:mt-10">
        <ActionCard
          art={
            <div className="relative flex h-full items-center justify-center bg-gradient-to-br from-[#1d3157] to-[#0b1730]">
              <span className="absolute top-3 right-3 rounded-md bg-black/30 px-2 py-0.5 font-mono text-[13px] text-white/90">01:02</span>
              <span className="flex size-16 items-center justify-center rounded-full border-[3px] border-[#C49A5E]"><span className="size-6 rounded-full bg-[#C49A5E]" /></span>
              <span className="absolute bottom-3 left-3 rounded-md bg-black/35 px-3 py-1.5 text-[13px] font-medium text-white">Meet them before the first meeting</span>
            </div>
          }
          icon={VideoIcon}
          eyebrow="Video"
          title="Make a video"
          body="We write the script in your voice, you read it on the teleprompter, and we hand back a finished edit in under 10 minutes."
          chips={["1 Script", "2 Record", "3 Edit", "4 Share"].map((c) => <Chip key={c}>{c}</Chip>)}
          action={
            <>
              <button type="button" onClick={openNewVideo} className={cn(BTN, "bg-primary text-[#14213a] hover:bg-primary-hover")}>Start a new video</button>
              <div className="mt-2 flex justify-center">
                <UploadFinishedButton variant="ghost" className="h-8 rounded-full px-3 text-[13px] text-muted-foreground hover:text-foreground" label="Or upload one you’ve already made" />
              </div>
            </>
          }
        />
        <ActionCard
          art={
            <div className="flex h-full items-center justify-center bg-[#ECE7DD] dark:bg-white/[0.05]">
              <div className="w-[62%] rounded-xl bg-white p-3 shadow-soft dark:bg-[#13294a]">
                <div className="flex items-center gap-2.5">
                  <span className="size-7 rounded-full bg-[#13213f] dark:bg-[#c9d3e2]" />
                  <div className="flex-1 space-y-1.5"><div className="h-1.5 w-3/4 rounded-full bg-[#9AA6BD]" /><div className="h-1.5 w-1/2 rounded-full bg-[#D9D4CA]" /></div>
                </div>
                <div className="mt-2.5 h-1 rounded-full bg-[#E5E1D8] dark:bg-white/10" />
                <div className="relative mt-2.5 h-[86px] rounded-lg bg-gradient-to-br from-[#1d3157] to-[#0b1730]">
                  <span className="absolute bottom-2 left-2 rounded bg-black/40 px-1.5 py-0.5 text-[10px] font-medium text-white">Captions on</span>
                </div>
              </div>
            </div>
          }
          icon={Share2}
          eyebrow="Social post"
          title="Create a social post"
          body="Turn a finished video into a captioned post with cover and copy, then post now or schedule it. Disclosures are added for you."
          chips={["LinkedIn", "Instagram", "+2 more"].map((c) => <Chip key={c}>{c}</Chip>)}
          action={<Link href="/posts" className={cn(BTN, "bg-[#13213f] text-white hover:bg-[#1d3157] dark:bg-[#c9d3e2] dark:text-[#0b1f3a]")}>Create a post</Link>}
        />
        <ActionCard
          art={
            <div className="h-full rounded-2xl border border-border bg-[#FBFAF7] px-3 pt-5 dark:bg-white/[0.03]">
              <div className="grid grid-cols-7 gap-1.5 text-center">
                {week.map((d) => {
                  const k = dayKey(d);
                  const marks = (byDay.get(k) ?? []).slice(0, 3);
                  return (
                    <div key={k} className="flex flex-col items-center">
                      <div className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">{d.toLocaleDateString("en-US", { weekday: "short" })}</div>
                      <div className={cn("mt-2 flex size-8 items-center justify-center rounded-full text-[14px] font-semibold tnum", k === todayKey && "bg-[#13213f] text-white dark:bg-primary dark:text-[#0b1f3a]")}>{d.getDate()}</div>
                      <div className="mt-2.5 flex w-full flex-col gap-1.5">
                        {marks.map((m, i) => <span key={i} className={cn("h-[14px] w-full rounded", MARK_BAR[m])} />)}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          }
          icon={CalendarDays}
          eyebrow="Calendar"
          title="View content calendar"
          body="See what is scheduled, what is waiting on review, and which days are still open this week."
          chips={<><Chip>{scheduledCount} scheduled</Chip><Chip>{reviewCount} in review</Chip></>}
          action={<Link href="/plan" className={cn(BTN, "border border-border bg-card text-foreground hover:bg-muted")}>Open calendar</Link>}
        />
      </div>


      <div className="mt-12 grid gap-10 lg:grid-cols-2 lg:gap-8">
        <section>
          <div className="mb-4 flex items-baseline justify-between">
            <h2 className="font-serif text-[22px]">Pick up where you left off</h2>
            <Link href="/videos" className="text-[14px] font-medium text-[#94723f] hover:underline dark:text-primary">All videos</Link>
          </div>
          {inProgress.length ? (
            <ul className="divide-y divide-border overflow-hidden rounded-[20px] border border-border bg-card shadow-soft">
              {inProgress.map((v) => {
                const s = videoState(v, inReview.has(v.id));
                return (
                  <li key={v.id}>
                    <Link href={`/studio/${v.id}/${v.stage}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/50">
                      <div className="flex h-12 w-16 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-gradient-to-br from-[#1d3157] to-[#0b1730]">
                        {v.covers?.[v.format]?.url && <VideoThumb spec={v.thumbnail} image={v.covers[v.format]!.url} format="long" className="h-full w-full rounded-none" size="sm" />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="line-clamp-2 text-[15px] font-medium sm:truncate">{v.title}</div>
                        <div className="mt-0.5 text-[13px] text-muted-foreground">{s.sub}</div>
                        <span className={cn("mt-2 inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12px] font-semibold sm:hidden", s.cls)}><span className="size-1.5 rounded-full bg-current" />{s.pill}</span>
                      </div>
                      <span className={cn("hidden items-center gap-1.5 rounded-full px-3 py-1 text-[13px] font-semibold sm:inline-flex", s.cls)}><span className="size-1.5 rounded-full bg-current" />{s.pill}</span>
                      <ChevronRight className="size-4 shrink-0 text-muted-foreground sm:hidden" />
                    </Link>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="rounded-[20px] border border-dashed border-border bg-card/60 px-5 py-8 text-center text-[14px] text-muted-foreground">Nothing in progress. Start a new video and it shows up here.</div>
          )}
        </section>

        <section>
          <div className="mb-4 flex items-baseline justify-between">
            <h2 className="font-serif text-[22px]">Up next on your calendar</h2>
            <Link href="/plan" className="text-[14px] font-medium text-[#94723f] hover:underline dark:text-primary">Open calendar</Link>
          </div>
          {upcoming.length ? (
            <ul className="divide-y divide-border overflow-hidden rounded-[20px] border border-border bg-card shadow-soft">
              {upcoming.map((u) => {
                const pill = MARK_PILL[u.mark];
                return (
                  <li key={u.id}>
                    <Link href={u.href} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/50">
                      <div className="flex w-14 shrink-0 flex-col items-center rounded-xl bg-[#F4F1EA] py-1.5 dark:bg-white/[0.05]">
                        <span className="text-[11px] font-semibold tracking-wider text-[#94723f] uppercase dark:text-primary">{u.at.toLocaleDateString("en-US", { weekday: "short" })}</span>
                        <span className="text-[22px] leading-tight font-semibold tnum">{u.at.getDate()}</span>
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="line-clamp-2 text-[15px] font-medium sm:truncate">{u.title}</div>
                        <div className="mt-0.5 truncate text-[13px] text-muted-foreground">{[u.where, u.timed ? u.at.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : null].filter(Boolean).join(" · ")}</div>
                        <span className={cn("mt-2 inline-flex rounded-full px-2.5 py-0.5 text-[12px] font-semibold sm:hidden", pill.cls)}>{pill.label}</span>
                      </div>
                      <span className={cn("hidden rounded-full px-3 py-1 text-[13px] font-semibold sm:inline-flex", pill.cls)}>{pill.label}</span>
                      <ChevronRight className="size-4 shrink-0 text-muted-foreground sm:hidden" />
                    </Link>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="rounded-[20px] border border-dashed border-border bg-card/60 px-5 py-8 text-center text-[14px] text-muted-foreground">Nothing on the calendar yet. <Link href="/plan" className="font-medium text-foreground underline underline-offset-2">Plan your month</Link></div>
          )}
        </section>
      </div>

      <div className="mt-12"><GettingStarted /></div>
    </PageContainer>
  );
}

