import { NextResponse } from "next/server";
import { currentUser } from "@/lib/auth/server";
import { ReelError, reelConfigured, startReel, viewReel } from "@/lib/reel/server";

export const dynamic = "force-dynamic";

/** Is the automatic finish switched on? */
export async function GET(request: Request) {
  if (!(await currentUser(request))) return NextResponse.json({ ok: false, error: "Sign in first." }, { status: 401 });
  return NextResponse.json({ ok: true, configured: reelConfigured() });
}

/** Finish a saved take: { videoId, sourceId, options: { captionsStyle, trimPauses, effects[] } }. */
export async function POST(request: Request) {
  const user = await currentUser(request);
  if (!user) return NextResponse.json({ ok: false, error: "Sign in first." }, { status: 401 });
  try {
    const job = await startReel(user, (await request.json().catch(() => ({}))) ?? {});
    return NextResponse.json({ ok: true, job: viewReel(job) });
  } catch (e) {
    if (e instanceof ReelError) return NextResponse.json({ ok: false, error: e.message }, { status: e.status });
    console.error("[reel] start failed:", e);
    return NextResponse.json({ ok: false, error: "Couldn’t start finishing the video. Please try again." }, { status: 500 });
  }
}
