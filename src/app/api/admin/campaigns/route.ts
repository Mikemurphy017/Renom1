import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth/admin";
import { isAdmin, listUsers, loadState } from "@/lib/auth/server";
import { endDate } from "@/lib/campaigns";
import { listCampaigns } from "@/lib/campaigns-server";

export const dynamic = "force-dynamic";

/** Every client with their campaigns, for the admin's Campaigns overview. */
export async function GET(request: Request) {
  const { denied } = await requireAdmin(request);
  if (denied) return denied;
  const users = (await listUsers()).filter((u) => !isAdmin(u));
  const clients = await Promise.all(
    users.map(async (u) => {
      const [campaigns, saved] = await Promise.all([listCampaigns(u.id).catch(() => []), loadState(u.id).catch(() => null)]);
      const st = (saved?.state ?? {}) as { onboarded?: boolean; profile?: { name?: string; firm?: string } };
      return {
        id: u.id,
        email: u.email,
        name: st.profile?.name || u.name,
        firm: st.profile?.firm || "",
        onboarded: !!st.onboarded,
        disabled: !!u.disabled,
        lastSignInAt: u.lastSignInAt ?? null,
        campaigns: campaigns.map((c) => ({ id: c.id, name: c.name, status: c.status, startDate: c.startDate, endDate: endDate(c), items: c.items.length, updatedAt: c.updatedAt })),
      };
    })
  );
  return NextResponse.json({ ok: true, clients }, { headers: { "Cache-Control": "no-store" } });
}
