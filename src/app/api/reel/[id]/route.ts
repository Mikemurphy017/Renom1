import { NextResponse } from "next/server";
import { currentUser } from "@/lib/auth/server";
import { ReelError, advanceReel, getOwnReel, viewReel } from "@/lib/reel/server";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

/** Where a finish job is (and moves it along). */
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const user = await currentUser(request);
  if (!user) return NextResponse.json({ ok: false, error: "Sign in first." }, { status: 401 });
  try {
    const own = await getOwnReel(user, (await params).id);
    const job = (await advanceReel(own.id)) ?? own;
    return NextResponse.json({ ok: true, job: viewReel(job) }, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    if (e instanceof ReelError) return NextResponse.json({ ok: false, error: e.message }, { status: e.status });
    console.error("[reel] check failed:", e);
    return NextResponse.json({ ok: false, error: "Couldn’t check on the video." }, { status: 500 });
  }
}
