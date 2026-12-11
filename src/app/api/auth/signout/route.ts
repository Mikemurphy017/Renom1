import { NextResponse } from "next/server";
import { clearedCookie, clearedViewAsCookie, endSession, readCookie } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  await endSession(readCookie(request));
  const res = NextResponse.json({ ok: true });
  res.headers.append("Set-Cookie", clearedCookie());
  // Signing out also ends any client dashboard an admin had open.
  res.headers.append("Set-Cookie", clearedViewAsCookie());
  return res;
}
