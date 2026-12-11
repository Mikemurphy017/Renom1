import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth/admin";
import { AuthError, userById } from "@/lib/auth/server";
import { claudeConfigured } from "@/lib/ai/claude";
import { cleanCampaign } from "@/lib/campaigns";
import { campaignProgress, deleteCampaign, draftCampaign, getCampaign, publishCampaign, saveCampaign, unpublishCampaign } from "@/lib/campaigns-server";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

type Ctx = { params: Promise<{ id: string; cid: string }> };

const fail = (e: unknown) => {
  if (e instanceof AuthError) return NextResponse.json({ ok: false, error: e.message }, { status: e.status });
  console.error("[admin] campaign failed:", e);
  return NextResponse.json({ ok: false, error: e instanceof Error && e.message ? e.message : "That didn’t work. Please try again." }, { status: 500 });
};

async function load(ctx: Ctx) {
  const { id, cid } = await ctx.params;
  const u = await userById(id);
  return { client: u, campaign: await getCampaign(u.id, cid) };
}

export async function GET(request: Request, ctx: Ctx) {
  const { denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const { client, campaign } = await load(ctx);
    return NextResponse.json({ ok: true, client: { id: client.id, name: client.name, email: client.email }, campaign, progress: await campaignProgress(campaign), writer: claudeConfigured() }, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    return fail(e);
  }
}

/** Saves the campaign's settings and items. A published campaign stays as published until it's published again. */
export async function PUT(request: Request, ctx: Ctx) {
  const { denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const { campaign } = await load(ctx);
    const next = cleanCampaign(await request.json().catch(() => ({})), campaign);
    return NextResponse.json({ ok: true, campaign: await saveCampaign(next) });
  } catch (e) {
    return fail(e);
  }
}

/** draft: write the pieces with the writer. publish / unpublish: put them on, or take them off, the client's calendar. */
export async function POST(request: Request, ctx: Ctx) {
  const { admin, denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const { client, campaign } = await load(ctx);
    const { action } = (await request.json().catch(() => ({}))) as { action?: string };
    if (action === "draft") {
      if (!claudeConfigured()) throw new AuthError("Writing isn’t switched on (ANTHROPIC_API_KEY is not set).", 503);
      const items = await draftCampaign(campaign);
      return NextResponse.json({ ok: true, campaign: await saveCampaign({ ...campaign, items }) });
    }
    if (action === "publish") {
      const r = await publishCampaign(campaign);
      console.info(`[admin] ${admin.email} published campaign "${campaign.name}" to ${client.email}: ${r.added} added, ${r.removed} removed, ${r.kept} already started`);
      return NextResponse.json({ ok: true, ...r });
    }
    if (action === "unpublish") {
      const r = await unpublishCampaign(campaign);
      console.info(`[admin] ${admin.email} took campaign "${campaign.name}" off ${client.email}'s calendar: ${r.removed} removed`);
      return NextResponse.json({ ok: true, ...r });
    }
    return NextResponse.json({ ok: false, error: "Unknown action." }, { status: 400 });
  } catch (e) {
    return fail(e);
  }
}

/** Deletes the campaign, taking its not-yet-started pieces off the client's calendar first. */
export async function DELETE(request: Request, ctx: Ctx) {
  const { denied } = await requireAdmin(request);
  if (denied) return denied;
  try {
    const { client, campaign } = await load(ctx);
    if (campaign.status === "published") await unpublishCampaign(campaign).catch(() => {});
    await deleteCampaign(client.id, campaign.id);
    return NextResponse.json({ ok: true });
  } catch (e) {
    return fail(e);
  }
}
