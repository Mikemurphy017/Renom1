/** Server only: imports the writer and the store. */
import { writeWithClaude } from "@/lib/ai/claude";
import { AuthError, loadState, saveState } from "@/lib/auth/server";
import { EMPTY_PROFILE, voiceProfileOf } from "@/lib/profile";
import { getJSON, putJSON } from "@/lib/storage/objects";
import type { AdvisorProfile, PlanItem, Video } from "@/lib/types";
import { campaignSlots, cleanItem, newId, publishToPlan, unpublishFromPlan, type Campaign, type CampaignItem } from "./campaigns";

/** Server side of content campaigns: where they're kept, drafting with the writer, and publishing to the client's plan. */

const key = (clientId: string) => `campaigns/${clientId.replace(/[^\w-]/g, "")}.json`;
type File = { campaigns: Campaign[] };

export async function listCampaigns(clientId: string): Promise<Campaign[]> {
  return ((await getJSON<File>(key(clientId))) ?? { campaigns: [] }).campaigns;
}

export async function getCampaign(clientId: string, id: string): Promise<Campaign> {
  const c = (await listCampaigns(clientId)).find((x) => x.id === id);
  if (!c) throw new AuthError("Campaign not found.", 404);
  return c;
}

export async function saveCampaign(c: Campaign): Promise<Campaign> {
  const all = await listCampaigns(c.clientId);
  const next = { ...c, updatedAt: new Date().toISOString() };
  const i = all.findIndex((x) => x.id === c.id);
  await putJSON(key(c.clientId), { campaigns: i < 0 ? [next, ...all] : all.map((x) => (x.id === c.id ? next : x)) } satisfies File);
  return next;
}

export async function deleteCampaign(clientId: string, id: string) {
  const all = await listCampaigns(clientId);
  await putJSON(key(clientId), { campaigns: all.filter((x) => x.id !== id) } satisfies File);
}

type Studio = { profile?: AdvisorProfile; videos?: Video[]; plan?: PlanItem[]; planRev?: number; planRemoved?: Record<string, number> };

async function studio(clientId: string) {
  const saved = await loadState(clientId);
  const st = (saved?.state ?? null) as Studio | null;
  if (!st) throw new AuthError("This client’s workspace isn’t set up yet. Set it up first.", 409);
  return { saved: saved!, st };
}

/**
 * Drafts the campaign's videos and posts with the writer, in the client's
 * voice: one idea per slot, all serving the theme, none repeating what the
 * client already has. Replaces the campaign's items (nothing is published).
 */
export async function draftCampaign(c: Campaign): Promise<CampaignItem[]> {
  const { st } = await studio(c.clientId);
  const profile = { ...EMPTY_PROFILE, ...(st.profile ?? {}) };
  if (!profile.name) throw new AuthError("Fill in the client’s profile first, so the writer knows who it’s writing for.", 409);
  const slots = campaignSlots(c);
  if (!slots.length) throw new AuthError("Give the campaign at least one video or post a week.", 400);
  const existing = [
    ...(st.videos ?? []).slice(0, 120).map((v) => ({ title: v.title, subject: v.subject, angle: v.angle })),
    ...(st.plan ?? []).filter((p) => p.campaignId !== c.id).map((p) => ({ title: p.title, subject: p.subject, angle: p.angle })),
    ...(profile.ideaLog ?? []).slice(-150),
  ];
  const brief = [
    `This is a content campaign the advisor's team is planning: "${c.name}", ${slots.length} pieces over ${c.weeks} week${c.weeks === 1 ? "" : "s"} from ${c.startDate}.`,
    c.theme && `Every idea serves the campaign's theme: ${c.theme}`,
    c.notes && `The team's notes: ${c.notes}`,
    "Build it as a campaign: open with the problem, move through the angles, and close the run with ideas that invite a conversation. Some ideas become text or image posts, so each must also work as a short written post.",
  ]
    .filter(Boolean)
    .join("\n");
  const items: CampaignItem[] = [];
  for (let i = 0; i < slots.length; i += 16) {
    const take = slots.slice(i, i + 16);
    const out = await writeWithClaude({
      task: "ideas",
      profile: voiceProfileOf(profile),
      mode: c.mode,
      format: c.format,
      topic: c.theme || undefined,
      count: take.length,
      existing: [...existing, ...items.map((x) => ({ title: x.title, subject: x.subject, angle: x.angle }))],
      instruction: brief,
    });
    const ideas = "ideas" in out ? out.ideas : [];
    take.forEach((slot, j) => {
      const idea = ideas[j];
      if (!idea) return;
      const item = cleanItem({ id: newId("i"), date: slot.date, kind: slot.kind, title: idea.title.replace(/^[“"]|[”"]$/g, ""), subject: idea.subject, angle: idea.angle, category: idea.category, outline: idea.outline, why: idea.why }, c);
      if (item) items.push(item);
    });
  }
  return items;
}

/** Publishes (or republishes) the campaign onto the client's content calendar. */
export async function publishCampaign(c: Campaign) {
  if (!c.items.length) throw new AuthError("The campaign has nothing to publish yet.", 400);
  const { saved, st } = await studio(c.clientId);
  const rev = (st.planRev ?? 0) + 1;
  const res = publishToPlan(st.plan ?? [], c, rev);
  await saveState(c.clientId, { state: { ...st, plan: res.plan, planRev: rev, planRemoved: trimmed({ ...(st.planRemoved ?? {}), ...Object.fromEntries(res.removed.map((id) => [id, rev])) }) }, drafts: saved.drafts ?? null });
  const next = await saveCampaign({ ...c, status: "published", publishedAt: new Date().toISOString() });
  return { campaign: next, added: res.added, removed: res.removed.length, kept: res.kept };
}

/** Takes the campaign's not-yet-started pieces off the client's calendar. */
export async function unpublishCampaign(c: Campaign) {
  const { saved, st } = await studio(c.clientId);
  const rev = (st.planRev ?? 0) + 1;
  const res = unpublishFromPlan(st.plan ?? [], c.id);
  await saveState(c.clientId, { state: { ...st, plan: res.plan, planRev: rev, planRemoved: trimmed({ ...(st.planRemoved ?? {}), ...Object.fromEntries(res.removed.map((id) => [id, rev])) }) }, drafts: saved.drafts ?? null });
  const next = await saveCampaign({ ...c, status: "draft", publishedAt: undefined });
  return { campaign: next, removed: res.removed.length };
}

/** The campaign's pieces as they stand on the client's calendar: started or not. */
export async function campaignProgress(c: Campaign) {
  const saved = await loadState(c.clientId).catch(() => null);
  const plan = ((saved?.state ?? {}) as Studio).plan ?? [];
  const mine = plan.filter((p) => p.campaignId === c.id);
  return { onCalendar: mine.length, started: mine.filter((p) => p.videoId || p.postId).length };
}

/** Keeps the list of taken-off ids from growing without end. */
function trimmed(r: Record<string, number>) {
  const e = Object.entries(r).sort((a, b) => b[1] - a[1]).slice(0, 500);
  return Object.fromEntries(e);
}
