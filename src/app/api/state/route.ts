import { NextResponse } from "next/server";
import { planTier } from "@/lib/billing/tier";
import { currentUser, ensureIndexed, isAdmin, loadState, saveState } from "@/lib/auth/server";
import { billingState } from "@/lib/billing/server";
import { mergePlan } from "@/lib/campaigns";
import type { PlanItem } from "@/lib/types";

export const dynamic = "force-dynamic";

const MAX_BYTES = 5 * 1024 * 1024;

/** The signed-in advisor's studio: profile, videos, reviews and work in progress. */
export async function GET(request: Request) {
  const user = await currentUser(request);
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const [saved, billing] = await Promise.all([loadState(user.id), billingState(user).catch(() => null), ensureIndexed(user).catch(() => {})]);
  return NextResponse.json({ user: { ...user, admin: isAdmin(user), billing: billing && { required: billing.required, active: billing.active, trialing: billing.trialing, trialVideosUsed: billing.trialVideosUsed, trialVideos: billing.trialVideos, trialEnd: billing.trialEnd, tier: await planTier(user).catch(() => null) } }, state: saved?.state ?? null, drafts: saved?.drafts ?? null, updatedAt: saved?.updatedAt ?? null }, { headers: { "Cache-Control": "no-store" } });
}

export async function PUT(request: Request) {
  const user = await currentUser(request);
  if (!user) return NextResponse.json({ error: "Sign in first." }, { status: 401 });
  const text = await request.text();
  if (text.length > MAX_BYTES) return NextResponse.json({ error: "Too large" }, { status: 413 });
  let body: { state?: unknown; drafts?: unknown };
  try {
    body = JSON.parse(text);
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }
  if (!body.state || typeof body.state !== "object") return NextResponse.json({ error: "state is required" }, { status: 400 });
  // A tab that loaded the plan before the team last published a campaign to it keeps the campaign.
  type PlanState = { plan?: PlanItem[]; planRev?: number; planRemoved?: Record<string, number> };
  const incoming = body.state as PlanState;
  const saved = ((await loadState(user.id).catch(() => null))?.state ?? null) as PlanState | null;
  const merged = saved ? mergePlan(incoming, saved) : null;
  await saveState(user.id, { state: merged ? { ...incoming, ...merged } : body.state, drafts: body.drafts ?? null });
  return NextResponse.json({ ok: true, ...(merged ? { planChanged: true } : {}) });
}
