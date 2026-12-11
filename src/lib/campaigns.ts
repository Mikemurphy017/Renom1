import type { Category, PlanItem, PostKind, VideoFormat } from "./types";
import { addDays, parseYmd, spreadDays, ymd } from "./plan";

/**
 * Content campaigns: a run of videos and posts the team plans for a client
 * around one theme (a season, a niche, a launch), drafted with the writer and
 * published onto the client's content calendar, where they work through it
 * like the rest of their plan. Admins only.
 */

export interface CampaignItem {
  id: string;
  /** Local date, YYYY-MM-DD. */
  date: string;
  kind: "video" | "post";
  title: string;
  subject?: string;
  angle?: string;
  category?: Category;
  outline?: string[];
  format?: VideoFormat;
  postKind?: PostKind;
  /** Why it will land with the client's audience (from the writer). */
  why?: string;
}

export type CampaignStatus = "draft" | "published";

export interface Campaign {
  id: string;
  clientId: string;
  name: string;
  /** What the campaign is about: the theme every piece serves. */
  theme: string;
  /** Anything else for the writer: audience, tone, what to avoid. */
  notes: string;
  /** First day, YYYY-MM-DD. */
  startDate: string;
  weeks: number;
  videosPerWeek: number;
  postsPerWeek: number;
  format: VideoFormat;
  postKind: PostKind;
  mode: "evergreen" | "timely";
  items: CampaignItem[];
  status: CampaignStatus;
  publishedAt?: string;
  createdAt: string;
  updatedAt: string;
  createdBy: string;
}

export const LIMITS = { weeks: 12, perWeek: 5, items: 120, title: 160, text: 2000 };

