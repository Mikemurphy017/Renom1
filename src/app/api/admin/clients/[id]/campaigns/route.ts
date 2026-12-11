import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth/admin";
import { AuthError, isAdmin, userById } from "@/lib/auth/server";
import { blankCampaign, cleanCampaign } from "@/lib/campaigns";
import { campaignProgress, listCampaigns, saveCampaign } from "@/lib/campaigns-server";

export const dynamic = "force-dynamic";

const fail = (e: unknown) => {
  if (e instanceof AuthError) return NextResponse.json({ ok: false, error: e.message }, { status: e.status });
  console.error("[admin] campaigns failed:", e);
  return NextResponse.json({ ok: false, error: "That didn’t work. Please try again." }, { status: 500 });
};

async function client(ctx: { params: Promise<{ id: string }> }) {
  const u = await userById((await ctx.params).id);
  if (isAdmin(u)) throw new AuthError("Campaigns are for client accounts.", 400);
  return u;
}

/** A client's campaigns, with how far each has got on their calendar. */
export async function GET(request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const u = await client(ctx);
    const campaigns = await listCampaigns(u.id);
    const progress = await Promise.all(campaigns.map((c) => campaignProgress(c)));
    return NextResponse.json({ ok: true, client: { id: u.id, name: u.name, email: u.email }, campaigns: campaigns.map((c, i) => ({ ...c, progress: progress[i] })) }, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    return fail(e);
  }
}

/** Starts a new campaign for the client (a draft: nothing reaches their calendar until it's published). */
export async function POST(request: Request, ctx: { params: Promise<{ id: string }> }) {
  const { admin, denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const u = await client(ctx);
    const body = await request.json().catch(() => ({}));
    const c = cleanCampaign({ ...(body as object), items: undefined }, blankCampaign(u.id, admin.email));
    return NextResponse.json({ ok: true, campaign: await saveCampaign(c) });
  } catch (e) {
    return fail(e);
  }
}
