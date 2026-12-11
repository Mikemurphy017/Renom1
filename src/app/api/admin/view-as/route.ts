import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth/admin";
import { clearedViewAsCookie, isAdmin, userById, viewAsCookie } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

/** Opens a client's dashboard for the signed-in admin: the app then loads and saves as that client. */
export async function POST(request: Request) {
  const { admin, denied } = await requireAdmin(request);
  if (denied) return denied;
  const b = (await request.json().catch(() => ({}))) as { userId?: unknown };
  const id = typeof b.userId === "string" ? b.userId : "";
  const client = id ? await userById(id).catch(() => null) : null;
  if (!client) return NextResponse.json({ ok: false, error: "Client not found." }, { status: 404 });
  if (isAdmin(client) || client.id === admin.id) return NextResponse.json({ ok: false, error: "Admin accounts can’t be viewed this way." }, { status: 400 });
  console.info(`[admin] ${admin.email} opened the dashboard of ${client.email} (${client.id})`);
  return NextResponse.json({ ok: true, client: { id: client.id, name: client.name, email: client.email } }, { headers: { "Set-Cookie": viewAsCookie(client.id, request) } });
}

/** Back to the admin's own account. */
export async function DELETE(request: Request) {
  const { admin, denied } = await requireAdmin(request);
  if (denied) return denied;
  console.info(`[admin] ${admin.email} left client view`);
  return NextResponse.json({ ok: true }, { headers: { "Set-Cookie": clearedViewAsCookie() } });
}