export const newId = (p: string) => `${p}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

const clampInt = (v: unknown, lo: number, hi: number, fallback: number) => (typeof v === "number" && Number.isFinite(v) ? Math.min(hi, Math.max(lo, Math.round(v))) : fallback);
const str = (v: unknown, max: number) => (typeof v === "string" ? v.trim().slice(0, max) : "");
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const CATEGORIES: Category[] = ["Tax Planning", "Retirement", "Equity Comp", "Estate Planning", "Market Commentary", "Charitable Giving", "Wealth Strategy"];

/** The next Monday (or today, if it is one). */
export function nextMonday(today = new Date()) {
  const d = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return ymd(addDays(d, (8 - d.getDay()) % 7));
}

export function endDate(c: Pick<Campaign, "startDate" | "weeks">) {
  return ymd(addDays(parseYmd(c.startDate), c.weeks * 7 - 1));
}

/** The days the campaign's pieces go out: videos and posts spread across each week from the start date. */
export function campaignSlots(c: Pick<Campaign, "startDate" | "weeks" | "videosPerWeek" | "postsPerWeek">): { date: string; kind: "video" | "post" }[] {
  const start = parseYmd(c.startDate);
  const out: { date: string; kind: "video" | "post" }[] = [];
  const videoDays = spreadDays(c.videosPerWeek);
  // Posts go on days without a video where the week has room (weekdays first).
  const postDays: number[] = [];
  for (const d of spreadDays(c.postsPerWeek)) {
    const free = [d, 1, 2, 3, 4, 5, 6, 0].find((x) => !videoDays.includes(x) && !postDays.includes(x));
    postDays.push(free ?? d);
  }
  for (let w = 0; w < c.weeks; w++) {
    const weekStart = addDays(start, w * 7);
    // The first time each weekday comes round on or after the week's start.
    const dayFor = (weekday: number) => addDays(weekStart, (weekday - weekStart.getDay() + 7) % 7);
    for (const d of videoDays) out.push({ date: ymd(dayFor(d)), kind: "video" });
    for (const d of postDays) out.push({ date: ymd(dayFor(d)), kind: "post" });
  }
  return out.sort((a, b) => a.date.localeCompare(b.date) || a.kind.localeCompare(b.kind)).slice(0, LIMITS.items);
}

/** A campaign item from the browser or the writer, checked and bounded. */
export function cleanItem(raw: unknown, c: Pick<Campaign, "format" | "postKind">): CampaignItem | null {
  const r = (raw ?? {}) as Partial<CampaignItem>;
  const title = str(r.title, LIMITS.title);
  const date = str(r.date, 10);
  if (!title || !DATE.test(date)) return null;
  const kind = r.kind === "post" ? "post" : "video";
  return {
    id: str(r.id, 40).replace(/[^\w-]/g, "") || newId("i"),
    date,
    kind,
    title,
    subject: str(r.subject, 80) || undefined,
    angle: str(r.angle, 80) || undefined,
    category: CATEGORIES.includes(r.category as Category) ? r.category : undefined,
    outline: Array.isArray(r.outline) ? r.outline.map((o) => str(o, 300)).filter(Boolean).slice(0, 8) : undefined,
    format: kind === "video" ? (r.format === "long" || r.format === "short" ? r.format : c.format) : undefined,
    postKind: kind === "post" ? (r.postKind === "text" || r.postKind === "image" ? r.postKind : c.postKind) : undefined,
    why: str(r.why, 400) || undefined,
  };
}

/** The editable settings of a campaign, checked and bounded. */
export function cleanCampaign(raw: unknown, base: Campaign): Campaign {
  const r = (raw ?? {}) as Partial<Campaign>;
  const next: Campaign = {
    ...base,
    name: str(r.name ?? base.name, 120) || base.name,
    theme: str(r.theme ?? base.theme, LIMITS.text),
    notes: str(r.notes ?? base.notes, LIMITS.text),
    startDate: DATE.test(str(r.startDate, 10)) ? str(r.startDate, 10) : base.startDate,
    weeks: clampInt(r.weeks, 1, LIMITS.weeks, base.weeks),
    videosPerWeek: clampInt(r.videosPerWeek, 0, LIMITS.perWeek, base.videosPerWeek),
    postsPerWeek: clampInt(r.postsPerWeek, 0, LIMITS.perWeek, base.postsPerWeek),
    format: r.format === "long" || r.format === "short" ? r.format : base.format,
    postKind: r.postKind === "text" || r.postKind === "image" ? r.postKind : base.postKind,
    mode: r.mode === "timely" || r.mode === "evergreen" ? r.mode : base.mode,
  };
  if (Array.isArray(r.items)) next.items = r.items.map((i) => cleanItem(i, next)).filter((i): i is CampaignItem => !!i).slice(0, LIMITS.items).sort((a, b) => a.date.localeCompare(b.date));
  return next;
}

export function blankCampaign(clientId: string, createdBy: string, today = new Date()): Campaign {
  const t = today.toISOString();
  return { id: newId("c"), clientId, name: "New campaign", theme: "", notes: "", startDate: nextMonday(today), weeks: 4, videosPerWeek: 2, postsPerWeek: 2, format: "short", postKind: "image", mode: "evergreen", items: [], status: "draft", createdAt: t, updatedAt: t, createdBy };
}

/** The plan-item id a campaign item gets on the client's calendar (stable, so republishing updates it in place). */
export const planIdFor = (campaignId: string, itemId: string) => `${campaignId}-${itemId}`.slice(0, 80);

/** A plan item the client has started (a video or post made from it, or being got ready). Publishing never touches these. */
export const started = (p: PlanItem) => !!(p.videoId || p.postId || p.aiJobId || p.prep);

/**
 * Puts the campaign on a plan: replaces its earlier, not-yet-started items,
 * keeps the ones the client has started, and records what was taken off so an
 * open tab with an older plan doesn't bring it back (see mergePlan).
 */
export function publishToPlan(plan: PlanItem[], c: Campaign, rev: number, now = new Date().toISOString()) {
  const mine = (p: PlanItem) => p.campaignId === c.id;
  const keep = plan.filter((p) => !mine(p) || started(p));
  const keptIds = new Set(keep.map((p) => p.id));
  const add: PlanItem[] = c.items
    .filter((i) => !keptIds.has(planIdFor(c.id, i.id)))
    .map((i) => ({ id: planIdFor(c.id, i.id), date: i.date, kind: i.kind, title: i.title, subject: i.subject, angle: i.angle, category: i.category, outline: i.outline, format: i.format, postKind: i.postKind, campaignId: c.id, campaignName: c.name, rev, createdAt: now }));
  const removed = plan.filter((p) => mine(p) && !started(p) && !add.some((a) => a.id === p.id)).map((p) => p.id);
  return { plan: [...keep, ...add], added: add.length, removed, kept: plan.filter((p) => mine(p) && started(p)).length };
}

/** Takes the campaign's not-yet-started items off a plan. */
export function unpublishFromPlan(plan: PlanItem[], campaignId: string) {
  const removed = plan.filter((p) => p.campaignId === campaignId && !started(p)).map((p) => p.id);
  return { plan: plan.filter((p) => !removed.includes(p.id)), removed };
}

/**
 * A save from a browser that loaded the plan before the team last published
 * to it (its planRev is older): keep what was published since, and don't bring
 * back what the team took off. Everything else is the browser's.
 */
export function mergePlan(
  incoming: { plan?: PlanItem[]; planRev?: number },
  saved: { plan?: PlanItem[]; planRev?: number; planRemoved?: Record<string, number> }
): { plan: PlanItem[]; planRev: number; planRemoved: Record<string, number> } | null {
  const savedRev = saved.planRev ?? 0;
  const inRev = incoming.planRev ?? 0;
  if (inRev >= savedRev) return null;
  const removed = saved.planRemoved ?? {};
  const newer = new Map((saved.plan ?? []).filter((p) => (p.rev ?? 0) > inRev).map((p) => [p.id, p]));
  // The browser's copy wins, except where the team republished an item the client hasn't started.
  const mine = (incoming.plan ?? [])
    .filter((p) => !((removed[p.id] ?? 0) > inRev))
    .map((p) => (newer.has(p.id) && !started(p) ? newer.get(p.id)! : p));
  const have = new Set(mine.map((p) => p.id));
  const since = [...newer.values()].filter((p) => !have.has(p.id));
  return { plan: [...mine, ...since], planRev: savedRev, planRemoved: removed };
}
